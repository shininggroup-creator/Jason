"""Depth dispatch: light / professional / deep (RECON-BRAIN-002 round 9, streamlining).

Chooses how much analysis a task gets from the decision itself, not from how much method is available.
No new analysis: it only decides which EXISTING tools run and how long the answer may be.

Input: case["triage"] (any field may be missing):
  {"goal": str,                       # what decision this serves now
   "stake": number,                   # money at risk in THIS decision
   "reversible": bool,                # can it be undone cheaply
   "loss_capped": bool,               # e.g. buyer protection, escrow, inspection-before-payment
   "evidence": "充分"|"部分"|"不足",    # if missing, inferred from ACH (A04 -> 充分)
   "investigation_cost": number,      # cost of the next check (money; time converted by the user)
   "red_flags": [str],                # veto signals seen in the material
   "critical_unknowns": [str],        # unknowns that could flip THIS decision (who is paid, is the product legal...)
   "compliance_gaps": [str | {"text", "resolvable_before_commit": bool}],  # legal/safety requirements not yet met
   "future_decisions": [str]}         # later decisions this one may lead to (kept separate)

Rules (principle: the method serves the decision, never the reverse):
  0. Safe default (second review of PR #4): "轻量" requires red_flags, critical_unknowns and compliance_gaps
     to be filled in explicitly ([] = checked, nothing found) and the evidence level to be stated or derivable.
     A missing field means "not checked", never "no risk".
  1. "轻量" needs ALL of: no red flag, no critical unknown, no blocking compliance gap, evidence not "不足"
     (code review JIB-RECON-CODE-REVIEW-001 P0-1: the amount alone never decides). A compliance gap does not
     block when it can be closed before money is committed and the decision is reversible or loss-capped.
     Any of these present -> at least "专业"; with a stake >= HIGH that is irreversible and uncapped -> "深度".
  2. Low risk (stake <= LOW, or reversible / loss capped with stake < HIGH) -> "轻量".
     Sufficient evidence and risk not high -> "轻量".
  3. High risk (stake >= HIGH, irreversible, loss not capped) with evidence "不足" -> "深度".
  4. Otherwise "专业".
  5. If the next check costs more than the money it protects (stake): when nothing serious is involved
     (no red flag / unknown / blocking gap, and the loss is reversible or capped) go no deeper than "专业".
     When safety, law, fraud or an irreversible loss is involved, do NOT drop the checks: keep the depth and set
     hold_or_decline = True, i.e. postpone or refuse the deal if the checks are not worth paying for (P0-2).
Checks needed only for a FUTURE decision never become conditions of the current one (see judgment J09);
they are listed under "后续决策" with the decision they belong to.
"""
from __future__ import annotations

import copy
import json
import sys
from typing import List, Optional

from tools.jib.recon import ach

LOW, HIGH = 2000, 20000
PLAN = {
    "轻量": {"tools": ["judge --depth 轻量"],
            "output": "开头一句话给出决定；理由不超过 3 条；本次决策的停止信号最多 2 条；后续决策的检查单独列出",
            "max_stop_signals": 2},
    "专业": {"tools": ["check", "judge", "gaps"],
            "output": "结论先行；关键证据和来源独立性；主要风险与机会；本次决策的停止信号；后续决策的检查单独列出",
            "max_stop_signals": 4},
    "深度": {"tools": ["req", "sources", "check", "ach", "gaps", "voi", "judge", "update"],
            "output": "完整调查计划与研判报告；按信息价值排序的收集顺序；停止条件；观察指标；复盘安排",
            "max_stop_signals": 6},
}


def _evidence(case: dict, t: dict) -> str:
    if t.get("evidence") in ("充分", "部分", "不足"):
        return t["evidence"]
    if case.get("hypotheses") and case.get("evidence"):
        res = ach.analyse(copy.deepcopy(case))
        if any(f["code"] == "A04" for f in res["flags"]):
            return "充分"
        return "部分" if res["scores"] and min(res["scores"].values()) < max(res["scores"].values()) else "不足"
    return "未说明"


RISK_FIELDS = ("red_flags", "critical_unknowns", "compliance_gaps")


