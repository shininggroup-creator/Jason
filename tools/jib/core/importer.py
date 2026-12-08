"""Offline importer: exported notes -> read-only raw store + normalised records.

Store layout (``store_dir``)::

    raw/<sha256>/<file name>     byte-exact copy, chmod 0444 (source files are never modified)
    manifest.json                every imported file: name, sha256, size, imported_at, version
    records.jsonl                normalised notes (all versions; ``current`` marks the latest)
    backup_status.json           copy of backup_manifest.json if the export contained one
    last_import_report.json      integrity report of the latest run

Incremental rules:
  * a file whose sha256 is already in the manifest is skipped (even under another name);
  * same relative name, different sha256 -> new file version, old version kept;
  * records are keyed (note_id, else file+skill id/position); a record with an unchanged
    normalised-content fingerprint is never added again -> re-imports create no duplicates.

Adapters (``ADAPTERS``) map file formats to records. **The official GetNote export format
has not been obtained yet: FIELD_MAP below is an ASSUMPTION and must be verified against a
real export.** The normalised backup JSONL (JIB-OPENAPI-001) is supported explicitly:
``note_id`` (string), ``topic_id``, ``title``, ``content``, ``ref_content``,
``topics[{id,name}]``, ``created_at``, ``updated_at``, ``note_type``, ``source``,
``reference``, ``content_complete`` (bool).

Integrity problems (empty file, encoding error, truncated JSON, bad JSONL line, missing
required field, non-string note_id, content_complete=false, unsupported file) are always
reported in the import report; nothing is skipped silently.

CLI: python3 -m tools.jib.core.importer SRC_DIR STORE_DIR [--topic-map map.json]
"""

import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import csv
import datetime as _dt
import io
import json
import os
import shutil
import stat
import sys
from typing import Any, Dict, List, Optional, Tuple

from ..common import dump_json
from .card_schema import parse_skill_id
from .config import sha256_file
from .dedup import DEFAULT_NORM, NormalizeOptions, content_hash

MANIFEST_SCHEMA = 1
BACKUP_MANIFEST_NAME = "backup_manifest.json"
TOPIC_DIR_MARKERS = ("topics", "knowledge_bases", "knowledge", "kb")
UNKNOWN = "unknown"

# ASSUMED field mapping (target -> candidate source keys, first present wins).
FIELD_MAP: Dict[str, List[str]] = {
    "note_id": ["note_id", "id", "noteId"],
    "title": ["title", "name"],
    "content": ["content", "body", "text", "markdown"],
    "ref_content": ["ref_content", "refContent"],
    "topics": ["topics", "topic_ids", "knowledge_bases"],
    "topic_id": ["topic_id", "topicId", "knowledge_base_id"],
    "created_at": ["created_at", "create_time", "createdAt"],
    "updated_at": ["updated_at", "update_time", "updatedAt"],
    "note_type": ["note_type", "type"],
    "source": ["source"],
    "reference": ["reference"],
    "tags": ["tags"],
    "content_complete": ["content_complete", "contentComplete"],
}
REQUIRED = ["content"]
BACKUP_KEYS = {"note_id", "content_complete"}  # a .jsonl with these keys in its first 20 rows = backup JSONL
BACKUP_REQUIRED = ["note_id", "content", "content_complete"]


class Issue(dict):
    def __init__(self, file: str, code: str, message: str, severity: str = "error", line: int = 0):
        super().__init__(file=file, code=code, message=message, severity=severity, line=line)


def _now_iso(now: Optional[_dt.datetime] = None) -> str:
    return (now or _dt.datetime.now(_dt.timezone.utc)).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# Field normalisation
# ---------------------------------------------------------------------------


def _pick(obj: dict, target: str):
    for k in FIELD_MAP[target]:
        if k in obj:
            return obj[k]
    return None


def _topic_ids(value) -> List[str]:
    out: List[str] = []
    if value is None:
        return out
    if isinstance(value, str):
        parts = [p.strip() for p in value.replace("；", ";").split(";")]
        return [p for p in parts if p]
    if isinstance(value, (int,)) and not isinstance(value, bool):
        return [str(value)]
    if isinstance(value, list):
        for v in value:
            if isinstance(v, dict):
                tid = v.get("id", v.get("topic_id"))
                if tid is not None and not isinstance(tid, bool) and str(tid).strip():
                    out.append(str(tid).strip())
            elif isinstance(v, (str, int)) and not isinstance(v, bool) and str(v).strip():
                out.append(str(v).strip())
    return out


