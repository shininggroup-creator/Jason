"""Task budget and stop control.

Stop when any of: step budget used; source budget used; saturation (the last N steps added
no new independent source group and changed no conclusion); all conclusions at target level
with no open contradictions. Steps logged after the stop point are counted as over-analysis."""
from __future__ import annotations

from typing import Dict, List

from tools.jib.recon import contradictions
from tools.jib.recon.consistency import level
from tools.jib.recon.model import independence_groups

DEFAULT = {"max_steps": 30, "max_sources": 25, "saturation_steps": 3, "target_level": 2}


class StopController:
    def __init__(self, budget: Dict = None):
        self.b = {**DEFAULT, **(budget or {})}
        self.steps: List[dict] = []
        self.groups_seen: set = set()
        self.stale_run = 0

    def record(self, new_groups: set, conclusion_changed: bool) -> dict:
        fresh = set(new_groups) - self.groups_seen
        self.groups_seen |= set(new_groups)
        self.stale_run = 0 if (fresh or conclusion_changed) else self.stale_run + 1
        self.steps.append({"new_groups": sorted(fresh), "conclusion_changed": conclusion_changed})
        return self.decision()

    def decision(self, n_sources: int = None, conclusions_ready: bool = False, open_cx: int = 0) -> dict:
        n = len(self.steps)
        if n >= self.b["max_steps"]:
            return {"stop": True, "reason": f"步数预算用完（{n}/{self.b['max_steps']}）"}
        if n_sources is not None and n_sources >= self.b["max_sources"]:
            return {"stop": True, "reason": f"来源预算用完（{n_sources}/{self.b['max_sources']}）"}
        if self.stale_run >= self.b["saturation_steps"]:
            return {"stop": True, "reason": f"信息饱和：连续 {self.stale_run} 步没有新的独立来源，结论也没变"}
        if conclusions_ready and open_cx == 0:
            return {"stop": True, "reason": "结论都达到目标置信度，且没有未解决的矛盾"}
        return {"stop": False, "reason": "继续", "remaining_steps": self.b["max_steps"] - n}


def replay(case: dict) -> dict:
    """Replay case['log'] and report where the controller would have stopped."""
    ctl = StopController(case.get("budget"))
    groups = independence_groups(case)
    ev_src = {e["id"]: e.get("source") for e in case.get("evidence", [])}
    stop_at, reason = None, "未触发停止条件"
    for i, st in enumerate(case.get("log", []), 1):
        g = {groups.get(ev_src.get(x), ev_src.get(x)) for x in st.get("new_evidence", []) if x in ev_src}
        d = ctl.record(g, bool(st.get("conclusion_changed")))
        if d["stop"] and stop_at is None:
            stop_at, reason = i, d["reason"]
    tgt = ctl.b["target_level"]
    concl = case.get("conclusions", [])
    ready = bool(concl) and all(level(c.get("confidence")) >= tgt for c in concl)
    # only genuine factual contradictions block stopping; for/against evidence on one hypothesis is normal in
    # ACH and never "resolves" (JIB-RECON-BUGFIX-001)
    open_cx = len(contradictions.open_facts(case))
    final = ctl.decision(len(case.get("sources", [])), ready, open_cx)
    if stop_at is None and final["stop"]:
        stop_at, reason = len(case.get("log", [])), final["reason"]
    total = len(case.get("log", []))
    return {"steps": total, "stop_at": stop_at, "reason": reason,
            "over_analysis_steps": max(0, total - stop_at) if stop_at else 0,
            "independent_groups": len(ctl.groups_seen), "budget": ctl.b}
