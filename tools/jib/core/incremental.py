"""Incremental automation (read-only).

1. import the export directory into the store (``importer.import_dir``);
2. snapshot the export as parsed in memory: ``{record_key: {sha256, updated_at}}``
   (taken from the source directory, so notes missing from a newer export show as removed);
3. diff against the previous snapshot (added / removed / changed by sha256 or updated_at);
4. on any change (or first run / ``force``): rebuild the unified index, re-run duplicate
   detection and quality checks (both inside ``unified_index.build_index``), then call the
   optional ``bench_hook(index, diff)`` - the reserved interface for the bench engine;
5. save the snapshot and append a run log line.

Nothing here writes to the formal knowledge base. ``FormalKnowledgeBaseWriter`` is a stub:
every method raises ``NotEnabled``. "removed" notes are only reported, never deleted.

CLI: python3 -m tools.jib.core.incremental SRC_DIR STORE_DIR INDEX_DIR [--force]
"""

import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import datetime as _dt
import json
import os
import sys
from typing import Callable, Dict, List, Optional

from ..common import dump_json
from .importer import import_dir, iter_source_records
from .unified_index import DEFAULT_VERSION, build_from_store, write_index


class NotEnabled(RuntimeError):
    pass


class FormalKnowledgeBaseWriter:
    """Stub for writes to the formal knowledge base. Disabled: every call raises NotEnabled."""

    enabled = False

    def _refuse(self, *a, **kw):
        raise NotEnabled("正式知识库写入接口未启用（只读模式；写入须 Jason 确认并另行实现）")

    save_note = update_note = add_notes_to_topic = remove_note_from_topic = add_note_tags = _refuse

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return self._refuse


def take_snapshot(records: List[dict], now: Optional[_dt.datetime] = None) -> dict:
    notes = {}
    for r in records:
        notes[r["record_key"]] = {"sha256": r.get("fingerprint"), "updated_at": r.get("updated_at")}
    return {"taken_at": (now or _dt.datetime.now(_dt.timezone.utc)).isoformat(timespec="seconds"),
            "count": len(notes), "notes": notes}


def diff_snapshots(old: Optional[dict], new: dict) -> dict:
    o = (old or {}).get("notes", {})
    n = new.get("notes", {})
    added = sorted(k for k in n if k not in o)
    removed = sorted(k for k in o if k not in n)
    changed = []
    for k in sorted(set(o) & set(n)):
        sha_c = o[k].get("sha256") != n[k].get("sha256")
        upd_c = o[k].get("updated_at") != n[k].get("updated_at")
        if sha_c or upd_c:
            changed.append({"key": k, "sha256_changed": sha_c, "updated_at_changed": upd_c,
                            "suspicious": sha_c and not upd_c})
    return {"first_run": old is None, "added": added, "removed": removed, "changed": changed,
            "unchanged": len(set(o) & set(n)) - len(changed),
            "has_changes": bool(added or removed or changed)}


def _snap_dir(store_dir: str) -> str:
    return os.path.join(store_dir, "snapshots")


def latest_snapshot(store_dir: str) -> Optional[dict]:
    d = _snap_dir(store_dir)
    if not os.path.isdir(d):
        return None
    names = sorted(x for x in os.listdir(d) if x.endswith(".json"))
    if not names:
        return None
    with open(os.path.join(d, names[-1]), "r", encoding="utf-8") as fh:
        return json.load(fh)


def save_snapshot(store_dir: str, snap: dict) -> str:
    d = _snap_dir(store_dir)
    os.makedirs(d, exist_ok=True)
    existing = [x for x in os.listdir(d) if x.endswith(".json")]
    path = os.path.join(d, "snapshot-%06d.json" % (len(existing) + 1))
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(snap, fh, ensure_ascii=False, indent=2, sort_keys=True)
    return path


def run_incremental(src_dir: str, store_dir: str, index_dir: str, version: str = DEFAULT_VERSION,
                    bench_hook: Optional[Callable[[dict, dict], dict]] = None, force: bool = False,
                    topic_map: Optional[Dict[str, str]] = None, **index_kw) -> dict:
    rep = import_dir(src_dir, store_dir, topic_map)
    snap = take_snapshot(list(iter_source_records(src_dir, topic_map)))
    diff = diff_snapshots(latest_snapshot(store_dir), snap)
    summary = {"import": rep["stats"], "import_errors": rep["error_count"], "diff": {
        k: (len(v) if isinstance(v, list) else v) for k, v in diff.items()},
        "rebuilt": False, "bench": None}
    if diff["has_changes"] or diff["first_run"] or force:
        idx = build_from_store(store_dir, version, **index_kw)
        write_index(idx, index_dir)
        summary.update(rebuilt=True, version=idx["version"], is_full_index=idx["is_full_index"],
                       full_index_reasons=idx["full_index_check"]["reasons"],
                       quality={"cards": idx["audit"]["summary"],
                                "exact_duplicate_groups": len(idx["exact_duplicates"]),
                                "near_duplicate_pairs": len(idx["near_duplicates"])})
        if bench_hook is not None:
            summary["bench"] = bench_hook(idx, diff)
    summary["snapshot"] = os.path.basename(save_snapshot(store_dir, snap))
    with open(os.path.join(store_dir, "incremental_runs.jsonl"), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(dict(summary, at=snap["taken_at"]), ensure_ascii=False, sort_keys=True) + "\n")
    return summary


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="增量导入 → 比对差异 → 重建索引（只读）。")
    ap.add_argument("src", help="导出目录")
    ap.add_argument("store", help="导入库目录")
    ap.add_argument("index_dir", help="索引目录")
    ap.add_argument("--version", default=DEFAULT_VERSION, help="索引版本")
    ap.add_argument("--force", action="store_true", help="强制执行")
    args = ap.parse_args(argv)
    dump_json(run_incremental(args.src, args.store, args.index_dir, args.version, force=args.force))
    return 0


if __name__ == "__main__":
    sys.exit(main())
