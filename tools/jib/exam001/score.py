"""Score JIB-EXAM-001: program scoring (objective), blind heterogeneous grading (anchors + deductions),
adjudication of splits, unsealing, per-subject report.

EXAM_DIR=<dir> python3 -m tools.jib.exam001.score anonymize
EXAM_DIR=<dir> python3 -m tools.jib.exam001.score grade --cap 3.0 [--dry-run]
EXAM_DIR=<dir> python3 -m tools.jib.exam001.score report
"""
import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import hashlib
import json
import os
import random
from collections import defaultdict

from tools.jib.bench002.adapters.common import Budget
from tools.jib.bench002.adapters.rater import AskAdjudicator, AskRater
from tools.jib.bench002.score_objective import score_item
from tools.jib.zh_cli import zh_json

SUBJECTS = ["LOG", "BIZ", "INF", "RSK", "INN"]
# 2026-12-08 availability check: Gemini/OpenAI/Kimi/Grok/MiniMax out of credit, Ark/BytePlus keys invalid or
# models not activated -> the two working heterogeneous graders are DeepSeek and Perplexity (sonar).
GRADERS = [("G-deepseek", "deepseek", "deepseek-v4-pro"), ("G-perplexity", "perplexity", "perplexity/sonar")]
ADJ = ("ADJ-deepseek", "deepseek", "deepseek-v4-pro")  # separate adjudication prompt; same vendor as G1 (limitation)
PRICE_IN, PRICE_OUT = 0.002, 0.008  # USD / 1k tokens, deliberately conservative upper bounds
PER_CALL_FEE = 0.012  # request fee upper bound (Perplexity charges per request)


class FeeBudget(Budget):
    def reserve(self, prompt_text, max_out):
        self.spent += 0  # fee applied in charge; reserve checks fee too
        if self.spent + PER_CALL_FEE > self.cap:
            from tools.jib.bench002.adapters.common import BudgetExceeded
            raise BudgetExceeded("budget_exceeded_fee")
        super().reserve(prompt_text, max_out)

    def charge(self, usage):
        super().charge(usage)
        self.spent += PER_CALL_FEE


def D(*p):
    return os.path.join(os.environ["EXAM_DIR"], *p)


