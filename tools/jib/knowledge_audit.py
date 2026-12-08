"""Batch audit of skill cards.

Input: a directory of card files (*.md / *.txt, one card per file) or a JSONL file
(one ``{"id", "title", "content"[, "tags"]}`` per line).

Runs ``card_validator`` on every card and detects:
  * duplicate_id          the same SK id used by more than one card
  * similar_title         title similarity (difflib ratio) > --title-threshold (0.85)
  * keyword_overlap       Jaccard overlap of retrieval keywords > --kw-threshold (0.6)

CLI: python3 -m tools.jib.knowledge_audit <dir|cards.jsonl> [--ids ids.txt] [--markdown report.md]
"""

import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import difflib
import json
import os
import re
import sys
from collections import defaultdict
from typing import Dict, List, Optional, Set

from .card_validator import load_ids, parse_sk_ids, validate_card
from .common import dump_json, read_text


def load_cards(path: str) -> List[dict]:
    cards = []
    if os.path.isdir(path):
        for name in sorted(os.listdir(path)):
            if name.endswith((".md", ".txt")):
                fp = os.path.join(path, name)
                content = read_text(fp)
                first = next((l for l in content.splitlines() if l.strip()), "")
                cards.append({"source": fp, "title": first.strip() if "SK" in first.upper() else "",
                              "content": content, "id": None})
    else:
        with open(path, "r", encoding="utf-8-sig") as fh:
            for n, line in enumerate(fh, 1):
                line = line.strip()
                if not line:
                    continue
                obj = json.loads(line)
                cards.append({"source": "%s:%d" % (path, n), "title": obj.get("title", ""),
                              "content": obj.get("content", ""), "id": obj.get("id"),
                              "tags": obj.get("tags")})
    return cards


def card_id(card: dict) -> Optional[str]:
    for field in (card.get("id"), card.get("title"), (card.get("content") or "")[:200]):
        if field:
            ids = parse_sk_ids(str(field))
            if ids:
                return ids[0]
    return None


def norm_title(title: str) -> str:
    t = re.sub(r"【技能卡\s*SK-\d+】|SK-\d+", "", title or "", flags=re.I)
    t = re.sub(r"[\s｜|:：,，。.;；!！?？()（）\"“”'‘’\-_/]+", "", t)
    return t.lower()


def extract_keywords(content: str) -> Set[str]:
    kws: Set[str] = set()
    for line in content.splitlines():
        m = re.search(r"(检索关键词|英文检索词|中文检索词|关键词|keywords?)\s*[：:]\s*(.*)$", line, re.I)
        if m:
            for k in re.split(r"[;；,，、/｜|]", m.group(2)):
                k = k.strip().lower()
                if k:
                    kws.add(k)
    return kws


def jaccard(a: Set[str], b: Set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def audit(cards: List[dict], known: Optional[Set[str]] = None,
          title_threshold: float = 0.85, kw_threshold: float = 0.6) -> dict:
    results = []
    by_id: Dict[str, List[str]] = defaultdict(list)
    for c in cards:
        r = validate_card(c["content"], known, c.get("title", ""), c.get("tags"))
        cid = r.get("id") or card_id(c)
        r["id"] = cid
        r["source"] = c["source"]
        r["title"] = c.get("title", "")
        results.append(r)
        if cid:
            by_id[cid].append(c["source"])
    duplicates = [{"id": k, "sources": v} for k, v in sorted(by_id.items()) if len(v) > 1]

    similar, overlap = [], []
    titles = [norm_title(r["title"] or (c["content"].splitlines() or [""])[0]) for r, c in zip(results, cards)]
    kwsets = [extract_keywords(c["content"]) for c in cards]
    for i in range(len(cards)):
        for j in range(i + 1, len(cards)):
            if titles[i] and titles[j]:
                sm = difflib.SequenceMatcher(None, titles[i], titles[j])
                if sm.real_quick_ratio() > title_threshold and sm.quick_ratio() > title_threshold:
                    ratio = sm.ratio()
                    if ratio > title_threshold:
                        similar.append({"a": results[i]["id"], "b": results[j]["id"], "ratio": round(ratio, 3)})
            jac = jaccard(kwsets[i], kwsets[j])
            if jac > kw_threshold:
                overlap.append({"a": results[i]["id"], "b": results[j]["id"], "jaccard": round(jac, 3),
                                "shared": sorted(kwsets[i] & kwsets[j])[:10]})
    n_ok = sum(1 for r in results if r["ok"])
    return {
        "summary": {"cards": len(results), "valid": n_ok, "invalid": len(results) - n_ok,
                    "duplicate_ids": len(duplicates), "similar_titles": len(similar),
                    "keyword_overlaps": len(overlap)},
        "duplicates": duplicates,
        "similar_titles": similar,
        "keyword_overlaps": overlap,
        "cards": results,
    }


def to_markdown(rep: dict) -> str:
    s = rep["summary"]
    out = ["# 技能卡批量审计报告", "",
           "| 项目 | 数量 |", "|---|---|"]
    for k, label in [("cards", "卡片总数"), ("valid", "格式合格"), ("invalid", "格式不合格"),
                     ("duplicate_ids", "重复编号"), ("similar_titles", "标题近似对"),
                     ("keyword_overlaps", "关键词高度重叠对")]:
        out.append("| %s | %d |" % (label, s[k]))
    out += ["", "## 不合格卡片", ""]
    bad = [r for r in rep["cards"] if not r["ok"]]
    if not bad:
        out.append("无")
    for r in bad:
        out.append("- %s（%s）：%s" % (r["id"] or "?", r["template"], "；".join(e["message"] for e in r["errors"])))
    out += ["", "## 重复编号", ""] + (["- %s：%s" % (d["id"], ", ".join(d["sources"])) for d in rep["duplicates"]] or ["无"])
    out += ["", "## 标题近似", ""] + (["- %s ~ %s（%.3f）" % (d["a"], d["b"], d["ratio"]) for d in rep["similar_titles"]] or ["无"])
    out += ["", "## 关键词重叠", ""] + (["- %s ~ %s（Jaccard %.3f）" % (d["a"], d["b"], d["jaccard"]) for d in rep["keyword_overlaps"]] or ["无"])
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="批量审计技能卡。")
    ap.add_argument("input", help="技能卡目录或 JSONL 文件")
    ap.add_argument("--ids", help="已知 SK 编号清单文件")
    ap.add_argument("--title-threshold", type=float, default=0.85, help="标题相似度阈值")
    ap.add_argument("--kw-threshold", type=float, default=0.6, help="关键词相似度阈值")
    ap.add_argument("--markdown", help="同时把 Markdown 报告写到这个路径")
    ap.add_argument("--summary-only", action="store_true", help="只输出汇总")
    args = ap.parse_args(argv)
    known = load_ids(args.ids) if args.ids else None
    rep = audit(load_cards(args.input), known, args.title_threshold, args.kw_threshold)
    if args.markdown:
        with open(args.markdown, "w", encoding="utf-8") as fh:
            fh.write(to_markdown(rep))
    if args.summary_only:
        rep = {k: v for k, v in rep.items() if k != "cards"}
    dump_json(rep)
    return 0


if __name__ == "__main__":
    sys.exit(main())
