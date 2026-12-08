"""Unified index over imported records.

Outputs (into ``out_dir``): skill_index.json, skill_index.csv, knowledge_audit.json,
duplicate_report.md, missing_ids.md, source_quality_report.md.

Counts are kept separate - the highest id is NEVER used as the card count:
notes total, cards (new / old), unique ids, highest id, coverage = unique / highest,
duplicate ids, missing ids. The ``SK`` and ``SK-JHS`` series are counted independently.

Version / full-index rules:
  * ``version`` field (default ``v1.0``). Versions listed in ``FROZEN_VERSIONS`` (``v0.1``,
    the historical sample index) are never overwritten; writing a different version into a
    directory that already holds an index is refused.
  * ``is_full_index`` is true only when: a backup manifest gives the expected count AND
    expected count == notes with complete content == notes indexed, no failures (backup
    failures or import errors), no notes with content_complete=false, and no unprocessed
    changes recorded during the backup.

CLI: python3 -m tools.jib.core.unified_index STORE_DIR OUT_DIR [--version v1.0]
"""

import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import csv
import datetime as _dt
import json
import os
import sys
from collections import Counter, defaultdict
from typing import Dict, List, Optional

from .. import knowledge_audit
from ..common import dump_json
from .card_schema import FIELDS, SERIES, UNKNOWN, is_card, parse_card, split_id
from .config import normalize_review
from .dedup import DEFAULT_NORM, NormalizeOptions, exact_duplicates, near_duplicates
from .importer import load_backup_status, load_last_report, load_records

DEFAULT_VERSION = "v1.0"
FROZEN_VERSIONS = ("v0.1",)
OUTPUT_FILES = ("skill_index.json", "skill_index.csv", "knowledge_audit.json",
                "duplicate_report.md", "missing_ids.md", "source_quality_report.md")


class IndexVersionError(RuntimeError):
    pass


def _is_complete(rec: dict) -> bool:
    cc = rec.get("content_complete")
    if cc is False:
        return False
    return bool((rec.get("content") or "").strip())


def compress_ranges(nums: List[int]) -> List[str]:
    out, nums = [], sorted(set(nums))
    i = 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        out.append(str(nums[i]) if i == j else "%d-%d" % (nums[i], nums[j]))
        i = j + 1
    return out


def series_stats(cards: List[dict]) -> Dict[str, dict]:
    out = {}
    for series in SERIES:
        sc = [c for c in cards if c.get("id_series") == series]
        by_id: Dict[str, List[str]] = defaultdict(list)
        nums = set()
        for c in sc:
            by_id[c["skill_id"]].append(c["record_key"])
            nums.add(split_id(c["skill_id"])[1])
        max_id = max(nums) if nums else 0
        missing = [n for n in range(1, max_id + 1) if n not in nums]
        out[series] = {
            "cards_total": len(sc),
            "cards_new": sum(1 for c in sc if c["format"] == "new"),
            "cards_old": sum(1 for c in sc if c["format"] == "old"),
            "unique_ids": len(nums),
            "max_id": max_id,
            "coverage": round(len(nums) / max_id, 4) if max_id else None,
            "duplicate_ids": [{"id": k, "record_keys": v} for k, v in sorted(by_id.items()) if len(v) > 1],
            "missing_ids": missing,
        }
    return out


def full_index_check(records: List[dict], backup: Optional[dict], import_report: Optional[dict]) -> dict:
    expected = backup.get("expected_count") if backup else None
    complete = sum(1 for r in records if _is_complete(r))
    incomplete = [r["record_key"] for r in records if r.get("content_complete") is False]
    failures = list((backup or {}).get("failures") or [])
    import_errors = [i for i in (import_report or {}).get("issues", []) if i.get("severity") == "error"]
    pending = list((backup or {}).get("pending_changes") or [])
    reasons = []
    if expected is None:
        reasons.append("没有备份清单（expected_count 未知）")
    elif expected != complete:
        reasons.append("清单数 %d ≠ 正文完整数 %d" % (expected, complete))
    if expected is not None and expected != len(records):
        reasons.append("清单数 %d ≠ 已索引笔记数 %d" % (expected, len(records)))
    if incomplete:
        reasons.append("%d 条笔记 content_complete=false" % len(incomplete))
    if failures:
        reasons.append("备份失败项 %d 条" % len(failures))
    if import_errors:
        reasons.append("导入错误 %d 条" % len(import_errors))
    if pending:
        reasons.append("备份期间有 %d 条未处理变更" % len(pending))
    return {"is_full_index": not reasons, "expected_count": expected, "complete_count": complete,
            "indexed_count": len(records), "incomplete_notes": incomplete,
            "failure_count": len(failures), "import_error_count": len(import_errors),
            "pending_change_count": len(pending), "reasons": reasons}