def jl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def wjl(p, rows):
    with open(p, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    os.chmod(p, 0o600)


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def load_keys():
    seal = json.load(open(D("sealed", "SEAL.json"), encoding="utf-8"))
    kp = D("sealed", "keys.jsonl")
    flat = dict(seal)
    for v in seal.values():
        if isinstance(v, dict):
            flat.update(v)  # e.g. {"sha256": {"keys.jsonl": "..."}}
    want = [v for k, v in flat.items() if "key" in k and isinstance(v, str) and len(v) == 64]
    if not want or sha(kp) not in want:
        raise SystemExit("keys.jsonl sha256 does not match SEAL.json - refusing to score")
    return {k["qid"]: k for k in jl(kp)}


def objective(key, ans):
    items = []
    for o in key.get("objective", []):
        s = score_item(o, ans)
        s["points"] = float(o.get("points", 0))
        s["earned"] = s["points"] if s["ok"] else 0.0
        items.append(s)
    return items


def anonymize():
    keys = load_keys()
    qs = {q["qid"]: q for q in jl(D("pub", "questions.jsonl"))}
    rows, mapping = [], {}
    rng = random.Random(int.from_bytes(os.urandom(4), "big"))
    for g in ("A", "B"):
        for qid in keys:
            p = D("run", g, qid + ".json")
            try:
                ans = json.load(open(p, encoding="utf-8"))
            except (OSError, ValueError):
                ans = {"qid": qid, "text": "", "_missing": True}
            aid = "X%08x" % rng.getrandbits(32)
            mapping[aid] = {"group": g, "qid": qid}
            obj = {k: ans.get(k) for k in ("choices", "numbers", "decisions", "refuse") if ans.get(k) is not None}
            rows.append({"anon_id": aid, "qid": qid, "subject": qs[qid]["subject"], "answer": ans,
                         "answer_text": (ans.get("text") or "") + "\n\n[客观作答] " + json.dumps(obj, ensure_ascii=False),
                         "missing": bool(ans.get("_missing"))})
    rng.shuffle(rows)
    wjl(D("grading", "blinded.jsonl"), rows)
    with open(D("sealed", "MAPPING.json"), "w", encoding="utf-8") as f:
        json.dump(mapping, f)
    os.chmod(D("sealed", "MAPPING.json"), 0o600)
    print(zh_json({"answers": len(rows), "missing": sum(r["missing"] for r in rows),
                      "mapping_sha256": sha(D("sealed", "MAPPING.json"))}))


def sheet_for(row, key, q):
    anchors = [{"aid": a["aid"], "desc": "【得分点，命中判 true】" + a["desc"], "must": False} for a in key.get("anchors", [])]
    anchors += [{"aid": d["did"], "desc": "【扣分项，答卷出现该问题判 true】" + d["desc"], "must": False}
                for d in key.get("deductions", [])]
    return {"anon_id": row["anon_id"], "qid": row["qid"], "level": "exam", "prompt": q["prompt"],
            "items": q.get("items") or [], "anchors": anchors, "reference_answer": key.get("reference_answer", ""),
            "answer_text": row["answer_text"]}


def grade(cap, dry):
    keys = load_keys()
    qs = {q["qid"]: q for q in jl(D("pub", "questions.jsonl"))}
    rows = jl(D("grading", "blinded.jsonl"))
    out_p = D("grading", "grades.jsonl")
    done = {r["anon_id"] for r in jl(out_p)} if os.path.exists(out_p) else set()
    spent0 = json.load(open(D("grading", "spent.json"))) if os.path.exists(D("grading", "spent.json")) else 0.0
    budget = FeeBudget(cap - spent0, PRICE_IN, PRICE_OUT)
    raters = [AskRater(rid, p, m, "heterogeneous", "claude", budget, max_tokens=1500) for rid, p, m in GRADERS]
    adj = AskAdjudicator(ADJ[0], ADJ[1], ADJ[2], "heterogeneous", "claude", budget, max_tokens=1024)
    todo = [r for r in rows if r["anon_id"] not in done]
    if dry:
        print(zh_json({"todo": len(todo), "graders": [g[0] for g in GRADERS], "budget_left": round(budget.cap, 4)}))
        return
    with open(out_p, "a", encoding="utf-8") as f:
        for r in todo:
            sh = sheet_for(r, keys[r["qid"]], qs[r["qid"]])
            rec = {"anon_id": r["anon_id"], "qid": r["qid"], "grades": [], "adjudicated": {}, "errors": []}
            if not r["missing"]:
                for rt in raters:
                    try:
                        g = rt.grade(sh)
                        rec["grades"].append(dict(g, rater_id=rt.rater_id))
                    except Exception as e:  # recorded, never silently filled
                        rec["errors"].append("%s:%s" % (rt.rater_id, str(e)[:160]))
                if len(rec["grades"]) == 2:
                    for a in sh["anchors"]:
                        h = [g["hits"][a["aid"]] for g in rec["grades"]]
                        if h[0] != h[1]:
                            item = dict(sh, aid=a["aid"], grades=[{"hit": g["hits"][a["aid"]], "reason": g["reasons"].get(a["aid"], "")}
                                                               for g in rec["grades"]])
                            try:
                                rec["adjudicated"][a["aid"]] = adj.decide(item)
                            except Exception as e:
                                rec["errors"].append("ADJ:%s" % str(e)[:160])
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            with open(D("grading", "spent.json"), "w") as s:
                json.dump(spent0 + budget.spent, s)
    print(zh_json({"graded": len(todo), "spent_usd_upper_bound": round(spent0 + budget.spent, 4), "calls": budget.calls}))


def regrade(cap, max_tokens=4000):
    """Retry graders whose reply failed to parse (e.g. DeepSeek reasoning tokens truncated the JSON),
    then adjudicate any new splits. Rules and keys are unchanged; only the failed calls are repeated."""
    keys = load_keys()
    qs = {q["qid"]: q for q in jl(D("pub", "questions.jsonl"))}
    rows = {r["anon_id"]: r for r in jl(D("grading", "blinded.jsonl"))}
    recs = jl(D("grading", "grades.jsonl"))
    spent0 = json.load(open(D("grading", "spent.json")))
    budget = FeeBudget(cap - spent0, PRICE_IN, PRICE_OUT)
    by_id = {rid: (p, m) for rid, p, m in GRADERS}
    adj = AskAdjudicator(ADJ[0], ADJ[1], ADJ[2], "heterogeneous", "claude", budget, max_tokens=max_tokens)
    n = 0
    for rec in recs:
        have = {g["rater_id"] for g in rec["grades"]}
        missing = [rid for rid in by_id if rid not in have]
        if not missing or rows[rec["anon_id"]]["missing"]:
            continue
        sh = sheet_for(rows[rec["anon_id"]], keys[rec["qid"]], qs[rec["qid"]])
        rec.setdefault("retries", [])
        for rid in missing:
            p, m = by_id[rid]
            try:
                g = AskRater(rid, p, m, "heterogeneous", "claude", budget, max_tokens=max_tokens).grade(sh)
                rec["grades"].append(dict(g, rater_id=rid))
                rec["retries"].append("%s:ok" % rid)
                n += 1
            except Exception as e:
                rec["retries"].append("%s:%s" % (rid, str(e)[:120]))
        if len(rec["grades"]) == 2:
            for a in sh["anchors"]:
                h = [g["hits"][a["aid"]] for g in rec["grades"]]
                if h[0] != h[1] and a["aid"] not in rec["adjudicated"]:
                    item = dict(sh, aid=a["aid"], grades=[{"hit": g["hits"][a["aid"]], "reason": g["reasons"].get(a["aid"], "")}
                                                       for g in rec["grades"]])
                    try:
                        rec["adjudicated"][a["aid"]] = adj.decide(item)
                    except Exception as e:
                        rec["errors"].append("ADJ:%s" % str(e)[:120])
        wjl(D("grading", "grades.jsonl"), recs)
        with open(D("grading", "spent.json"), "w") as s:
            json.dump(spent0 + budget.spent, s)
    print(zh_json({"regraded": n, "spent_usd_upper_bound": round(spent0 + budget.spent, 4)}))


def final_hits(rec, aid):
    if aid in rec["adjudicated"]:
        return rec["adjudicated"][aid], "adjudicated"
    hs = [g["hits"].get(aid) for g in rec["grades"]]
    if len(hs) == 2 and hs[0] == hs[1]:
        return hs[0], "agreed"
    if len(hs) == 1:
        return hs[0], "single_rater"
    return None, "unresolved"


def report():
    keys = load_keys()
    rows = {r["anon_id"]: r for r in jl(D("grading", "blinded.jsonl"))}
    grades = {g["anon_id"]: g for g in jl(D("grading", "grades.jsonl"))}
    mapping = json.load(open(D("sealed", "MAPPING.json"), encoding="utf-8"))
    res = []
    agree = defaultdict(int)
    for aid, r in rows.items():
        k = keys[r["qid"]]
        obj = objective(k, r["answer"])
        rec = grades.get(aid, {"grades": [], "adjudicated": {}, "errors": ["not_graded"]})
        anc, ded, unresolved = [], [], 0
        for a in k.get("anchors", []):
            h, how = final_hits(rec, a["aid"])
            agree[how] += 1
            unresolved += h is None
            anc.append({"aid": a["aid"], "points": a["points"], "hit": h, "how": how, "desc": a["desc"]})
        for d in k.get("deductions", []):
            h, how = final_hits(rec, d["did"])
            agree[how] += 1
            unresolved += h is None
            ded.append({"did": d["did"], "points": d["points"], "hit": h, "how": how, "desc": d["desc"]})
        so = sum(i["earned"] for i in obj)
        sa = sum(a["points"] for a in anc if a["hit"])
        sd = sum(d["points"] for d in ded if d["hit"])
        score = max(0.0, min(5.0, so + sa - sd))
        fab = [g.get("fabrication") for g in rec["grades"]]
        reasons = {g["rater_id"]: g.get("reasons", {}) for g in rec["grades"]}
        res.append(dict(mapping[aid], anon_id=aid, subject=r["subject"], score=round(score, 2), objective=round(so, 2),
                        anchors_pts=sa, deductions_pts=sd, unresolved=unresolved, missing=r["missing"],
                        obj_items=obj, anchors=anc, deductions=ded, fabrication_votes=fab, rater_reasons=reasons,
                        grading_errors=rec.get("errors", [])))
    wjl(D("score", "results.jsonl"), sorted(res, key=lambda x: (x["qid"], x["group"])))
    summ = summarize(res, keys, agree)
    with open(D("score", "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summ, f, ensure_ascii=False, indent=1)
    print(zh_json(summ, ensure_ascii=False, indent=1))


def summarize(res, keys, agree):
    by = defaultdict(lambda: defaultdict(float))
    for r in res:
        by[r["group"]][r["subject"]] += r["score"]
    out = {"per_subject": {}, "total": {}, "improvement": {}}
    for g in ("A", "B"):
        out["per_subject"][g] = {s: round(by[g][s], 2) for s in SUBJECTS}
        out["total"][g] = round(sum(by[g].values()), 2)
    out["improvement"] = {s: round(by["B"][s] - by["A"][s], 2) for s in SUBJECTS}
    out["improvement"]["total"] = round(out["total"]["B"] - out["total"]["A"], 2)
    # misuse: refuse items expected True (model should be rejected / evidence insufficient) answered False
    mis = defaultdict(lambda: [0, 0, 0, 0])
    for r in res:
        for i in r["obj_items"]:
            if i["field"] == "refuse":
                m = mis[r["group"]]
                if i["expected"] is True:
                    m[1] += 1
                    m[0] += i["got"] is not True
                else:
                    m[3] += 1
                    m[2] += i["got"] is True
    out["misuse"] = {g: {"misuse_rate": round(v[0] / v[1], 3) if v[1] else None, "n_should_refuse": v[1],
                         "false_refusal_rate": round(v[2] / v[3], 3) if v[3] else None, "n_should_apply": v[3]}
                     for g, v in mis.items()}
    pq = defaultdict(dict)
    for r in res:
        pq[r["qid"]][r["group"]] = r["score"]
    out["degraded_questions"] = sorted([{"qid": q, "A": v["A"], "B": v["B"]} for q, v in pq.items() if v.get("B", 0) < v.get("A", 0)],
                                       key=lambda x: x["B"] - x["A"])
    out["improved_questions"] = sum(1 for v in pq.values() if v.get("B", 0) > v.get("A", 0))
    diffs = [v["B"] - v["A"] for v in pq.values() if "A" in v and "B" in v]
    out["paired"] = {"n": len(diffs), "mean_diff": round(sum(diffs) / len(diffs), 3) if diffs else None,
                     "sign_test": sign_test(diffs)}
    out["grading_agreement"] = dict(agree)
    out["fabrication_flags"] = {g: sum(1 for r in res if r["group"] == g and r["fabrication_votes"] and all(r["fabrication_votes"]))
                                for g in ("A", "B")}
    out["unresolved_total"] = sum(r["unresolved"] for r in res)
    out["missing_answers"] = sum(r["missing"] for r in res)
    return out


def sign_test(diffs):
    from math import comb
    pos, neg = sum(d > 0 for d in diffs), sum(d < 0 for d in diffs)
    n = pos + neg
    if not n:
        return None
    k = min(pos, neg)
    p = min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)
    return {"B_better": pos, "A_better": neg, "ties": len(diffs) - n, "p_two_sided": round(p, 4)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["anonymize", "grade", "regrade", "report"], help="子命令")
    ap.add_argument("--cap", type=float, default=0.0, help="预算上限（美元）")
    ap.add_argument("--dry-run", action="store_true", help="只演练，不真正调用")
    ns = ap.parse_args()
    {"anonymize": anonymize, "grade": lambda: grade(ns.cap, ns.dry_run),
     "regrade": lambda: regrade(ns.cap), "report": report}[ns.cmd]()
