"""PHASE-004 P0: offline retrieval experiments on a copy of the GetNote backup.

Nothing here writes to the live knowledge base. Variants are applied to an in-memory copy:
  base        BM25 (CJK bigrams + latin words) over title + content, all notes in scope
  +kw         add PR-001 'keywords' suggestions (proposed_add_keywords) to the target cards
  +alias      add alias/condition/domain-tag overlay (aliases.jsonl) to every card
  card_first  cards are ranked before non-card notes (type filter / source-note down-weighting)

Metrics follow the Phase-2 evaluation (docs/jib/phase2/JIB_Phase2_Retrieval_Evaluation.md):
top1/top5/top10 on the expected card, 'invalid' = no expected or related card in top 10,
card_top1 = rank among cards only, MRR; split by language and by card phase (early = SK-001..174).

python3 -m tools.jib.phase4.retrieval_offline --backup normalized.jsonl --index skill_index.json \
    --topic <topic_id> --questions q.jsonl [--pr pending_changes.json] [--alias aliases.jsonl] \
    --variants base,kw,kw+alias,kw+alias+cf --out result.json
"""
import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import json
import math
import re
from collections import Counter, defaultdict

from tools.jib.bench002.local_search import tokens

ALIAS_WEIGHT = 2  # overlay text counts twice (a simple BM25F-style field boost)


def load_corpus(backup, index_json, topic):
    idx = json.load(open(index_json, encoding="utf-8"))["cards"]
    note2card = {str(c["note_id"]): c["skill_id"] for c in idx}
    docs = []
    for line in open(backup, encoding="utf-8"):
        r = json.loads(line)
        if str(r.get("topic_id")) != str(topic):
            continue
        nid = str(r["note_id"])
        docs.append({"note_id": nid, "title": r.get("title") or "", "content": r.get("content") or "",
                     "card": note2card.get(nid), "extra": ""})
    return docs


def pr_overlay(pending):
    """PR-001: only 'keywords' items carry text to add; engine/adjacent items are strategy, not card edits."""
    out = defaultdict(list)
    for it in json.load(open(pending, encoding="utf-8"))["items"]:
        if it.get("action") == "keywords":
            out[it["card_id"]] += it.get("proposed_add_keywords") or []
            if it.get("proposed_title"):
                out[it["card_id"]].append(it["proposed_title"])
    return {k: " ".join(v) for k, v in out.items()}


def alias_overlay(path):
    out = {}
    for line in open(path, encoding="utf-8"):
        a = json.loads(line)
        parts = (a.get("aliases_zh") or []) + (a.get("aliases_en") or []) + [a.get("conditions") or ""] + (a.get("domain_tags") or [])
        out[a["skill_id"]] = " ".join(p for p in parts if p)
    return out


class Engine:
    def __init__(self, docs, overlays=(), k1=1.4, b=0.75):
        self.docs = docs
        self.tf = []
        for d in docs:
            extra = " ".join(ov.get(d["card"], "") for ov in overlays) if d["card"] else ""
            c = Counter(tokens(d["title"] + "\n" + d["content"]))
            for _ in range(ALIAS_WEIGHT):
                c.update(tokens(extra))
            self.tf.append(c)
        self.len = [sum(c.values()) for c in self.tf]
        self.avg = sum(self.len) / max(1, len(self.len))
        df = Counter()
        for c in self.tf:
            df.update(c.keys())
        n = len(docs)
        self.idf = {w: math.log(1 + (n - x + 0.5) / (x + 0.5)) for w, x in df.items()}
        self.k1, self.b = k1, b

    def rank(self, query, top_k=10, card_first=False, min_score=0.0, with_scores=False):
        """min_score: per-query-token BM25 score below which a hit is dropped (negative-question rejection)."""
        q = set(tokens(query))
        scored = []
        for i, c in enumerate(self.tf):
            s = 0.0
            for w in q:
                f = c.get(w)
                if f:
                    s += self.idf[w] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.len[i] / self.avg))
            if s > 0 and s / max(1, len(q)) >= min_score:
                scored.append((s, i))
        scored.sort(key=lambda x: -x[0])
        if card_first:
            scored = [x for x in scored if self.docs[x[1]]["card"]] + [x for x in scored if not self.docs[x[1]]["card"]]
        if with_scores:
            return [(self.docs[i]["card"], s / max(1, len(q))) for s, i in scored[:top_k]]
        return [self.docs[i]["card"] for _, i in scored[:top_k]]


def phase(card):
    if not card:
        return "neg"
    if card.startswith("SK-JHS"):
        return "jhs"
    return "early" if int(card.split("-")[1]) <= 174 else "new"