def build_index(records: List[dict], backup: Optional[dict] = None, import_report: Optional[dict] = None,
                version: str = DEFAULT_VERSION, norm: NormalizeOptions = DEFAULT_NORM,
                near_threshold: float = 0.8, ngram: int = 3, now: Optional[_dt.datetime] = None) -> dict:
    cards = []
    for r in records:
        c = parse_card(r.get("content") or "", r.get("title") or "")
        if not is_card(c):
            continue
        c.update(note_id=r.get("note_id") or UNKNOWN, record_key=r["record_key"],
                 title=r.get("title") or "", topics=r.get("topics") or [],
                 content_complete=r.get("content_complete"))
        cards.append(c)
    sstats = series_stats(cards)
    check = full_index_check(records, backup, import_report)
    items = [(r["record_key"], r.get("content") or "") for r in records]
    exact = exact_duplicates(items, norm)
    near = near_duplicates(items, near_threshold, ngram, norm)
    content_by_key = {r["record_key"]: r.get("content") or "" for r in records}
    audit_in = [{"source": c["record_key"], "title": c["title"], "content": content_by_key[c["record_key"]],
                 "id": c["skill_id"] if c["skill_id"] != UNKNOWN else None} for c in cards]
    audit = knowledge_audit.audit(audit_in)
    stats = {
        "notes_total": len(records),
        "non_card_notes": len(records) - len(cards),
        "cards_total": len(cards),
        "cards_new": sum(1 for c in cards if c["format"] == "new"),
        "cards_old": sum(1 for c in cards if c["format"] == "old"),
        "cards_without_id": sum(1 for c in cards if c["skill_id"] == UNKNOWN),
        "topic_unknown_notes": sum(1 for r in records if r.get("topic_status") != "ok"),
        "exact_duplicate_groups": len(exact),
        "near_duplicate_pairs": len(near),
        "series": sstats,
    }
    return {
        "version": version,
        "generated_at": (now or _dt.datetime.now(_dt.timezone.utc)).isoformat(timespec="seconds"),
        "is_full_index": check["is_full_index"],
        "full_index_check": check,
        "dedup_config": {"normalize": norm.__dict__, "near_threshold": near_threshold, "ngram": ngram},
        "stats": stats,
        "cards": cards,
        "exact_duplicates": exact,
        "near_duplicates": near,
        "audit": audit,
        "import_issues": (import_report or {}).get("issues", []),
    }


# ---------------------------------------------------------------------------
# Writers
# ---------------------------------------------------------------------------


def _cell(v) -> str:
    if isinstance(v, list):
        return "; ".join(str(x) for x in v)
    if isinstance(v, dict):
        return json.dumps(v, ensure_ascii=False)
    return "" if v is None else str(v)


def _guard_version(out_dir: str, version: str, frozen=FROZEN_VERSIONS) -> None:
    p = os.path.join(out_dir, "skill_index.json")
    if not os.path.exists(p):
        return
    with open(p, "r", encoding="utf-8") as fh:
        existing = json.load(fh).get("version")
    if existing in frozen:
        raise IndexVersionError("目录中是历史索引 %s，只读保留，不覆盖；请换目录" % existing)
    if existing != version:
        raise IndexVersionError("目录中已有索引 %s，不能写入 %s；请换目录" % (existing, version))


