"""PHASE-004 P0: build the formal note allowlist used by the hook for read-by-id tools.

python3 -m tools.jib.phase4.build_note_allowlist --backup normalized.jsonl --index skill_index.json \
    --config ~/.jib/gateway.json --out ~/.jib/formal_note_ids.json [--include-sources]

A note is allowlisted only if it lives in a formal_whitelist topic AND
  * it is a skill card whose review status (from the unified index, never from the note itself)
    reaches the config's review_floor; or
  * it is a non-card source note and --include-sources is given.
Candidate / unknown-status cards never enter the list. Output is private (chmod 600): never commit it.
"""
import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import json
import os
from collections import Counter

from tools.jib.core.config import load_config, normalize_review, review_rank
from tools.jib.zh_cli import zh_json


def build(backup, index, cfg, include_sources=False):
    status = {str(c["note_id"]): c.get("review_status") for c in json.load(open(index, encoding="utf-8"))["cards"]}
    floor = review_rank(cfg.review_floor)
    ids, stats = [], Counter()
    for line in open(backup, encoding="utf-8"):
        r = json.loads(line)
        nid = str(r["note_id"])
        if str(r.get("topic_id")) not in cfg.formal_whitelist:
            stats["not_formal_topic"] += 1
            continue
        if nid in status:
            st = normalize_review(status[nid])
            if review_rank(st) >= floor:
                ids.append(nid); stats["card_ok"] += 1
            else:
                stats["card_below_floor:" + st] += 1
        elif include_sources:
            ids.append(nid); stats["source_ok"] += 1
        else:
            stats["source_excluded"] += 1
    return {"review_floor": cfg.review_floor, "include_sources": include_sources, "note_ids": ids, "stats": dict(stats)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backup", required=True, help="知识备份文件")
    ap.add_argument("--index", required=True, help="技能索引文件")
    ap.add_argument("--config", help="配置文件")
    ap.add_argument("--out", required=True, help="输出路径")
    ap.add_argument("--include-sources", action="store_true", help="同时输出来源明细")
    ns = ap.parse_args()
    res = build(ns.backup, ns.index, load_config(ns.config), ns.include_sources)
    with open(ns.out, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False)
    os.chmod(ns.out, 0o600)
    print(zh_json({"review_floor": res["review_floor"], "allowed": len(res["note_ids"]), "stats": res["stats"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
