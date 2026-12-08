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
   "future_decisions": [str]}         # later decisions this one may lead to (kept separate)

Rules (principle: the method serves the decision, never the reverse):
  1. Red flags (payment to a person/third party, identity mismatch, safety/legal ban on sale, fraud signs)
     force at least "专业", however small the stake: guards against over-simplifying.
  2. Low risk (stake <= LOW, or reversible / loss capped with stake < HIGH) -> "轻量".
     Sufficient evidence and risk not high -> "轻量".
  3. High risk (stake >= HIGH, irreversible, loss not capped) with evidence "不足" -> "深度".
  4. Otherwise "专业".
  5. If the next check costs more than the money it protects (stake), do not go deeper than "专业".
Checks needed only for a FUTURE decision never become conditions of the current one (see judgment J09);
they are listed under "后续决策" with the decision they belong to.
"""
from __future__ import annotations

import copy
import json
import re
import sys
from typing import List, Optional

from tools.jib.recon import ach

LOW, HIGH = 2000, 20000
RED = re.compile(r"私人账户|个人账户|第三方账户|第三国账户|改账户|户名不符|名称不一致|查无此|冒用|伪造|禁止销售|不得销售|召回|安全事故|诈骗|骗局|"
                 r"personal account|third.party account|name mismatch|forged|fake|recall|banned", re.I)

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
    return "部分"


def decide(case: dict) -> dict:
    t = case.get("triage") or {}
    stake: Optional[float] = t.get("stake")
    reversible, capped = bool(t.get("reversible")), bool(t.get("loss_capped"))
    ev = _evidence(case, t)
    text = " ".join(map(str, t.get("red_flags") or []))
    flags: List[str] = [f for f in (t.get("red_flags") or []) if f]
    why: List[str] = []
    high = stake is not None and stake >= HIGH and not reversible and not capped
    low = stake is not None and (stake <= LOW or ((reversible or capped) and stake < HIGH))
    if stake is None:
        why.append("没有给出本次决策的金额，按中等风险处理")
    if high and ev == "不足":
        level = "深度"
        why.append(f"高风险（金额 {stake}，不可逆、损失无上限）且证据不足")
    elif low or (ev == "充分" and not high):
        level = "轻量"
        why.append("低风险：" + "、".join(x for x, ok in ((f"金额 {stake}", stake is not None and stake <= LOW), ("可逆", reversible), ("损失有上限", capped)) if ok)
                   if low else f"证据{ev}，风险不高")
    else:
        level = "专业"
        why.append(f"风险中等或证据{ev}")
    cost = t.get("investigation_cost")
    if level == "深度" and cost is not None and stake is not None and cost >= stake:
        level = "专业"
        why.append(f"下一步核查费用（{cost}）不低于本次金额（{stake}），不再加深")
    if (flags or RED.search(text)) and level == "轻量":
        level = "专业"
        why.append("出现否决类信号：" + "、".join(flags)[:60] + "，不得简化")
    return {"level": level, "evidence": ev, "why": why, **PLAN[level],
            "goal": t.get("goal", ""), "future_decisions": t.get("future_decisions") or []}


def render(case: dict) -> str:
    d = decide(case)
    L = [f"# 分析深度：{d['level']}", "", f"- 服务的决策：{d['goal'] or '（未写）'}", f"- 证据充分程度：{d['evidence']}",
         "- 理由：" + "；".join(d["why"]), "- 调用工具：" + "、".join(f"`cli {x}`" for x in d["tools"]),
         f"- 输出要求：{d['output']}", ""]
    if d["future_decisions"]:
        L += ["## 后续决策（单独处理，不作为本次决策的前提）", ""] + [f"- {x}" for x in d["future_decisions"]] + [""]
    return "\n".join(L)


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    sys.stdout.write(render(json.load(open(argv[0], encoding="utf-8"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