def _as_bool(v) -> Optional[bool]:
    if isinstance(v, bool):
        return v
    if isinstance(v, str) and v.strip().lower() in ("true", "false", "1", "0", "yes", "no"):
        return v.strip().lower() in ("true", "1", "yes")
    return None


def normalize_record(obj: dict, rel: str, line: int, issues: List[Issue],
                     dir_topic: Optional[str], backup: bool) -> Optional[dict]:
    """Map one raw object to a normalised record; return None if a required field is missing."""
    loc = "%s:%d" % (rel, line) if line else rel
    rec: Dict[str, Any] = {}
    for target in FIELD_MAP:
        rec[target] = _pick(obj, target)
    for f in (BACKUP_REQUIRED if backup else REQUIRED):
        key_present = any(k in obj for k in FIELD_MAP[f])
        if not key_present or (f == "content" and not isinstance(rec["content"], str)):
            issues.append(Issue(rel, "missing_required_field", "%s 缺少必需字段 %s" % (loc, f), line=line))
            return None
    nid = rec["note_id"]
    if nid is not None:
        if isinstance(nid, bool) or isinstance(nid, float):
            issues.append(Issue(rel, "note_id_type", "%s note_id 类型无效（%s）" % (loc, type(nid).__name__), line=line))
            return None
        if isinstance(nid, int):
            issues.append(Issue(rel, "note_id_type", "%s note_id 是数字，已按字符串处理" % loc, "warning", line))
        nid = str(nid).strip() or None
    rec["note_id"] = nid
    topics = _topic_ids(rec.pop("topics")) + _topic_ids(rec.pop("topic_id"))
    if not topics and dir_topic:
        topics = [dir_topic]
    rec["topics"] = list(dict.fromkeys(topics))
    rec["topic_status"] = "ok" if rec["topics"] else UNKNOWN
    cc = rec["content_complete"]
    rec["content_complete"] = _as_bool(cc) if cc is not None else None
    if cc is not None and rec["content_complete"] is None:
        issues.append(Issue(rel, "content_complete_type", "%s content_complete 不是布尔值" % loc, line=line))
        rec["content_complete"] = False
    for k in ("title", "content", "ref_content", "created_at", "updated_at", "note_type"):
        if rec[k] is not None and not isinstance(rec[k], str):
            rec[k] = str(rec[k])
    rec["title"] = rec["title"] or ""
    if not rec["content"].strip():
        issues.append(Issue(rel, "empty_content", "%s 正文为空" % loc, "warning", line))
    if rec["content_complete"] is False:
        issues.append(Issue(rel, "content_incomplete", "%s 正文不完整（content_complete=false）" % loc,
                            "warning", line))
    rec["source_line"] = line
    return rec


# ---------------------------------------------------------------------------
# Adapters: (text, rel, issues) -> [(line, obj)]
# ---------------------------------------------------------------------------


def _front_matter(text: str) -> Tuple[Dict[str, Any], str]:
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end < 0:
        return {}, text
    meta: Dict[str, Any] = {}
    for line in text[3:end].splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            v = v.strip()
            if v.startswith("[") and v.endswith("]"):
                v = [x.strip().strip("'\"") for x in v[1:-1].split(",") if x.strip()]
            elif v.lower() in ("true", "false"):
                v = v.lower() == "true"
            meta[k.strip()] = v
    body = text[end + 4:]
    return meta, body.lstrip("\n")


def adapt_markdown(text: str, rel: str, issues: List[Issue]):
    meta, body = _front_matter(text)
    obj = dict(meta)
    obj["content"] = body
    if not obj.get("title"):
        first = next((l.strip() for l in body.splitlines() if l.strip()), "")
        obj["title"] = first.lstrip("# ").strip()
    return [(0, obj)]


def adapt_json(text: str, rel: str, issues: List[Issue]):
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        trunc = e.pos >= len(text.rstrip()) - 1 or e.msg.startswith("Unterminated string")
        issues.append(Issue(rel, "json_truncated" if trunc else "json_invalid",
                            "%s JSON %s（第 %d 行）" % (rel, "被截断" if trunc else "无法解析", e.lineno)))
        return []
    if isinstance(data, dict) and isinstance(data.get("notes"), list):
        data = data["notes"]
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        issues.append(Issue(rel, "json_invalid", "%s 顶层既不是对象也不是数组" % rel))
        return []
    out = []
    for i, obj in enumerate(data, 1):
        if isinstance(obj, dict):
            out.append((i, obj))
        else:
            issues.append(Issue(rel, "json_invalid", "%s 第 %d 项不是对象" % (rel, i), line=i))
    return out


