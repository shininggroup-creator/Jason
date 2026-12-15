"""Join local CSV evidence to verified speech results without changing originals.

The copy preserves original cells verbatim. Use the local CSV reader for it:
spreadsheet applications may interpret existing source cells as formulas.
"""
import argparse
from contextlib import ExitStack
import csv
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import stat
import sys
import unicodedata


MAX_FILES = 32
RESULT_COLUMNS = ["conv_id", "msg_id", "transcript"]
NEW_COLUMN = "voice_transcript"
# Order of the final three roles matches the evidence reader in Secretary.html.
ROLES = (
    "conv_id chat_id conversation_id thread_id session_id talker_id room_id group_id 会话编号 会话代号 会话ID 群ID 群代号",
    "msg_id message_id 消息编号 消息ID",
    "raw_text full_text message_text original_text original_content message_content 正文 完整原文 原文 消息正文 消息原文 全文",
    "text content message body msg 内容 消息 文本 消息内容 聊天内容",
    "summary excerpt snippet preview quote note details evidence 片段 原文片段 摘要 内容摘要 证据摘要 节选 线索 证据",
)
RESTRICTED = re.compile(
    r"密码|密钥|验证码|账号|账户|银行卡|身份证|证件|护照|登录凭证|令牌|私密|机密|敏感|家人|日记|财务|健康|"
    r"password|secret|token|authorization|credential|api.?key|bank|passport|confidential|sensitive|(?:\d-*){10}", re.I)
AMBIGUOUS = {"unknown", "null", "none", "nan", "n/a", "na", "-", "0", "未知", "未确定", "self", "我"}
MEDIA = {"语音", "语音消息", "图片", "图片消息", "视频", "视频消息", "小视频", "文件", "文件消息"}


def _normalize(value):
    return unicodedata.normalize("NFKC", value)


def _restricted(value):
    return (any(unicodedata.category(ch) in ("Cf", "Cs") for ch in value)
            or RESTRICTED.search("".join(value.split())))


def _valid_id(value, conversation=False):
    base = value.removesuffix("@chatroom") if conversation else value
    return (0 < len(value) <= 100 and value == _normalize(value)
            and base.casefold() not in AMBIGUOUS and re.fullmatch(r"\w[\w.-]*", base)
            and not _restricted(value))


def _marker(value):
    value = value.strip()
    if not value or len(value) > 16 or value[0] not in "[［【":
        return ""
    label = _normalize(value)
    if label[0] + label[-1] in ("[]", "【】"):
        return label[1:-1].strip()
    return ""


def safe_text(value) -> bool:
    """Apply the same speech filter before local storage and CSV merge."""
    if not isinstance(value, str) or len(value) > 4000 or not value.strip():
        return False
    folded = _normalize(value)
    return (not folded.startswith(("\t", "\r", "\n"))
            and not folded.lstrip().startswith(("=", "+", "-", "@"))
            and not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ufffd]", folded)
            and not _restricted(folded) and _marker(value) not in MEDIA
            and len(value.encode("utf-16-le")) <= 8000)


def _heading(value):
    return re.sub(r"[\s_./-]+", "", _normalize(value).casefold())


def _columns(header):
    names = [_heading(h) for h in header]
    if (len(names) > 255 or not all(names) or len(set(names)) != len(names)
            or _heading(NEW_COLUMN) in names
            or any(not safe_text(h) or re.search(r'["\r\n]', h) for h in header)):
        raise ValueError
    indexes = []
    for role in ROLES:
        aliases = {_heading(name) for name in role.split()}
        matches = [i for i, name in enumerate(names) if name in aliases]
        if len(matches) > 1:
            raise ValueError
        indexes.append(matches[0] if matches else None)
    text = [i for i in indexes[2:] if i is not None]
    if None in indexes[:2] or not text:
        raise ValueError
    return indexes[0], indexes[1], text


def _fixed_drive(path):
    if sys.platform != "win32":
        return True
    import ctypes
    return ctypes.windll.kernel32.GetDriveTypeW(path.anchor) == 3


