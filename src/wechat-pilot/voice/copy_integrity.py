"""Read-only comparison of two explicitly selected local four-table exports."""
import codecs
from contextlib import contextmanager, ExitStack
import csv
from itertools import zip_longest
import os
from pathlib import Path
import re
import stat
import unicodedata

if __package__:
    from . import voice_merge
else:
    import voice_merge


TABLES = {"monthly": "老C-monthly.csv", "people": "老C-relations-v2.csv",
          "groups": "老C-群分类清单.csv", "evidence": "老C-evidence.csv"}
_DEVICE = re.compile(r"(?:con|prn|aux|nul|com[0-9]|lpt[0-9]|conin\$|conout\$) *(?:\.|$)", re.I)
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffd]")


class CopyFault(ValueError):
    """Public diagnostics contain only a reason and a table role."""

    def __init__(self, code, table):
        self.code = code
        self.table = table
        super().__init__(code, table)


@contextmanager
def _diagnose(table, *, recheck=False):
    try:
        yield
    except CopyFault:
        if not recheck:
            raise
    except (OSError, ValueError, csv.Error):
        pass
    else:
        return
    # Raise outside the except block to avoid attaching a native diagnostic.
    raise CopyFault("changed" if recheck else "file", table)


# Reparse points, OFFLINE, RECALL_ON_OPEN and RECALL_ON_DATA_ACCESS.
# Reject placeholders on ancestors as well as leaf files before a data read.
_NOT_LOCAL = stat.FILE_ATTRIBUTE_REPARSE_POINT | 0x1000 | 0x40000 | 0x400000


def _lstat(path, table):
    info = path.lstat()
    if (stat.S_ISLNK(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & _NOT_LOCAL):
        raise CopyFault("layout", table)
    return info


def _folder_id(folder):
    for part in (*reversed(folder.parents), folder):
        info = _lstat(part, "folder")
        if not stat.S_ISDIR(info.st_mode):
            raise CopyFault("layout", "folder")
    return info.st_dev, info.st_ino


def _folder(path):
    if (not isinstance(path, Path) or str(path).startswith(("//", "\\\\"))
            or ".." in path.parts or path.anchor and not path.is_absolute()):
        raise CopyFault("layout", "folder")
    path = path.absolute()
    if (path.drive.startswith("\\") or path.anchor == "//"
            or os.name == "nt" and not re.fullmatch("[A-Za-z]:", path.drive)):
        raise CopyFault("layout", "folder")
    for part in path.parts[1:]:
        folded = unicodedata.normalize("NFKC", part)
        if (folded.endswith((" ", ".")) or _DEVICE.match(folded)
                or re.search(r'[<>:"/\\|?*]', folded)
                or any(unicodedata.category(c) in ("Cc", "Cf", "Cs") for c in folded)):
            raise CopyFault("layout", "folder")
    if not voice_merge._fixed_drive(path):
        raise CopyFault("layout", "folder")
    return path, _folder_id(path)


def _stamp(info, table):
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise CopyFault("layout", table)
    if not info.st_size:
        raise CopyFault("file", table)
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _opener(path, flags):
    return os.open(path, flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))


def _unchanged(folders, files):
    with _diagnose("folder", recheck=True):
        for path, identity in folders:
            if not voice_merge._fixed_drive(path) or _folder_id(path) != identity:
                raise CopyFault("changed", "folder")
    for table, path, stream, stamp in files:
        with _diagnose(table, recheck=True):
            if (_stamp(os.fstat(stream.fileno()), table) != stamp
                    or _stamp(_lstat(path, table), table) != stamp):
                raise CopyFault("changed", table)


def _same_bytes(table, source, copy):
    # Compare bytes before decoding so BOM and newline differences are visible.
    decoder = codecs.getincrementaldecoder("utf-8")()
    nonempty = False
    while True:
        block = source.read(131072)
        if block != copy.read(131072):
            raise CopyFault("original", table)
        text = decoder.decode(block, final=not block)
        if _CONTROL.search(text):
            raise CopyFault("file", table)
        nonempty = nonempty or bool(text.removeprefix("\ufeff").strip())
        if not block:
            break
    if not nonempty:
        raise CopyFault("file", table)