def adapt_jsonl(text: str, rel: str, issues: List[Issue]):
    out = []
    lines = text.splitlines()
    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            last = n == len(lines) or all(not l.strip() for l in lines[n:])
            code = "json_truncated" if last and not text.endswith("\n") else "jsonl_line_invalid"
            issues.append(Issue(rel, code, "%s:%d 行 JSON %s" % (rel, n, "被截断" if code == "json_truncated" else "无法解析"), line=n))
            continue
        if not isinstance(obj, dict):
            issues.append(Issue(rel, "jsonl_line_invalid", "%s:%d 行不是对象" % (rel, n), line=n))
            continue
        out.append((n, obj))
    return out


def adapt_csv(text: str, rel: str, issues: List[Issue]):
    out = []
    try:
        reader = csv.DictReader(io.StringIO(text))
        for n, row in enumerate(reader, 2):
            if None in row:
                issues.append(Issue(rel, "csv_error", "%s:%d 行列数多于表头" % (rel, n), line=n))
                row.pop(None)
            out.append((n, {k: v for k, v in row.items() if k is not None and v not in (None, "")}))
    except csv.Error as e:
        issues.append(Issue(rel, "csv_error", "%s CSV 解析失败：%s" % (rel, e)))
    return out


ADAPTERS = {".md": adapt_markdown, ".markdown": adapt_markdown, ".txt": adapt_markdown,
            ".json": adapt_json, ".jsonl": adapt_jsonl, ".csv": adapt_csv}


# ---------------------------------------------------------------------------
# Store helpers
# ---------------------------------------------------------------------------


def _load_json(path: str, default):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _write_json(path: str, data) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.write("\n")
    os.replace(tmp, path)


def load_records(store_dir: str, current_only: bool = True) -> List[dict]:
    path = os.path.join(store_dir, "records.jsonl")
    out = []
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    r = json.loads(line)
                    if r.get("current") or not current_only:
                        out.append(r)
    return out


def _write_records(store_dir: str, records: List[dict]) -> None:
    path = os.path.join(store_dir, "records.jsonl")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
    os.replace(tmp, path)


def _copy_readonly(src: str, store_dir: str, sha: str) -> str:
    d = os.path.join(store_dir, "raw", sha)
    os.makedirs(d, exist_ok=True)
    dst = os.path.join(d, os.path.basename(src))
    if not os.path.exists(dst):
        shutil.copyfile(src, dst)  # bytes only; source untouched
    os.chmod(dst, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)  # 0444
    return os.path.relpath(dst, store_dir)


def _dir_topic(rel: str, topic_map: Dict[str, str]) -> Optional[str]:
    parts = rel.replace("\\", "/").split("/")[:-1]
    for i in range(len(parts) - 1, -1, -1):  # innermost directory wins
        p = parts[i]
        if p in topic_map:
            return topic_map[p]
        if i + 1 < len(parts) and p.lower() in TOPIC_DIR_MARKERS and parts[i + 1].lower() not in TOPIC_DIR_MARKERS:
            return topic_map.get(parts[i + 1], parts[i + 1])
    return None


def _record_key(rec: dict, rel: str, idx: int) -> str:
    if rec.get("note_id"):
        return "note:" + rec["note_id"]
    sid = parse_skill_id(rec.get("title") or "") or parse_skill_id((rec.get("content") or "")[:200])
    return "file:%s#%s" % (rel, sid or idx)


