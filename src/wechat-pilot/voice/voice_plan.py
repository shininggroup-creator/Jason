"""Read a local, pre-approved inventory. No discovery, writes or API calls."""
from collections import Counter
import csv
import hashlib
import io
import ntpath
import os
from pathlib import Path
import re
import stat
import struct
import unicodedata


_MANIFEST = ["conv_id", "msg_id", "chat_type", "audio_file", "approved"]
_MAX_BYTES = 24_000_000
_PCM = struct.Struct("<4sI4s4sIHHIIHH4sI")
_PLACEHOLDERS = frozenset(("unknown", "null", "none", "nan", "na", "0", "未知", "未确定", "self", "我"))
_SENSITIVE = re.compile(
    r"密码|密钥|验证码|银行卡|身份证|证件|护照|登录凭证|账号|账户|令牌|私密|机密|敏感|家人|日记|财务|健康|"
    r"password|secret|token|authorization|api.?key|credential|bank|passport|confidential|sensitive|(?:\d[ -]*){10}", re.I)
_DEVICE = re.compile(r"(?:con|prn|aux|nul|com[0-9]|lpt[0-9]|conin\$|conout\$) *(?:\.|$)", re.I)


class MixedManifest(ValueError):
    """A group-only inventory contained a private conversation."""


class _Skip(ValueError):
    """A fixed counter key, never input text."""


def _identifier(value, conversation=False):
    base = value.removesuffix("@chatroom") if conversation else value
    return (len(value) <= 100 and value == unicodedata.normalize("NFKC", value)
            and base.casefold() not in _PLACEHOLDERS
            and re.fullmatch(r"\w[\w.-]*", base) is not None and not _SENSITIVE.search(value))


def _absolute(path):
    # Reject device/UNC paths and ambiguous drive-relative names before stat.
    if (str(path).startswith(("//", "\\\\")) or ".." in path.parts
            or (path.anchor and not path.is_absolute())):
        raise _Skip("unsafe_path")
    result = path if path.is_absolute() else path.absolute()
    if result.drive.startswith("\\") or result.anchor == "//":
        raise _Skip("unsafe_path")
    if os.name == "nt":
        import ctypes
        # A mapped share can look exactly like an ordinary drive letter.
        if (":" in str(result)[2:] or not re.fullmatch(r"[A-Za-z]:", result.drive)
                or ctypes.windll.kernel32.GetDriveTypeW(result.anchor) != 3):
            raise _Skip("unsafe_path")
    return result


def _path_key(relative):
    # Windows aliases are only used to veto access, never to locate a file.
    folded = unicodedata.normalize("NFKC", relative).casefold()
    return "/".join(part.rstrip(" .") for part in ntpath.normpath(folded).split("\\"))


def _audio_path(root, relative):
    parts = relative.replace("\\", "/").split("/")
    if len(parts) > 255:
        raise _Skip("unsafe_path")
    for part in parts:
        folded = unicodedata.normalize("NFKC", part)
        if (not folded or len(part) > 255 or folded.startswith((".", "~")) or folded.endswith(".")
                or folded.strip() != folded or _DEVICE.match(folded)
                or _SENSITIVE.search("".join(folded.split()))
                or re.search(r'[<>:"/\\|?*]', folded)
                or any(unicodedata.category(c).startswith("C") for c in folded)):
            raise _Skip("unsafe_path")
    if not parts[-1].lower().endswith(".wav"):
        raise _Skip("unsafe_path")
    return _absolute(root).joinpath(*parts)


