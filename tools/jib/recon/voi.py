"""Value of information and stopping (RECON-BRAIN-002 round 2; SK-005 diagnosticity, SK-141 satisficing).

A check is worth doing only if some possible result would change the best action, and the expected gain
is larger than its cost. Input (JSON, all numbers are the analyst's own estimates):
{
  "hypotheses": {"H1": prior, "H2": prior, ...},                 # priors, normalised automatically
  "actions": {"sign": {"H1": payoff, "H2": payoff}, "pass": {...}}, # payoff of each action under each hypothesis
  "checks": [{"id": "C1", "text": str, "cost": number,
              "results": {"pass": {"H1": P(result|H1), "H2": ...}, "fail": {...}}}]
}
Payoffs and cost use the same unit (e.g. AUD). Output per check: diagnosticity (max likelihood ratio over
results), whether any result changes the decision, EVSI (expected value of sample information), net value.
"""
from __future__ import annotations

import json
import sys
from typing import Dict, List


def _norm(p: Dict[str, float]) -> Dict[str, float]:
    s = sum(p.values())
    return {k: v / s for k, v in p.items()} if s else p


def best_action(prior: Dict[str, float], actions: Dict[str, Dict[str, float]]):
    ev = {a: sum(prior[h] * pay.get(h, 0.0) for h in prior) for a, pay in actions.items()}
    a = max(ev, key=ev.get)
    return a, ev[a], ev


def diagnosticity(results: Dict[str, Dict[str, float]], hyps) -> float:
    """Largest likelihood ratio between two hypotheses for any result; 1.0 = no diagnostic value."""
    best = 1.0
    for lik in results.values():
        vals = [lik.get(h, 0.0) for h in hyps]
        lo, hi = min(vals), max(vals)
        best = max(best, float("inf") if lo == 0 and hi > 0 else (hi / lo if lo else 1.0))
    return best


def evaluate_check(case: dict, check: dict) -> dict:
    prior = _norm(dict(case["hypotheses"]))
    acts = case["actions"]
    a0, ev0, _ = best_action(prior, acts)
    exp, changes, branches = 0.0, False, {}
    for r, lik in check["results"].items():
        pr = sum(prior[h] * lik.get(h, 0.0) for h in prior)
        if pr <= 0:
            continue
        post = {h: prior[h] * lik.get(h, 0.0) / pr for h in prior}
        a, ev, _ = best_action(post, acts)
        exp += pr * ev
        changes |= a != a0
        branches[r] = {"p": round(pr, 4), "action": a, "posterior": {h: round(v, 3) for h, v in post.items()}}
    evsi = max(0.0, exp - ev0)
    cost = float(check.get("cost", 0))
    return {"id": check["id"], "text": check.get("text", ""), "diagnosticity": round(diagnosticity(check["results"], prior), 2),
            "changes_decision": changes, "evsi": round(evsi, 2), "cost": cost, "net": round(evsi - cost, 2),
            "worth_doing": changes and evsi > cost, "branches": branches}


def plan(case: dict) -> dict:
    prior = _norm(dict(case["hypotheses"]))
    a0, ev0, evs = best_action(prior, case["actions"])
    rows = sorted((evaluate_check(case, c) for c in case.get("checks", [])), key=lambda r: -r["net"])
    do = [r["id"] for r in rows if r["worth_doing"]]
    return {"current_action": a0, "current_ev": round(ev0, 2), "action_ev": {k: round(v, 2) for k, v in evs.items()},
            "checks": rows, "do_next": do[:1], "worth_doing": do,
            "stop": not do, "stop_reason": "没有任何待查项能改变决策或收益不抵成本：停止收集，按当前最优行动决策" if not do else ""}


def render(res: dict) -> str:
    L = [f"当前最优行动：{res['current_action']}（期望值 {res['current_ev']}）", "",
         "| 待查项 | 诊断性 | 能否改变决策 | EVSI | 成本 | 净值 | 值得查 |", "|---|---|---|---|---|---|---|"]
    for r in res["checks"]:
        L.append(f"| {r['id']} {r['text'][:30]} | {r['diagnosticity']} | {'能' if r['changes_decision'] else '不能'} | "
                 f"{r['evsi']} | {r['cost']} | {r['net']} | {'是' if r['worth_doing'] else '否'} |")
    L += ["", f"结论：{res['stop_reason'] or '先查 ' + ', '.join(res['do_next']) + '，拿到结果后用后验概率重算一次'}"]
    return "\n".join(L) + "\n"


def main(argv: List[str] = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    case = json.load(open(argv[0], encoding="utf-8"))
    sys.stdout.write(render(plan(case.get("voi", case))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