def parse_file(fp: str, rel: str, size: int, topic_map: Dict[str, str],
               issues: List[Issue]) -> List[Tuple[int, int, Optional[dict]]]:
    """Parse one export file -> [(index, line, record or None if rejected)]. Never writes."""
    name = os.path.basename(fp)
    ext = os.path.splitext(name)[1].lower()
    adapter = ADAPTERS.get(ext)
    if adapter is None:
        issues.append(Issue(rel, "unsupported_file", "%s 扩展名不支持，已存入 raw 但未解析" % rel, "warning"))
        return []
    if size == 0:
        issues.append(Issue(rel, "empty_file", "%s 是空文件" % rel))
        return []
    with open(fp, "rb") as fh:
        data = fh.read()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        issues.append(Issue(rel, "encoding_error", "%s 不是有效 UTF-8（字节 %d）" % (rel, e.start)))
        return []
    if not text.strip():
        issues.append(Issue(rel, "empty_file", "%s 只有空白字符" % rel))
        return []
    objs = adapter(text, rel, issues)
    backup = ext == ".jsonl" and any(BACKUP_KEYS <= set(o) for _, o in objs[:20])
    dtopic = _dir_topic(rel, topic_map)
    out = []
    for idx, (line, obj) in enumerate(objs):
        rec = normalize_record(obj, rel, line, issues, dtopic, backup)
        if rec is not None:
            rec["format_adapter"] = "backup_jsonl" if backup else adapter.__name__.replace("adapt_", "")
        out.append((idx, line, rec))
    return out


def iter_source_records(src_dir: str, topic_map: Optional[Dict[str, str]] = None,
                        norm: NormalizeOptions = DEFAULT_NORM):
    """Parse an export directory in memory (no store, no copies): yields finished records."""
    issues: List[Issue] = []
    for root, dirs, files in os.walk(os.path.abspath(src_dir)):
        dirs.sort()
        for name in sorted(files):
            fp = os.path.join(root, name)
            if name == BACKUP_MANIFEST_NAME or os.path.islink(fp) or not os.path.isfile(fp):
                continue
            rel = os.path.relpath(fp, src_dir).replace(os.sep, "/")
            for idx, line, rec in parse_file(fp, rel, os.path.getsize(fp), topic_map or {}, issues):
                if rec is None:
                    continue
                rec["record_key"] = _record_key(rec, rel, idx)
                rec["fingerprint"] = content_hash((rec["title"] or "") + "\n" + rec["content"], norm)
                yield rec


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------


def import_dir(src_dir: str, store_dir: str, topic_map: Optional[Dict[str, str]] = None,
               now: Optional[_dt.datetime] = None, norm: NormalizeOptions = DEFAULT_NORM) -> dict:
    """Import every file under ``src_dir`` into ``store_dir``. Returns the import report."""
    src_dir = os.path.abspath(src_dir)
    store_dir = os.path.abspath(store_dir)
    if store_dir == src_dir or store_dir.startswith(src_dir + os.sep):
        raise ValueError("store_dir 不能位于 src_dir 内（防止改动原始导出目录）")
    os.makedirs(store_dir, exist_ok=True)
    topic_map = topic_map or {}
    ts = _now_iso(now)
    mpath = os.path.join(store_dir, "manifest.json")
    manifest = _load_json(mpath, {"schema": MANIFEST_SCHEMA, "files": [], "imports": []})
    known_sha = {f["sha256"]: f for f in manifest["files"]}
    all_records = load_records(store_dir, current_only=False)
    current: Dict[str, dict] = {r["record_key"]: r for r in all_records if r.get("current")}
    issues: List[Issue] = []
    stats = {"files_seen": 0, "files_imported": 0, "files_skipped_same_sha": 0, "new_file_versions": 0,
             "records_added": 0, "records_new_version": 0, "records_unchanged": 0,
             "records_rejected": 0}
    incomplete: List[dict] = []
    batch_ids: Dict[str, str] = {}

    for root, dirs, files in os.walk(src_dir):
        dirs.sort()
        for name in sorted(files):
            fp = os.path.join(root, name)
            rel = os.path.relpath(fp, src_dir).replace(os.sep, "/")
            if os.path.islink(fp) or not os.path.isfile(fp):
                issues.append(Issue(rel, "unsupported_file", "%s 不是普通文件，未导入" % rel, "warning"))
                continue
            stats["files_seen"] += 1
            sha = sha256_file(fp)
            size = os.path.getsize(fp)
            if sha in known_sha:
                stats["files_skipped_same_sha"] += 1
                prev = known_sha[sha]
                if prev["name"] != rel and rel not in prev.setdefault("aliases", []):
                    prev["aliases"].append(rel)
                continue
            same_name = [f for f in manifest["files"] if f["name"] == rel]
            version = max([f["version"] for f in same_name], default=0) + 1
            for f in same_name:
                f["current"] = False
            if same_name:
                stats["new_file_versions"] += 1
            raw_rel = _copy_readonly(fp, store_dir, sha)
            entry = {"name": rel, "sha256": sha, "size": size, "imported_at": ts, "version": version,
                     "raw_path": raw_rel, "current": True}
            manifest["files"].append(entry)
            known_sha[sha] = entry
            stats["files_imported"] += 1

            if name == BACKUP_MANIFEST_NAME:
                _ingest_backup_manifest(fp, rel, store_dir, issues)
                continue
            parsed = parse_file(fp, rel, size, topic_map, issues)
            for idx, line, rec in parsed:
                if rec is None:
                    stats["records_rejected"] += 1
                    continue
                key = _record_key(rec, rel, idx)
                if rec["note_id"]:
                    if rec["note_id"] in batch_ids and batch_ids[rec["note_id"]] != "%s:%d" % (rel, line):
                        issues.append(Issue(rel, "duplicate_note_id_in_batch",
                                            "%s:%d note_id 在本次导入中重复出现" % (rel, line), "warning", line))
                    batch_ids[rec["note_id"]] = "%s:%d" % (rel, line)
                fp_hash = content_hash((rec["title"] or "") + "\n" + rec["content"], norm)
                rec.update(record_key=key, fingerprint=fp_hash, source_file=rel, source_sha256=sha,
                           imported_at=ts)
                if rec["content_complete"] is False:
                    incomplete.append({"record_key": key, "file": rel, "line": line})
                old = current.get(key)
                if old and old["fingerprint"] == fp_hash and old.get("content_complete") == rec["content_complete"]:
                    stats["records_unchanged"] += 1
                    continue
                if old:
                    old["current"] = False
                    rec["version"] = old["version"] + 1
                    stats["records_new_version"] += 1
                else:
                    rec["version"] = 1
                    stats["records_added"] += 1
                rec["current"] = True
                all_records.append(rec)
                current[key] = rec

    manifest["imports"].append({"at": ts, **{k: stats[k] for k in ("files_imported", "files_skipped_same_sha",
                                                                    "records_added", "records_new_version")}})
    _write_json(mpath, manifest)
    _write_records(store_dir, all_records)
    errors = [i for i in issues if i["severity"] == "error"]
    report = {"imported_at": ts, "stats": stats, "issues": issues,
              "error_count": len(errors), "warning_count": len(issues) - len(errors),
              "incomplete_notes": incomplete, "manifest_version": MANIFEST_SCHEMA}
    _write_json(os.path.join(store_dir, "last_import_report.json"), report)
    return report