def _checked_path(path, *, destination=False):
    if (str(path).startswith(("//", "\\\\")) or ".." in path.parts
            or path.anchor and not path.is_absolute()):
        raise ValueError
    path = path.absolute()
    if path.drive.startswith("\\\\") or (os.name == "nt" and ":" in str(path)[2:]):
        raise ValueError
    if path.anchor == "//" or not _fixed_drive(path):
        raise ValueError
    for item in (*reversed(path.parents), path):
        try:
            info = item.lstat()
        except FileNotFoundError:
            if destination and item == path:
                return path
            raise
        if (stat.S_ISLNK(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError
        if item == path and (destination or not stat.S_ISREG(info.st_mode)):
            raise ValueError
    return path


def _opener(path, flags):
    return os.open(path, flags | getattr(os, "O_NOFOLLOW", 0), 0o600)


def _publish(partial, output):
    """Atomically publish without replacing even a concurrent destination."""
    if sys.platform == "win32":
        os.rename(partial, output)  # Windows refuses to replace an existing name.
        return
    if sys.platform == "linux":
        import ctypes
        rename = getattr(ctypes.CDLL(None), "renameat2", None)
        if rename is not None:
            at_fdcwd, no_replace = -100, 1
            if rename(at_fdcwd, os.fsencode(partial), at_fdcwd, os.fsencode(output), no_replace) == 0:
                return
    # Fail closed on systems lacking an atomic no-replace rename.
    raise ValueError


def _snapshot(stream):
    info = os.fstat(stream.fileno())
    # A selected name can be redirected while its original handle stays open.
    if not os.path.samestat(info, _checked_path(Path(stream.name)).stat()):
        raise ValueError
    return info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _rows(stream, header):
    stream.seek(0)
    reader = csv.reader(stream, strict=True)
    if next(reader, None) != header:
        raise ValueError
    for row in reader:
        if len(row) != len(header):
            raise ValueError
        yield row


@dataclass(slots=True)
class _Candidate:
    voice_rows: int = 0
    occurrences: int = 0
    transcript: str | None = None
    last_file: int = -1
    results: int = 0
    duplicate: bool = False
    unsafe: bool = False
    conflict: bool = False

    def record(self, index, value):
        # Each file is read once, in full. Only the most recent file index and
        # one safe value are needed to distinguish overlap from duplication.
        self.results += 1
        if self.last_file == index:
            self.duplicate = True
        self.last_file = index
        if self.duplicate or self.unsafe:
            return
        if not safe_text(value):
            self.unsafe = True
        elif self.transcript is None:
            self.transcript = value
        elif value != self.transcript:
            self.conflict = True

    def rejection(self):
        # One reason per evidence voice row, independent of file order.
        if self.occurrences != 1:
            return "duplicate_evidence_rows"
        if not self.results:
            return "missing_transcript_rows"
        if self.duplicate:
            return "duplicate_transcript_rows"
        if self.unsafe:
            return "unsafe_transcript_rows"
        if self.conflict:
            return "conflicting_transcript_rows"
        return None


def _join(source, results, output):
    inputs = [source, *results]
    baseline = list(map(_snapshot, inputs))
    header = next(csv.reader(source, strict=True), [])
    conv, msg, text = _columns(header)
    candidates = {}
    total = voices = matched = transcript_rows = deduplicated = 0
    gaps = dict(invalid_id_rows=0, duplicate_evidence_rows=0, missing_transcript_rows=0,
                duplicate_transcript_rows=0, unsafe_transcript_rows=0, conflicting_transcript_rows=0)
    # Keep only voice keys. Ordinary rows can precede a duplicate voice key,
    # so count occurrences in a second pass across *all* evidence rows.
    for row in _rows(source, header):
        total += 1
        value = next((row[i] for i in text if row[i].strip()), "")
        if _marker(value) in ("语音", "语音消息"):
            voices += 1
            if _valid_id(row[conv], conversation=True) and _valid_id(row[msg]):
                candidates.setdefault((row[conv], row[msg]), _Candidate()).voice_rows += 1
            else:
                gaps["invalid_id_rows"] += 1
    for row in _rows(source, header):
        candidate = candidates.get((row[conv], row[msg]))
        if candidate:
            candidate.occurrences += 1
    orphan = ambiguous = rejected = 0
    for index, stream in enumerate(results):
        for c, m, value in _rows(stream, RESULT_COLUMNS):
            transcript_rows += 1
            candidate = candidates.get((c, m))
            if candidate is None:
                orphan += 1
            elif candidate.occurrences != 1:
                ambiguous += 1
            else:
                candidate.record(index, value)

    for candidate in candidates.values():
        reason = candidate.rejection()
        if reason:
            gaps[reason] += candidate.voice_rows
            rejected += candidate.results
            candidate.transcript = None
        else:
            deduplicated += candidate.results - 1

    if baseline != list(map(_snapshot, inputs)):
        raise ValueError
    # A long scan can outlive a remount or a change to a destination ancestor.
    _checked_path(output, destination=True)
    partial = _checked_path(output.with_name(output.name + ".partial"), destination=True)
    with open(partial, "x", encoding="utf-8-sig", newline="", opener=_opener) as target:
        writer = csv.writer(target)
        writer.writerow([*header, NEW_COLUMN])
        for row in _rows(source, header):
            candidate = candidates.get((row[conv], row[msg]))
            added = candidate.transcript if candidate and candidate.transcript else ""
            matched += bool(added)
            writer.writerow([*row, added])
        target.flush()
        os.fsync(target.fileno())
        written = os.fstat(target.fileno())
    if baseline != list(map(_snapshot, inputs)):
        raise ValueError
    if not os.path.samestat(written, _checked_path(partial).stat()):
        raise ValueError
    if (matched + sum(gaps.values()) != voices or
            matched + deduplicated + orphan + ambiguous + rejected != transcript_rows):
        raise ValueError
    _publish(partial, _checked_path(output, destination=True))
    return dict(rows=total, voice_rows=voices, matched_rows=matched,
                unmatched_rows=voices - matched, transcript_rows=transcript_rows,
                transcript_files=len(results), deduplicated_rows=deduplicated,
                orphan_result_rows=orphan, ambiguous_result_rows=ambiguous,
                rejected_result_rows=rejected, **gaps)


def merge(evidence: Path, transcripts: Path | list[Path] | tuple[Path, ...], output: Path) -> dict:
    """Join 1–32 explicitly selected same-source exports. Return counts only."""
    try:
        paths = [transcripts] if isinstance(transcripts, Path) else transcripts
        if (not isinstance(paths, (list, tuple)) or not 1 <= len(paths) <= MAX_FILES
                or not all(isinstance(p, Path) for p in (evidence, output, *paths))):
            raise ValueError
        if any(p.name.rstrip(' .').casefold().endswith('.partial') for p in (evidence, *paths, output)):
            raise ValueError
        target = _checked_path(output, destination=True)
        with ExitStack() as stack:
            inputs = [stack.enter_context(open(_checked_path(path), encoding="utf-8-sig",
                                               newline="", opener=_opener))
                      for path in (evidence, *paths)]
            return _join(inputs[0], inputs[1:], target)
    except (OSError, ValueError, csv.Error):
        raise ValueError("Merge failed. Check inputs and choose an unused output path.") from None


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid arguments. See --help.\n")


def main():
    parser = _Parser(prog="voice_merge.py", allow_abbrev=False)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--transcripts", type=Path, required=True, action="append",
                        help=f"Repeat for 1 to {MAX_FILES} exports from the same source.")
    parser.add_argument("--output", type=Path, required=True)
    switches = [arg.partition('=')[0] for arg in sys.argv[1:]]
    if any(switches.count(key) > 1 for key in ('--evidence', '--output')):
        parser.error('repeated option')
    args = parser.parse_args()
    try:
        counts = merge(args.evidence, args.transcripts, args.output)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    print(json.dumps(counts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
