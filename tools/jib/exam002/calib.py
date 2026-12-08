"""Calibration: score original-Claude answers on the C variants (objective part only, program scoring),
two independent runs, then pick formal families. Selection never uses a single run.

EXAM2_DIR=<dir> python3 -m tools.jib.exam002.calib score
EXAM2_DIR=<dir> python3 -m tools.jib.exam002.calib select --n 5
"""
import argparse
import json
from collections import defaultdict
from statistics import mean

from .common import D, jl, objective, verify_seal


def score():
    verify_seal("keys_C.jsonl", D("sealed", "keys_C.jsonl"))
    keys = {k["qid"]: k for k in jl(D("sealed", "keys_C.jsonl"))}
    jobs = json.load(open(D("calib", "jobs.json")))
    rows = []
    for j in jobs:
        try:
            ans = {a["qid"]: a for a in jl(j["afile"])}
        except (OSError, ValueError):
            ans = {}
        batch = jl(D("calib", "batch_r%d_%d.jsonl" % (j["run"], j["batch"])))
        for q in batch:
            k = keys[q["qid"]]
            a = ans.get(q["qid"], {})
            items = objective(k, a)
            rows.append({"qid": q["qid"], "family": k["family"], "category": k["category"],
                         "level": k["difficulty_level"], "est": k.get("difficulty_est"), "run": j["run"],
                         "obj": sum(i["earned"] for i in items), "max": sum(i["points"] for i in items),
                         "missing_answer": not a, "items": items})
    with open(D("calib", "scores.json"), "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False)
    fam = defaultdict(list)
    for r in rows:
        fam[r["family"]].append(r["obj"] / r["max"])
    print(json.dumps({"answers": len(rows), "missing": sum(r["missing_answer"] for r in rows),
                      "mean": round(mean(v for vs in fam.values() for v in vs), 3)}, ensure_ascii=False))


def select(n):
    rows = json.load(open(D("calib", "scores.json")))
    fam = defaultdict(lambda: {"runs": [], "level": None, "category": None, "est": None})
    for r in rows:
        f = fam[r["family"]]
        f["runs"].append(round(r["obj"] / r["max"], 3))
        f["level"], f["category"], f["est"] = r["level"], r["category"], r["est"]
    table = []
    for k, f in sorted(fam.items()):
        m = mean(f["runs"])
        spread = max(f["runs"]) - min(f["runs"])
        # discriminating = baseline clearly below ceiling in BOTH runs, but not hopeless
        disc = 0.2 <= m <= 0.8 and max(f["runs"]) < 0.95
        table.append({"family": k, "category": f["category"], "level": f["level"], "est": f["est"],
                      "runs": f["runs"], "mean": round(m, 3), "spread": round(spread, 3), "discriminating": disc})
    hard = sorted([t for t in table if t["discriminating"] and t["level"] == "hard"],
                  key=lambda t: (abs(t["mean"] - 0.5), t["spread"]))
    easy = [t for t in table if t["level"] == "easy" and t["mean"] >= 0.9]
    picked, cats = [], set()
    for t in hard:  # spread across categories first
        if t["category"] not in cats and len(picked) < n:
            picked.append(t)
            cats.add(t["category"])
    for t in hard:
        if t not in picked and len(picked) < n:
            picked.append(t)
    out = {"table": table, "picked_pilot": [t["family"] for t in picked],
           "degradation_controls": [t["family"] for t in easy][:2],
           "n_discriminating": sum(t["discriminating"] for t in table)}
    with open(D("calib", "selection.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in out.items() if k != "table"}, ensure_ascii=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["score", "select"])
    ap.add_argument("--n", type=int, default=5)
    ns = ap.parse_args()
    score() if ns.cmd == "score" else select(ns.n)
