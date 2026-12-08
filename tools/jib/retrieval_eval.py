"""Offline retrieval evaluation (no network).

questions.jsonl : {"qid", "query", "lang": "zh"|"en"|"mix", "expected": ["SK-001", ...],
                   "domain", "related": [...optional whitelist...]}
                  ``expected: []`` marks a negative (unrelated) question.
results.jsonl   : {"qid", "ranked": [{"card_id" | "note_title" | "title", "snippet"}], "latency_ms"}

Metrics: Top-1/5/10 hit rate, MRR (by first expected card in the ranked list),
grouped by lang and domain; duplicate ratio (same card at several ranks);
irrelevant ratio (ranked items in neither expected nor related); latency stats;
negative questions with any result.

CLI: python3 -m tools.jib.retrieval_eval questions.jsonl results.jsonl [--json out.json] [--markdown out.md] [--k 10]
"""

import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import json
import re
import statistics
import sys
from collections import defaultdict
from typing import Dict, List, Optional

from .common import dump_json

_SK = re.compile(r"(?<![A-Za-z])SK\s?[-－_–—]?\s?(\d{1,4})(?!\d)", re.I)


def parse_card_id(text: Optional[str]) -> Optional[str]:
    """Extract the canonical SK id from a card id or note title.

    Accepts 'SK-123｜…', '【技能卡 SK-123】…', 'sk_12', 'SK－007', 'SK 7'. Returns 'SK-123' / 'SK-007'.
    """
    if not text:
        return None
    m = _SK.search(str(text))
    return "SK-%03d" % int(m.group(1)) if m else None


def item_id(item) -> Optional[str]:
    if isinstance(item, str):
        return parse_card_id(item)
    for key in ("card_id", "id", "note_title", "title"):
        cid = parse_card_id(item.get(key))
        if cid:
            return cid
    return None


def load_jsonl(path: str) -> List[dict]:
    out = []
    with open(path, "r", encoding="utf-8-sig") as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def _canon_list(xs) -> List[str]:
    return [c for c in (parse_card_id(x) for x in (xs or [])) if c]


def evaluate(questions: List[dict], results: List[dict], k: int = 10) -> dict:
    res_by_q = {r["qid"]: r for r in results}
    per_q = []
    for q in questions:
        expected = set(_canon_list(q.get("expected")))
        related = set(_canon_list(q.get("related")))
        r = res_by_q.get(q["qid"], {})
        ranked = (r.get("ranked") or [])[:k]
        ids = [item_id(it) for it in ranked]
        first_rank = None
        for pos, cid in enumerate(ids, 1):
            if cid and cid in expected:
                first_rank = pos
                break
        seen = set()
        dup = 0
        for cid in ids:
            if cid is None:
                continue
            if cid in seen:
                dup += 1
            seen.add(cid)
        irrelevant = sum(1 for cid in ids if cid is None or (cid not in expected and cid not in related))
        per_q.append({
            "qid": q["qid"], "lang": q.get("lang", "unknown"), "domain": q.get("domain", "unknown"),
            "negative": not expected, "expected": sorted(expected), "found_rank": first_rank,
            "n_ranked": len(ids), "unparsed": sum(1 for c in ids if c is None),
            "duplicates": dup, "irrelevant": irrelevant,
            "latency_ms": r.get("latency_ms"), "missing_result": q["qid"] not in res_by_q,
        })

    def agg(rows: List[dict]) -> dict:
        pos = [x for x in rows if not x["negative"]]
        n = len(pos)
        tot_ranked = sum(x["n_ranked"] for x in rows)

        def hit(kk):
            return round(sum(1 for x in pos if x["found_rank"] and x["found_rank"] <= kk) / n, 4) if n else None
        lat = [x["latency_ms"] for x in rows if isinstance(x["latency_ms"], (int, float))]
        neg = [x for x in rows if x["negative"]]
        return {
            "questions": len(rows), "positive": n, "negative": len(neg),
            "top1": hit(1), "top5": hit(5), "top10": hit(10),
            "mrr": round(sum(1.0 / x["found_rank"] for x in pos if x["found_rank"]) / n, 4) if n else None,
            "duplicate_ratio": round(sum(x["duplicates"] for x in rows) / tot_ranked, 4) if tot_ranked else 0.0,
            "irrelevant_ratio": round(sum(x["irrelevant"] for x in pos) / max(1, sum(x["n_ranked"] for x in pos)), 4) if pos else None,
            "negative_with_results": round(sum(1 for x in neg if x["n_ranked"]) / len(neg), 4) if neg else None,
            "latency_ms_mean": round(statistics.mean(lat), 1) if lat else None,
            "latency_ms_p50": round(statistics.median(lat), 1) if lat else None,
            "latency_ms_p95": round(sorted(lat)[max(0, int(round(0.95 * len(lat))) - 1)], 1) if lat else None,
            "missing_results": sum(1 for x in rows if x["missing_result"]),
        }

    by_lang: Dict[str, List[dict]] = defaultdict(list)
    by_domain: Dict[str, List[dict]] = defaultdict(list)
    for x in per_q:
        by_lang[x["lang"]].append(x)
        by_domain[x["domain"]].append(x)
    return {
        "k": k,
        "overall": agg(per_q),
        "by_lang": {kk: agg(v) for kk, v in sorted(by_lang.items())},
        "by_domain": {kk: agg(v) for kk, v in sorted(by_domain.items())},
        "misses": [x["qid"] for x in per_q if not x["negative"] and not x["found_rank"]],
        "per_question": per_q,
    }


def _pct(x) -> str:
    return "-" if x is None else "%.1f%%" % (x * 100)


def to_markdown(rep: dict) -> str:
    cols = ["组", "题数", "Top-1", "Top-5", "Top-10", "MRR", "重复片段", "无关召回", "负例有召回", "P50 延迟"]
    lines = ["# 检索评测报告", "", "K = %d" % rep["k"], ""]

    def row(name, a):
        return "| %s | %d | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            name, a["questions"], _pct(a["top1"]), _pct(a["top5"]), _pct(a["top10"]),
            "-" if a["mrr"] is None else "%.3f" % a["mrr"], _pct(a["duplicate_ratio"]),
            _pct(a["irrelevant_ratio"]), _pct(a["negative_with_results"]),
            "-" if a["latency_ms_p50"] is None else "%s ms" % a["latency_ms_p50"])
    lines += ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols), row("全部", rep["overall"])]
    for k, a in rep["by_lang"].items():
        lines.append(row("语言:" + k, a))
    for k, a in rep["by_domain"].items():
        lines.append(row("领域:" + k, a))
    lines += ["", "## 未命中问题", "", ", ".join(rep["misses"]) or "无", ""]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="离线检索评估。")
    ap.add_argument("questions", help="题目文件")
    ap.add_argument("results", help="检索结果文件")
    ap.add_argument("--k", type=int, default=10, help="取前 k 条")
    ap.add_argument("--json", help="把 JSON 报告写到这里")
    ap.add_argument("--markdown", help="把 Markdown 报告写到这里")
    args = ap.parse_args(argv)
    rep = evaluate(load_jsonl(args.questions), load_jsonl(args.results), args.k)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(rep, fh, ensure_ascii=False, indent=2)
    md = to_markdown(rep)
    if args.markdown:
        with open(args.markdown, "w", encoding="utf-8") as fh:
            fh.write(md)
    if not args.json and not args.markdown:
        dump_json({k: v for k, v in rep.items() if k != "per_question"})
    else:
        sys.stdout.write(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
