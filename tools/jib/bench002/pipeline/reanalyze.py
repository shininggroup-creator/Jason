"""Re-analyse a graded BENCH-002 run with the implementation metrics.

Usage: BENCH002_DIR=<private dir> python3 -m tools.jib.bench002.pipeline.reanalyze > summary.json
Reads grading/r1/joined.jsonl, grading/r1/objective_scores.jsonl, tools/tokens_r1.json.
Outputs aggregates only (qid ids + numbers, no question/answer text) so the summary may be published.
"""
import json
import os
import random
import statistics
from collections import defaultdict

from tools.jib.bench002 import metrics
from tools.jib.zh_cli import zh_json


def load(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def boot_ci(diffs, n=4000, seed=1):
    rng = random.Random(seed)
    ms = sorted(statistics.mean(rng.choice(diffs) for _ in diffs) for _ in range(n))
    return round(ms[int(0.025 * n)], 4), round(ms[int(0.975 * n)], 4)


def main(d):
    rows = load(os.path.join(d, "grading/r1/joined.jsonl"))
    obj = {r["anon_id"]: r for r in load(os.path.join(d, "grading/r1/objective_scores.jsonl"))}
    for r in rows:
        r["items"] = [dict(i, iid=i.get("ref")) for i in obj.get(r["anon_id"], {}).get("items", [])]
    groups = sorted({r["group"] for r in rows})
    out = {"n_rows": len(rows), "groups": groups}

    # pass rate + Wilson CI per group and per group x level
    pr = {}
    for g in groups:
        rs = [r for r in rows if r["group"] == g]
        k = sum(r["passed"] is True for r in rs)
        pr[g] = {"pass": k, "n": len(rs), "rate": round(k / len(rs), 4),
                 "wilson95": [round(x, 4) for x in metrics.wilson_ci(k, len(rs))]}
        for lv in ("L1", "L2", "L3", "L4"):
            rl = [r for r in rs if r["level"] == lv]
            kl = sum(r["passed"] is True for r in rl)
            ci = metrics.wilson_ci(kl, len(rl))
            pr[g][lv] = {"pass": kl, "n": len(rl), "wilson95": [round(x, 3) for x in ci] if ci else None}
    out["pass_rates"] = pr

    out["misuse_false_refusal"] = metrics.misuse_and_false_refusal(rows)
    out["degradation_pass"] = metrics.degradation(rows, "A", "passed")
    out["degradation_score"] = metrics.degradation(rows, "A", "score")

    # paired score differences vs A, SD -> formal sample size
    by = defaultdict(dict)
    for r in rows:
        by[r["qid"]][r["group"]] = r["score"]
    paired = {}
    for g in groups:
        if g == "A":
            continue
        diffs = [v[g] - v["A"] for v in by.values() if "A" in v and g in v]
        sd = statistics.stdev(diffs)
        paired[g] = {"n": len(diffs), "mean_diff": round(statistics.mean(diffs), 4), "sd_diff": round(sd, 4),
                     "boot95": boot_ci(diffs),
                     "n_needed_delta_0.03": metrics.sample_size_paired(sd, 0.03),
                     "n_needed_delta_0.05": metrics.sample_size_paired(sd, 0.05)}
    out["paired_vs_A"] = paired

    # cost-effectiveness: tokens as cost unit (extra cost was 0 USD)
    tk = json.load(open(os.path.join(d, "tools/tokens_r1.json")))
    tok = defaultdict(int)
    for key, v in tk.items():
        tok[key.split("_")[0]] += v
    mean_score = {g: statistics.mean(r["score"] for r in rows if r["group"] == g) for g in groups}
    out["tokens_by_group"] = dict(tok)
    out["mean_score"] = {g: round(v, 4) for g, v in mean_score.items()}
    ce = metrics.cost_effectiveness(mean_score, {g: tok[g] / 1e6 for g in groups})
    out["cost_effectiveness_per_Mtoken"] = ce

    # pass-rate based sample size: detect A 0.85 -> C 0.95 style gap
    out["n_two_props"] = {"0.85_vs_0.95": metrics.sample_size_two_props(0.85, 0.95),
                          "0.90_vs_0.95": metrics.sample_size_two_props(0.90, 0.95)}
    return out


if __name__ == "__main__":
    print(zh_json(main(os.environ["BENCH002_DIR"]), ensure_ascii=False, indent=1))
