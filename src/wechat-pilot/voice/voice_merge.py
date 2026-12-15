"""Join local CSV evidence to verified speech results without changing originals.

The copy preserves original cells verbatim. Use the local CSV reader for it:
spreadsheet applications may interpret existing source cells as formulas.
"""
import argparse
import csv
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import stat
import sys
import unicodedata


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
    occurrences: int = 0
    transcript: str | None = None


def _join(source, results, output):
    baseline = _snapshot(source), _snapshot(results)
    header = next(csv.reader(source, strict=True), [])
    conv, msg, text = _columns(header)
    candidates = {}
    total = voices = matched = transcript_rows = 0
    # Keep only voice keys. Ordinary rows can precede a duplicate voice key,
    # so count occurrences in a second pass across *all* evidence rows.
    for row in _rows(source, header):
        total += 1
        value = next((row[i] for i in text if row[i].strip()), "")
        if _marker(value) in ("语音", "语音消息"):
            voices += 1
            if _valid_id(row[conv], conversation=True) and _valid_id(row[msg]):
                candidates[(row[conv], row[msg])] = _Candidate()
    for row in _rows(source, header):
        candidate = candidates.get((row[conv], row[msg]))
        if candidate:
            candidate.occurrences += 1
    for c, m, value in _rows(results, RESULT_COLUMNS):
        transcript_rows += 1
        candidate = candidates.get((c, m))
        if candidate and candidate.occurrences == 1:
            # Empty/restricted rows still consume the key. No last-write wins.
            first = candidate.transcript is None
            candidate.transcript = value if first and safe_text(value) else ""

    if baseline != (_snapshot(source), _snapshot(results)):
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
    if baseline != (_snapshot(source), _snapshot(results)):
        raise ValueError
    if not os.path.samestat(written, _checked_path(partial).stat()):
        raise ValueError
    _publish(partial, _checked_path(output, destination=True))
    return dict(rows=total, voice_rows=voices, matched_rows=matched,
                unmatched_rows=voices - matched, transcript_rows=transcript_rows)


def merge(evidence: Path, transcripts: Path, output: Path) -> dict:
    """Create a new BOM CSV. Return counts only and suppress private diagnostics."""
    try:
        target = _checked_path(output, destination=True)
        with (open(_checked_path(evidence), encoding="utf-8-sig", newline="", opener=_opener) as source,
              open(_checked_path(transcripts), encoding="utf-8-sig", newline="", opener=_opener) as results):
            return _join(source, results, target)
    except (OSError, ValueError, csv.Error):
        raise ValueError("Merge failed. Check inputs and choose an unused output path.") from None


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid arguments. See --help.\n")


def main():
    parser = _Parser(prog="voice_merge.py", allow_abbrev=False)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--transcripts", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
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