def _md_full(idx: dict) -> List[str]:
    chk = idx["full_index_check"]
    flag = "是" if idx["is_full_index"] else "否"
    lines = ["索引版本：%s ｜ 全量索引：**%s** ｜ 生成时间：%s" % (idx["version"], flag, idx["generated_at"])]
    if chk["reasons"]:
        lines.append("非全量原因：" + "；".join(chk["reasons"]))
    return lines + [""]


def duplicate_md(idx: dict) -> str:
    out = ["# 重复检测报告", ""] + _md_full(idx)
    for series, s in idx["stats"]["series"].items():
        out += ["## 重复编号（%s 系列）" % series, ""]
        out += ["- %s：%d 条（%s）" % (d["id"], len(d["record_keys"]), ", ".join(d["record_keys"]))
                for d in s["duplicate_ids"]] or ["无"]
        out.append("")
    out += ["## 精确重复（正文标准化后 sha256 相同）", ""]
    out += ["- %s…：%s" % (g["hash"][:12], ", ".join(g["keys"])) for g in idx["exact_duplicates"]] or ["无"]
    cfg = idx["dedup_config"]
    out += ["", "## 近似重复（字符 %d-gram Jaccard ≥ %.2f）" % (cfg["ngram"], cfg["near_threshold"]), ""]
    out += ["- %s ~ %s（%.3f）" % (p["a"], p["b"], p["jaccard"]) for p in idx["near_duplicates"]] or ["无"]
    a = idx["audit"]
    out += ["", "## 标题近似（knowledge_audit）", ""]
    out += ["- %s ~ %s（%.3f）" % (d["a"], d["b"], d["ratio"]) for d in a["similar_titles"]] or ["无"]
    out += ["", "## 检索关键词重叠（knowledge_audit）", ""]
    out += ["- %s ~ %s（Jaccard %.3f）" % (d["a"], d["b"], d["jaccard"]) for d in a["keyword_overlaps"]] or ["无"]
    return "\n".join(out) + "\n"


def missing_md(idx: dict) -> str:
    out = ["# 缺号报告", ""] + _md_full(idx)
    out += ["注意：最高编号不等于卡片数量。覆盖率 = 唯一编号数 / 最高编号。", ""]
    for series, s in idx["stats"]["series"].items():
        cov = "-" if s["coverage"] is None else "%.1f%%" % (s["coverage"] * 100)
        out += ["## %s 系列" % series, "",
                "| 项目 | 数值 |", "|---|---|",
                "| 卡片数（新/旧） | %d（%d / %d） |" % (s["cards_total"], s["cards_new"], s["cards_old"]),
                "| 唯一编号数 | %d |" % s["unique_ids"],
                "| 最高编号 | %d |" % s["max_id"],
                "| 覆盖率 | %s |" % cov,
                "| 重复编号 | %d |" % len(s["duplicate_ids"]),
                "| 缺号数 | %d |" % len(s["missing_ids"]), "",
                "缺号：" + (", ".join(compress_ranges(s["missing_ids"])) or "无"), ""]
    return "\n".join(out) + "\n"


def _dist(values) -> List[str]:
    c = Counter(values)
    return ["| %s | %d |" % (k, v) for k, v in sorted(c.items(), key=lambda kv: (-kv[1], str(kv[0])))] or ["| - | 0 |"]