def _blocking_gaps(t: dict, reversible: bool, capped: bool) -> List[str]:
    out = []
    for g in t.get("compliance_gaps") or []:
        if isinstance(g, dict):
            if g.get("resolvable_before_commit") and (reversible or capped):
                continue
            out.append(str(g.get("text", "")))
        elif g:
            out.append(str(g))
    return out


def decide(case: dict) -> dict:
    t = case.get("triage") or {}
    stake: Optional[float] = t.get("stake")
    reversible, capped = bool(t.get("reversible")), bool(t.get("loss_capped"))
    ev = _evidence(case, t)
    flags: List[str] = [f for f in (t.get("red_flags") or []) if f]
    unknowns: List[str] = [u for u in (t.get("critical_unknowns") or []) if u]
    gaps = _blocking_gaps(t, reversible, capped)
    missing = [k for k in RISK_FIELDS if k not in t]
    blockers = ([f"风险字段未填写：{'、'.join(missing)}（无法区分“已查无风险”和“没有查”）"] if missing else []) \
        + (["证据充分程度未说明"] if ev == "未说明" else []) + ([f"否决类信号：{'、'.join(flags)}"] if flags else []) + ([f"重大未知：{'、'.join(unknowns)}"] if unknowns else []) \
        + ([f"合规缺口：{'、'.join(gaps)}"] if gaps else []) + (["证据不足"] if ev == "不足" else [])
    why: List[str] = []
    uncapped = not reversible and not capped
    high = stake is not None and stake >= HIGH and uncapped
    low = stake is not None and (stake <= LOW or ((reversible or capped) and stake < HIGH))
    if stake is None:
        why.append("没有给出本次决策的金额，按中等风险处理")
    if high and (ev == "不足" or flags or unknowns or gaps):
        level = "深度"
        why.append(f"高风险（金额 {stake}，不可逆、损失无上限），并且" + "；".join(blockers))
    elif (low or (ev == "充分" and not high)) and not blockers:
        level = "轻量"
        why.append("低风险：" + "、".join(x for x, ok in ((f"金额 {stake}", stake is not None and stake <= LOW), ("可逆", reversible), ("损失有上限", capped)) if ok)
                   if low else f"证据{ev}，风险不高")
    else:
        level = "专业"
        why.append(("不得简化：" + "；".join(blockers)) if blockers else f"风险中等或证据{ev}")
    hold = False
    cost = t.get("investigation_cost")
    if cost is not None and stake is not None and cost >= stake and level != "轻量":
        serious = bool(flags or unknowns or gaps) or uncapped
        if serious:
            hold = True
            why.append(f"下一步核查费用（{cost}）不低于本次金额（{stake}），但涉及安全、法律、欺诈或不可逆损失：不省略核查；"
                       "不值得花这笔核查费，就暂缓或放弃这笔交易")
        elif level == "深度":
            level = "专业"
            why.append(f"下一步核查费用（{cost}）不低于本次金额（{stake}），损失可逆或有上限，不再加深")
    return {"level": level, "evidence": ev, "why": why, **PLAN[level], "hold_or_decline": hold,
            "goal": t.get("goal", ""), "future_decisions": t.get("future_decisions") or []}


def render(case: dict) -> str:
    d = decide(case)
    L = [f"# 分析深度：{d['level']}", "", f"- 服务的决策：{d['goal'] or '（未写）'}", f"- 证据充分程度：{d['evidence']}",
         "- 理由：" + "；".join(d["why"]), "- 调用工具：" + "、".join(f"`cli {x}`" for x in d["tools"]),
         f"- 输出要求：{d['output']}", ""]
    if d["hold_or_decline"]:
        L[-1:-1] = ["- **建议：在必要核查完成前暂缓交易；核查不值得做，就放弃交易，不要跳过核查直接成交**"]
    if d["future_decisions"]:
        L += ["## 后续决策（单独处理，不作为本次决策的前提）", ""] + [f"- {x}" for x in d["future_decisions"]] + [""]
    return "\n".join(L)


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    sys.stdout.write(render(json.load(open(argv[0], encoding="utf-8"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