def _regular(path):
    for part in (*reversed(path.parents), path):
        info = part.lstat()
        if (stat.S_ISLNK(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise _Skip("unsafe_path")
        if part != path and not stat.S_ISDIR(info.st_mode):
            raise _Skip("unsafe_path")
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise _Skip("unsafe_path")
    return info


def _open_file(path, flags):
    return os.open(path, flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))


def _read_only(path, audio=False):
    before = _regular(path)
    if audio and before.st_size > _MAX_BYTES:
        raise _Skip("too_large")
    stream = open(path, "rb", opener=_open_file)
    try:
        # Check the opened handle before reading in case a link was swapped in.
        opened = os.fstat(stream.fileno())
        if (not os.path.samestat(before, opened) or not os.path.samestat(opened, _regular(path))
                or opened.st_nlink != 1 or not stat.S_ISREG(opened.st_mode)):
            raise _Skip("unsafe_path")
        return stream
    except BaseException:
        stream.close()
        raise


def _rows(path, header, allow_empty=False):
    try:
        with _read_only(_absolute(path)) as stream, io.TextIOWrapper(
                stream, encoding="utf-8-sig", newline="") as text:
            reader = csv.reader(text, strict=True)
            first = next(reader, None)
            if first is None and allow_empty:
                return
            if first != header:
                raise ValueError
            for row in reader:
                if len(row) != len(header):
                    raise ValueError
                yield row
    except (csv.Error, OSError, ValueError):
        raise ValueError("invalid inventory or group list") from None


def _milliseconds(data):
    # Accept only the canonical PCM layout. Extra chunks can contain names,
    # paths, tags or other data that must never accompany anonymous audio.
    if len(data) < _PCM.size:
        raise _Skip("invalid_wav")
    (riff, size, wave, fmt, fmt_len, encoding, channels, rate, byte_rate,
     block, bits, chunk, length) = _PCM.unpack_from(data)
    if ((riff, wave, fmt, fmt_len, encoding, chunk) != (b"RIFF", b"WAVE", b"fmt ", 16, 1, b"data")
            or size != len(data) - 8 or length != len(data) - _PCM.size
            or channels not in (1, 2) or bits not in (8, 16, 24, 32)
            or not rate or block != channels * (bits // 8) or byte_rate != block * rate
            or length % block):
        raise _Skip("invalid_wav")
    frames = length // block
    if frames * 10 < rate or frames > 120 * rate:
        raise _Skip("duration")
    return (frames * 1000 + rate - 1) // rate


def _read_audio(path):
    with _read_only(path, audio=True) as stream:
        size = os.fstat(stream.fileno()).st_size
        if size > _MAX_BYTES:
            raise _Skip("too_large")
        data = stream.read(size + 1)
        if len(data) != size:
            raise _Skip("unreadable")
    if not data:
        raise _Skip("empty")
    return data, _milliseconds(data), hashlib.sha256(data).hexdigest()


def verified_bytes(root: Path, job: dict) -> bytes:
    """Revalidate the planned source and return only the bytes just checked."""
    try:
        path = _audio_path(root, job["_relative"])
        if path != job["path"]:
            raise ValueError
        data, ms, digest = _read_audio(path)
        if ms != job["ms"] or digest != job["sha256"]:
            raise ValueError
        return data
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise ValueError("audio unavailable or changed") from None


def plan(root: Path, manifest: Path, groups: Path | None = None) -> tuple[list[dict], dict]:
    """Select unique messages first, then deduplicate audio by full file hash."""
    return _scan(root, manifest, groups, report=None)


def group_report(root: Path, manifest: Path, groups: Path, *, guard=None) -> tuple[dict, list[dict]]:
    """Return aggregate counts and anonymous per-group counts in list order."""
    report = {}
    _, counts = _scan(root, manifest, groups, report=report, guard=guard)
    return counts, list(report.values())


def _scan(root, manifest, groups, *, report, guard=None):
    allowed = set()
    if groups is not None:
        for (conv,) in _rows(groups, ["conv_id"], allow_empty=True):
            if not _identifier(conv, conversation=True):
                raise ValueError("invalid group list")
            if report is not None:
                if conv in allowed or len(allowed) >= 5000:
                    raise ValueError("invalid group list")
                report[conv] = dict(ordinal=len(allowed) + 1, rows=0, ready=0, reasons={})
            allowed.add(conv)
    if report is not None and not allowed:
        raise ValueError("group list required")

    # An unapproved or late row can invalidate an earlier one. Finish reading
    # the inventory before performing any filesystem operation on audio.
    blocked = set()
    kinds = dict.fromkeys(allowed, "group")
    present_groups = set()
    candidates = {}
    counts = Counter(rows=0, jobs=0, selected_rows=0, private_rows=0,
                     group_rows=0, skipped_rows=0, ms=0)

    def skip(conv, reason):
        counts[reason] += 1
        if report is not None and conv in report:
            reasons = report[conv]["reasons"]
            reasons[reason] = reasons.get(reason, 0) + 1

    for conv, msg, kind, file, approval in _rows(manifest, _MANIFEST):
        if report is not None and kind.strip().casefold() == "private":
            raise MixedManifest("group-only inventory required")
        counts["rows"] += 1
        if conv in allowed:
            present_groups.add(conv)
            if report is not None:
                report[conv]["rows"] += 1
        key = (conv, msg)
        if kinds.setdefault(conv, kind) != kind:
            kinds[conv] = None
        if not _identifier(conv, conversation=True) or not _identifier(msg):
            skip(conv, "invalid_id")
            blocked.add(_path_key(file))
        elif key in candidates:
            # Preserve a tombstone so a third copy cannot become eligible.
            previous = candidates[key]
            if previous is not None:
                blocked.add(_path_key(previous[1]))
                skip(conv, "duplicate_key")
                candidates[key] = None
            blocked.add(_path_key(file))
            skip(conv, "duplicate_key")
        else:
            candidates[key] = (kind, file, approval)

    selected = []
    for key, candidate in candidates.items():
        if candidate is None:
            continue
        conv, _ = key
        kind, file, approval = candidate
        if (kind not in ("private", "group") or kinds[conv] != kind
                or (kind == "private" and conv.endswith("@chatroom"))):
            skip(conv, "uncertain_chat")
        elif approval != "yes":
            skip(conv, "unapproved")
        elif kind == "group" and conv not in allowed:
            skip(conv, "unselected_group")
        else:
            selected.append((key, kind, file))
            continue
        blocked.add(_path_key(file))

    if guard is not None:
        guard(full=True)
    jobs = {}
    ready_groups = set()
    for key, kind, file in selected:
        conv = key[0]
        if _path_key(file) in blocked:
            skip(conv, "blocked_path")
            continue
        if guard is not None:
            guard(full=False)
        try:
            path = _audio_path(root, file)
            _, ms, digest = _read_audio(path)
        except _Skip as exc:
            skip(conv, str(exc))
            continue
        except FileNotFoundError:
            skip(conv, "missing")
            continue
        except (OSError, ValueError):
            skip(conv, "unreadable")
            continue
        if digest not in jobs:
            jobs[digest] = dict(path=path, sha256=digest, ms=ms, refs=[], _relative=file)
            counts["ms"] += ms
        jobs[digest]["refs"].append(key)
        if kind == "group":
            ready_groups.add(conv)
            if report is not None:
                report[conv]["ready"] += 1
        counts[kind + "_rows"] += 1
        counts["selected_rows"] += 1
    # One clip can be referenced by multiple groups. Count distinct selected
    # groups independently of billing, message counts and prior submissions.
    counts["requested_groups"] = len(allowed)
    counts["ready_groups"] = len(ready_groups)
    counts["unavailable_groups"] = len(present_groups - ready_groups)
    counts["missing_groups"] = len(allowed - present_groups)
    counts["jobs"] = len(jobs)
    counts["skipped_rows"] = counts["rows"] - counts["selected_rows"]
    return list(jobs.values()), dict(counts)