def quality_md(idx: dict) -> str:
    cards = idx["cards"]
    st = idx["stats"]
    out = ["# 来源质量报告", ""] + _md_full(idx)
    out += ["| 项目 | 数量 |", "|---|---|",
            "| 笔记总数 | %d |" % st["notes_total"], "| 技能卡（新格式） | %d |" % st["cards_new"],
            "| 技能卡（旧格式） | %d |" % st["cards_old"], "| 非技能卡笔记 | %d |" % st["non_card_notes"],
            "| 知识库归属未知的笔记 | %d |" % st["topic_unknown_notes"],
            "| 无编号的技能卡 | %d |" % st["cards_without_id"],
            "| 正文不完整（content_complete=false） | %d |" % len(idx["full_index_check"]["incomplete_notes"]), ""]
    for title, key in [("证据等级（照抄卡片，不推测）", "evidence_grade"), ("原文核对状态", "source_check_status"),
                       ("审核状态（原文）", "review_status"), ("测试状态", "test_status")]:
        out += ["## " + title, "", "| 值 | 卡片数 |", "|---|---|"] + _dist(c[key] for c in cards) + [""]
    out += ["## 审核状态（归一化，unknown 视为低于下限）", "", "| 级别 | 卡片数 |", "|---|---|"]
    out += _dist(normalize_review(c["review_status"]) for c in cards) + [""]
    nosrc = [c["skill_id"] for c in cards if c["sources"] == UNKNOWN]
    out += ["## 缺少来源的卡片", "", ", ".join(nosrc) or "无", ""]
    warn = Counter(w for c in cards for w in c["parse_warnings"])
    out += ["## 解析警告", "", "| 警告 | 次数 |", "|---|---|"] + _dist(warn.elements()) + [""]
    codes = Counter(i["code"] for i in idx["import_issues"])
    out += ["## 导入完整性问题（最近一次导入）", "", "| 代码 | 次数 |", "|---|---|"] + _dist(codes.elements()) + [""]
    return "\n".join(out) + "\n"


def write_index(idx: dict, out_dir: str, frozen=FROZEN_VERSIONS) -> List[str]:
    os.makedirs(out_dir, exist_ok=True)
    _guard_version(out_dir, idx["version"], frozen)
    paths = []

    def w(name, text):
        p = os.path.join(out_dir, name)
        with open(p, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        paths.append(p)

    main = {k: idx[k] for k in ("version", "generated_at", "is_full_index", "full_index_check",
                                "dedup_config", "stats", "cards")}
    w("skill_index.json", json.dumps(main, ensure_ascii=False, indent=2) + "\n")
    cols = FIELDS + ["id_series", "note_id", "record_key", "title", "topics"]
    with open(os.path.join(out_dir, "skill_index.csv"), "w", encoding="utf-8", newline="") as fh:
        wr = csv.writer(fh)
        wr.writerow(cols)
        for c in idx["cards"]:
            wr.writerow([_cell(c.get(k, UNKNOWN)) for k in cols])
    paths.append(os.path.join(out_dir, "skill_index.csv"))
    audit = {"version": idx["version"], "is_full_index": idx["is_full_index"],
             "stats": idx["stats"], "exact_duplicates": idx["exact_duplicates"],
             "near_duplicates": idx["near_duplicates"], "knowledge_audit": idx["audit"]}
    w("knowledge_audit.json", json.dumps(audit, ensure_ascii=False, indent=2) + "\n")
    w("duplicate_report.md", duplicate_md(idx))
    w("missing_ids.md", missing_md(idx))
    w("source_quality_report.md", quality_md(idx))
    return paths


def build_from_store(store_dir: str, version: str = DEFAULT_VERSION, **kw) -> dict:
    return build_index(load_records(store_dir), load_backup_status(store_dir),
                       load_last_report(store_dir), version=version, **kw)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="从导入库生成统一技能索引。")
    ap.add_argument("store", help="导入库目录")
    ap.add_argument("out", help="输出路径")
    ap.add_argument("--version", default=DEFAULT_VERSION, help="索引版本")
    ap.add_argument("--near-threshold", type=float, default=0.8, help="近似重复阈值")
    ap.add_argument("--ngram", type=int, default=3, help="n-gram 长度")
    args = ap.parse_args(argv)
    idx = build_from_store(args.store, args.version, near_threshold=args.near_threshold, ngram=args.ngram)
    write_index(idx, args.out)
    dump_json({"version": idx["version"], "is_full_index": idx["is_full_index"],
               "reasons": idx["full_index_check"]["reasons"],
               "stats": {k: v for k, v in idx["stats"].items() if k != "series"},
               "series": {k: {kk: vv for kk, vv in v.items() if kk not in ("missing_ids",)}
                          for k, v in idx["stats"]["series"].items()}})
    return 0


if __name__ == "__main__":
    sys.exit(main())