def evaluate(questions, ranked):
    """ranked: qid -> list of card ids (None for non-card notes), best first."""
    rows = []
    for q in questions:
        exp = set(q.get("expected") or [])
        ok = exp | set(q.get("also_ok") or [])
        rel = set(q.get("related") or [])
        L = ranked[q["qid"]]
        if not exp:
            rows.append({"qid": q["qid"], "neg": True, "lang": q.get("lang"), "phase": "neg", "n_cards": sum(1 for c in L if c)})
            continue
        rank = next((i + 1 for i, c in enumerate(L) if c in ok), None)
        cards = [c for c in L if c]
        crank = next((i + 1 for i, c in enumerate(cards) if c in ok), None)
        rows.append({"qid": q["qid"], "neg": False, "lang": q.get("lang"), "phase": phase(sorted(exp)[0]), "rank": rank,
                     "crank": crank, "invalid": not any(c in ok or c in rel for c in L)})
    return rows


def agg(rows):
    p = [r for r in rows if not r["neg"]]
    n = [r for r in rows if r["neg"]]
    out = {"N": len(rows), "pos": len(p), "neg_with_cards": sum(1 for r in n if r["n_cards"] > 0)}
    if p:
        f = lambda c: round(100 * sum(1 for r in p if c(r)) / len(p), 1)
        out.update(top1=f(lambda r: r["rank"] == 1), top5=f(lambda r: r["rank"] is not None and r["rank"] <= 5),
                   top10=f(lambda r: r["rank"] is not None), invalid=f(lambda r: r["invalid"]),
                   card_top1=f(lambda r: r["crank"] == 1),
                   mrr=round(sum(1 / r["rank"] for r in p if r["rank"]) / len(p), 3))
    return out


def summarize(rows):
    res = {"overall": agg(rows), "by_lang": {}, "by_phase": {}}
    for key, name in (("lang", "by_lang"), ("phase", "by_phase")):
        g = defaultdict(list)
        for r in rows:
            if not r["neg"]:
                g[r[key]].append(r)
        res[name] = {k: agg(v) for k, v in sorted(g.items())}
    res["per_q"] = {r["qid"]: r.get("rank") for r in rows if not r["neg"]}
    return res


def run(docs, questions, variant, overlays_by_name, min_score=0.0):
    parts = variant.split("+")
    ovs = [overlays_by_name[p] for p in parts if p in overlays_by_name]
    eng = Engine(docs, ovs)
    cf = "cf" in parts
    ranked = {q["qid"]: eng.rank(q["query"], 10, card_first=cf, min_score=min_score) for q in questions}
    return summarize(evaluate(questions, ranked))


def calibrate_threshold(eng, questions, card_first=True, grid=None):
    """Pick the per-token score threshold on a TRAINING question set: maximise
    (negatives rejected) + (positives whose expected card still ranks top-5), ties -> lower threshold."""
    grid = grid or [x / 20 for x in range(0, 41)]
    best = None
    tops = {q["qid"]: eng.rank(q["query"], 10, card_first=card_first, with_scores=True) for q in questions}
    for th in grid:
        neg_ok = pos_ok = 0
        for q in questions:
            hits = [c for c, sc in tops[q["qid"]] if sc >= th]
            ok = set(q.get("expected") or []) | set(q.get("also_ok") or [])
            if not q.get("expected"):
                neg_ok += not any(hits)
            else:
                pos_ok += any(c in ok for c in hits[:5])
        val = neg_ok + pos_ok
        if best is None or val > best[0]:
            best = (val, th, neg_ok, pos_ok)
    return {"threshold": best[1], "train_neg_rejected": best[2], "train_pos_top5": best[3]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backup", required=True, help="知识备份文件")
    ap.add_argument("--index", required=True, help="技能索引文件")
    ap.add_argument("--topic", required=True, help="知识库 ID")
    ap.add_argument("--questions", required=True, help="题目文件")
    ap.add_argument("--pr", help="检索参数文件")
    ap.add_argument("--alias", help="别名表文件")
    ap.add_argument("--variants", default="base", help="检索变体（逗号分隔）")
    ap.add_argument("--out", required=True, help="输出路径")
    ap.add_argument("--min-score", type=float, default=0.0, help="最低得分阈值")
    ns = ap.parse_args()
    docs = load_corpus(ns.backup, ns.index, ns.topic)
    qs = [json.loads(l) for l in open(ns.questions, encoding="utf-8") if l.strip()]
    ovs = {}
    if ns.pr:
        ovs["kw"] = pr_overlay(ns.pr)
    if ns.alias:
        ovs["alias"] = alias_overlay(ns.alias)
    out = {"docs": len(docs), "cards": sum(1 for d in docs if d["card"]), "questions": len(qs), "variants": {}}
    for v in ns.variants.split(","):
        out["variants"][v] = run(docs, qs, v, ovs, ns.min_score)
        o = out["variants"][v]["overall"]
        print(v.ljust(16), json.dumps(o, ensure_ascii=False))
    json.dump(out, open(ns.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