def _reader(stream):
    stream.seek(0)
    size = 0

    def lines():
        nonlocal size
        quoted = False
        while line := stream.readline(524289):
            # Bound a full logical record, including quoted continuation lines.
            size += len(line)
            if size > 524288 or _CONTROL.search(line):
                raise CopyFault("row", "evidence")
            # csv.reader(strict=True) still accepts bare quotes in plain cells.
            # Paired internal quotes toggle twice and stay inside the field.
            index = line.find('"')
            while index >= 0:
                if not quoted and index and line[index - 1] not in ',"':
                    raise CopyFault("row", "evidence")
                quoted = not quoted
                index = line.find('"', index + 1)
            yield line

    for row in csv.reader(lines(), strict=True):
        size = 0
        yield row


def _evidence(source, copy):
    left, right = _reader(source), _reader(copy)
    header = next(left, [])
    try:
        conv, msg, text = voice_merge._columns(header)
    except ValueError:
        raise CopyFault("header", "evidence") from None
    if next(right, []) != [*header, voice_merge.NEW_COLUMN]:
        raise CopyFault("layout", "evidence")
    rows = voices = 0
    keys = {}
    for old, new in zip_longest(left, right):
        if old is None or new is None:
            raise CopyFault("original", "evidence")
        if len(old) != len(header) or len(new) != len(header) + 1:
            raise CopyFault("row", "evidence")
        added = new.pop()
        if old != new:
            raise CopyFault("original", "evidence")
        rows += 1
        value = next((old[i] for i in text if old[i].strip()), "")
        voice = voice_merge._marker(value) in ("语音", "语音消息")
        voices += voice
        if not added:
            continue
        if (not voice or not voice_merge.safe_text(added)
                or not voice_merge._valid_id(old[conv], conversation=True)
                or not voice_merge._valid_id(old[msg])):
            raise CopyFault("voice", "evidence")
        key = old[conv], old[msg]
        if key in keys:
            raise CopyFault("duplicate", "evidence")
        keys[key] = False
    if not rows:
        raise CopyFault("row", "evidence")

    # A duplicate can occur before the filled row, even on a text message.
    # Retain only keys with an actual transcript, never the transcript itself.
    if keys:
        again = _reader(source)
        if next(again, None) != header:
            raise CopyFault("changed", "evidence")
        for row in again:
            if len(row) != len(header):
                raise CopyFault("changed", "evidence")
            key = row[conv], row[msg]
            if key in keys:
                if keys[key]:
                    raise CopyFault("duplicate", "evidence")
                keys[key] = True
        if not all(keys.values()):
            raise CopyFault("changed", "evidence")
    return dict(rows=rows, voice_rows=voices, matched_rows=len(keys))


@contextmanager
def checked_copy(original: Path, copy: Path):
    """Yield provisional counts. Use them only after a successful context exit."""
    with _diagnose("folder"):
        folders = [_folder(original), _folder(copy)]
        if folders[0][1] == folders[1][1]:
            raise CopyFault("layout", "folder")

    with ExitStack() as stack:
        files = []
        pairs = {}
        identities = set()
        for table, name in TABLES.items():
            pair = pairs[table] = []
            with _diagnose(table):
                for folder, _ in folders:
                    path = folder / name
                    stamp = _stamp(_lstat(path, table), table)
                    if stamp[:2] in identities:
                        raise CopyFault("layout", table)
                    identities.add(stamp[:2])
                    options = (dict(mode="r", encoding="utf-8-sig", newline="")
                               if table == "evidence" else dict(mode="rb"))
                    stream = stack.enter_context(open(path, opener=_opener, **options))
                    files.append((table, path, stream, stamp))
                    pair.append(stream)

        _unchanged(folders, files)
        for table, pair in pairs.items():
            with _diagnose(table):
                if table == "evidence":
                    try:
                        counts = _evidence(*pair)
                    except csv.Error:
                        raise CopyFault("row", table) from None
                else:
                    _same_bytes(table, *pair)
        _unchanged(folders, files)
        try:
            yield counts
        finally:
            _unchanged(folders, files)
