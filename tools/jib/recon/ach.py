"""Competing hypotheses on contradictory intelligence (RECON-BRAIN-002 round 6; SK-001 ACH, SK-050, C02).

Heuer (Psychology of Intelligence Analysis, ch. 8, verified against the original text in the knowledge
base): the most likely hypothesis is usually the one with the LEAST evidence against it, not the most for it.

Uses the case file of model.py. Each evidence may carry
  "ach": {"H1": "C" | "I" | "II" | "N"}   consistent / inconsistent / strongly inconsistent / not applicable
otherwise it is derived from "supports" (C) and "contradicts" (I).
Hypotheses may carry "deception": true and "indicators": [...] (positive signs such as motive, capability,
history, a channel the other side controls, material that is too convenient).

Output (``analyse``):
  matrix, non-diagnostic evidence, per-hypothesis inconsistency score (one vote per independent source group,
  weighted by source reliability), ranking, linchpin evidence (removing it changes the leader), and flags:
  A01 deception hypothesis without >= 2 positive indicators (may stay as an alternative, may not overturn others)
  A02 linchpin evidence is single-group, low reliability, or in an unresolved contradiction -> verify first
  A03 absence of evidence used against a hypothesis without naming the channel's coverage
  A04 enough to judge: leader has no inconsistency and every rival has >= 2 independent inconsistencies -> stop collecting
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from typing import Dict, List

from tools.jib.recon import contradictions
from tools.jib.recon.gaps import absence_bounded
from tools.jib.recon.model import independence_groups, register

REL_W = {"A": 1.0, "B": 0.9, "C": 0.75, "D": 0.5, "E": 0.25, "F": 0.5}
MARK_W = {"I": 1.0, "II": 2.0}


def _marks(e: dict, hyps: List[str]) -> Dict[str, str]:
    if e.get("ach"):
        return {h: e["ach"].get(h, "N") for h in hyps}
    sup, con = set(e.get("supports", [])), set(e.get("contradicts", []))
    return {h: "C" if h in sup else "I" if h in con else "N" for h in hyps}


def _scores(case: dict, hyps: List[str], skip: str = None) -> Dict[str, float]:
    groups = independence_groups(case)
    src = {s["id"]: s for s in case.get("sources", [])}
    best: Dict[tuple, float] = {}
    for e in case.get("evidence", []):
        if e["id"] == skip or e.get("status") == "retracted":
            continue
        g = groups.get(e.get("source"), e.get("source"))
        w = REL_W.get(str(src.get(e.get("source"), {}).get("reliability", "F"))[:1], 0.5)
        for h, m in _marks(e, hyps).items():
            if m in MARK_W:                       # one vote per (hypothesis, source group): no double counting
                best[(h, g)] = max(best.get((h, g), 0.0), MARK_W[m] * w)
    out = {h: 0.0 for h in hyps}
    for (h, _), v in best.items():
        out[h] += v
    return {h: round(v, 3) for h, v in out.items()}


def _leader(scores: Dict[str, float]) -> str:
    return min(scores, key=lambda h: (scores[h], h)) if scores else ""


def analyse(case: dict) -> dict:
    register(case)
    contradictions.update_ledger(case)
    hyps = [h["id"] for h in case.get("hypotheses", [])]
    groups = independence_groups(case)
    src = {s["id"]: s for s in case.get("sources", [])}
    live = [e for e in case.get("evidence", []) if e.get("status") != "retracted"]
    matrix, nondiag = [], []
    for e in live:
        m = _marks(e, hyps)
        vals = {v for v in m.values() if v != "N"}
        diag = any(v in MARK_W for v in m.values()) and not all(m[h] in MARK_W for h in hyps)
        if not vals or (vals == {"C"} and all(m[h] == "C" for h in hyps)):
            diag = False
        if not diag:
            nondiag.append(e["id"])
        matrix.append({"evidence": e["id"], "group": groups.get(e.get("source")), "marks": m, "diagnostic": diag})
    scores = _scores(case, hyps)
    weak = {h["id"] for h in case.get("hypotheses", []) if h.get("deception") and len(h.get("indicators") or []) < 2}
    eligible = {h: v for h, v in scores.items() if h not in weak} or scores   # C02: unindicated deception cannot lead
    leader = _leader(eligible)
    ranking = sorted(hyps, key=lambda h: (scores[h], h))
    def _lead_without(eid):
        sc = _scores(case, hyps, skip=eid)
        return _leader({h: v for h, v in sc.items() if h in eligible})
    linchpins = [e["id"] for e in live if _lead_without(e["id"]) != leader]
    flags = []
    for h in case.get("hypotheses", []):
        if h.get("deception") and len(h.get("indicators") or []) < 2:
            flags.append({"code": "A01", "target": h["id"], "detail": "欺骗假设缺少正向指标（动机、能力、历史、对方可控渠道、过于凑巧的材料中至少两项）",
                          "fix": "只作备选假设，不得用来否定其他已有证据支持的结论"})
    open_ev = {x for c in contradictions.open_facts(case) for x in c.get("evidence", [])}   # BUGFIX-001
    by_id = {e["id"]: e for e in live}
    for x in linchpins:
        e = by_id[x]
        rel = str(src.get(e.get("source"), {}).get("reliability", "F"))[:1]
        same = [y for y in live if groups.get(y.get("source")) == groups.get(e.get("source"))]
        why = []
        if rel in "DEF":
            why.append(f"来源可靠性 {rel}")
        if len(same) == 1:
            why.append("只有一个来源组")
        if x in open_ev:
            why.append("处于未解决的矛盾中")
        if why:
            flags.append({"code": "A02", "target": x, "detail": "关键证据（去掉它领先假设就改变）：" + "、".join(why),
                          "fix": "先复核这条证据的来源和真伪，再下结论"})
    for e in live:
        if e.get("kind") == "absence" and any(v in MARK_W for v in _marks(e, hyps).values()) and not absence_bounded(e, strict=True):
            flags.append({"code": "A03", "target": e["id"], "detail": "用“查不到”反对假设，但没写渠道覆盖范围",
                          "fix": "写明查了什么渠道、覆盖到哪里；覆盖不到的不能当反证"})
    rivals = [h for h in eligible if h != leader]
    if leader and scores[leader] == 0 and rivals:
        inc_groups = defaultdict(set)
        for row in matrix:
            for h, m in row["marks"].items():
                if m in MARK_W:
                    inc_groups[h].add(row["group"])
        if all(len(inc_groups[h]) >= 2 for h in rivals):
            flags.append({"code": "A04", "target": leader, "detail": "领先假设没有反证，其他假设各有两个以上独立来源组的反证",
                          "fix": "证据已足以判断：停止收集，形成结论；保留观察指标"})
    return {"hypotheses": hyps, "matrix": matrix, "non_diagnostic": nondiag, "scores": scores, "ranking": ranking,
            "leader": leader, "linchpins": linchpins, "flags": flags}


def render(res: dict) -> str:
    hy = res["hypotheses"]
    L = ["# 竞争性假设矩阵（C 相符 / I 不符 / II 强烈不符 / N 无关）", "",
         "| 证据 | 来源组 | " + " | ".join(hy) + " | 诊断性 |", "|---|---|" + "---|" * len(hy) + "---|"]
    for r in res["matrix"]:
        L.append(f"| {r['evidence']} | {r['group']} | " + " | ".join(r["marks"][h] for h in hy) + f" | {'有' if r['diagnostic'] else '无'} |")
    L += ["", "## 不符得分（越低越可能；每个独立来源组只计一次，按来源可靠性加权）", ""]
    for h in res["ranking"]:
        L.append(f"- {h}：{res['scores'][h]}" + ("（领先）" if h == res["leader"] else ""))
    L += ["", f"关键证据：{('、'.join(res['linchpins'])) or '无（结论不依赖单条证据）'}",
          f"无诊断性证据：{('、'.join(res['non_diagnostic'])) or '无'}", "", f"## 提示（{len(res['flags'])}）", ""]
    L += [f"- [{f['code']}] {f['target']}：{f['detail']}。{f['fix']}" for f in res["flags"]]
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    case = json.load(open(argv[0], encoding="utf-8"))
    sys.stdout.write(render(analyse(case)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