def _ingest_backup_manifest(fp: str, rel: str, store_dir: str, issues: List[Issue]) -> None:
    """ASSUMED format: {"expected_count": int, "failures": [...], "pending_changes": [...]}."""
    try:
        with open(fp, "r", encoding="utf-8-sig") as fh:
            data = json.load(fh)
        if not isinstance(data, dict) or not isinstance(data.get("expected_count"), int):
            raise ValueError("expected_count 缺失或不是整数")
    except (ValueError, UnicodeDecodeError) as e:
        issues.append(Issue(rel, "backup_manifest_invalid", "%s 无法解析：%s" % (rel, e)))
        return
    status = {"expected_count": data["expected_count"],
              "failures": list(data.get("failures") or []),
              "pending_changes": list(data.get("pending_changes") or []),
              "source_file": rel}
    _write_json(os.path.join(store_dir, "backup_status.json"), status)


def load_backup_status(store_dir: str) -> Optional[dict]:
    return _load_json(os.path.join(store_dir, "backup_status.json"), None)


def load_last_report(store_dir: str) -> Optional[dict]:
    return _load_json(os.path.join(store_dir, "last_import_report.json"), None)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="离线导入导出的笔记（原始库只读）。")
    ap.add_argument("src", help="导出目录")
    ap.add_argument("store", help="导入库目录")
    ap.add_argument("--topic-map", help="JSON 文件：导出目录名到知识库 ID 的对应表")
    ap.add_argument("--summary-only", action="store_true", help="只输出汇总")
    args = ap.parse_args(argv)
    tmap = _load_json(args.topic_map, {}) if args.topic_map else {}
    rep = import_dir(args.src, args.store, tmap)
    if args.summary_only:
        rep = {k: v for k, v in rep.items() if k != "issues"}
    dump_json(rep)
    return 1 if rep["error_count"] else 0


if __name__ == "__main__":
    sys.exit(main())
