"""Generic information-verification checks (JIB-RECON-APPLICATION-001).

Domain-neutral: they apply to any statistics, projects, policies or forecasts. No sector knowledge lives here;
a project (property, supply chain, competition ...) only fills the generic fields below in its case file.

Case fields used (all optional; a check only runs where its fields are present):
  evidence[].subject, value, unit           - what is measured (same as contradictions.py)
  evidence[].metric = {"definition", "unit", "period", "geography", "basis", ...}
                                             - how it is measured (statistical basis / 口径)
  evidence[].stage                           - stage of a plan / project / policy the evidence shows
  evidence[].forward = true                  - forward-looking evidence (driver, pipeline, approved change)
  conclusions[].assumes_stage                - stage the conclusion relies on
  conclusions[].kind = "forecast"            - the conclusion is about the future
  conclusions[].drivers = [{"text", "evidence": [...]}]
  sources[].origin = "subject" | "interested" | ...   (see model.source_origin)

Issues:
  V01 same subject measured on different bases (definition / unit / period / geography / basis differ):
      the numbers are not comparable; do not average, rank or treat the gap as a contradiction yet
  V02 basis missing: several numbers on one subject, at least one without any metric description
  V03 stage overstated: the conclusion relies on a later stage (e.g. approved / funded / under construction)
      than any cited evidence shows, or no cited evidence states a stage at all
  V04 extrapolation: a forecast conclusion cites only backward-looking evidence and names no driver
  V05 interested party vs independent record: a value conflict (or a basis difference, e.g. guide price vs
      sale records) where one side comes from a party with a stake (subject / interested origin) and the other
      from an independent source
"""
from __future__ import annotations

from collections import defaultdict
from typing import Dict, List

from tools.jib.core.dedup import normalize_text
from tools.jib.recon.model import source_origin

# generic stage ladder for plans / projects / policies (lowest first)
STAGES = ["rumour", "proposed", "announced", "approved", "funded", "under_construction", "completed"]
STAGE_ALIASES = {
    "传闻": "rumour", "提议": "proposed", "规划": "proposed", "征求意见": "proposed", "宣布": "announced",
    "公布": "announced", "批准": "approved", "已批准": "approved", "立法通过": "approved", "拨款": "funded",
    "已拨款": "funded", "预算到位": "funded", "开工": "under_construction", "在建": "under_construction",
    "完工": "completed", "建成": "completed", "已实施": "completed",
}
STAGE_ZH = {"rumour": "传闻", "proposed": "提议/规划", "announced": "宣布", "approved": "批准",
            "funded": "拨款", "under_construction": "开工", "completed": "完工"}
METRIC_KEYS = ("definition", "unit", "period", "geography", "basis")
INTERESTED = ("subject", "subject_relay", "interested")


def stage_rank(s) -> int:
    if not s:
        return -1
    s = str(s).strip()
    s = STAGE_ALIASES.get(s, s).lower()
    return STAGES.index(s) if s in STAGES else -1


def _subject_key(e: dict):
    return normalize_text(str(e.get("subject", "")))


def _metric_conflicts(a: dict, b: dict) -> List[str]:
    out = []
    for k in set(a) & set(b):
        if normalize_text(str(a[k])) != normalize_text(str(b[k])):
            out.append(k)
    return sorted(out)


def check(case: dict) -> List[dict]:
    issues: List[dict] = []
    ev = {e.get("id"): e for e in case.get("evidence", [])}
    srcs = {s.get("id"): s for s in case.get("sources", [])}

    def add(code, target, detail, fix):
        issues.append({"code": code, "target": target, "detail": detail, "fix": fix})

    # V01 / V02: statistical basis
    by_subj: Dict[str, List[dict]] = defaultdict(list)
    for e in case.get("evidence", []):
        if e.get("subject") and e.get("value") not in (None, ""):
            by_subj[_subject_key(e)].append(e)
    for items in by_subj.values():
        if len(items) < 2:
            continue
        with_m = [e for e in items if isinstance(e.get("metric"), dict) and e["metric"]]
        if len(with_m) < len(items):
            add("V02", "、".join(str(e.get("id")) for e in items if e not in with_m),
                f"“{items[0]['subject']}”有 {len(items)} 个数值，其中 {len(items) - len(with_m)} 个没写统计口径",
                "补上口径（定义、单位、时段、地域、统计方法）后再比较；补不上就不要把它们放在一起比")
        for i, a in enumerate(with_m):
            for b in with_m[i + 1:]:
                diff = _metric_conflicts(a["metric"], b["metric"])
                if diff:
                    add("V01", f"{a.get('id')}、{b.get('id')}",
                        f"“{a['subject']}”的口径不同（{'、'.join(diff)}），数值不能直接比较",
                        "换算到同一口径，或分别陈述；在口径统一之前不要当成矛盾，也不要取平均")

    for c in case.get("conclusions", []):
        cid = c.get("id", "?")
        cited = [ev[x] for x in c.get("evidence", []) if x in ev]
        # V03: stage
        need = stage_rank(c.get("assumes_stage"))
        if need >= 0:
            shown = [(stage_rank(e.get("stage")), e) for e in cited if stage_rank(e.get("stage")) >= 0]
            best = max((r for r, _ in shown), default=-1)
            if best < need:
                have = STAGE_ZH[STAGES[best]] if best >= 0 else "无"
                add("V03", cid, f"结论依赖“{STAGE_ZH[STAGES[need]]}”阶段，所引证据最多只到“{have}”",
                    "查官方记录（审批文件、预算拨款、开工记录）确认阶段，或把结论降为“若……则……”的条件判断")
            elif best >= need:
                top = [e for r, e in shown if r >= need]
                if top and all(source_origin(srcs.get(e.get("source"), {}), case) in INTERESTED for e in top):
                    add("V03", cid, "所需阶段只有利益相关方自己的说法支持",
                        "找独立的官方记录核实阶段（审批机关、预算文件、施工许可）")
        # V04: extrapolation
        if str(c.get("kind", "")).lower() in ("forecast", "预测"):
            forward = [e for e in cited if e.get("forward")]
            drivers = [d for d in (c.get("drivers") or []) if isinstance(d, dict) and d.get("evidence")]
            if not forward and not drivers:
                add("V04", cid, "预测结论只引用了历史数据，没有写明推动未来变化的因素及其证据",
                    "列出驱动因素（供需、政策、利率、项目进度等）并各自给出证据；没有就把结论改为“历史上……”的描述")

    # V05: interested party vs independent record (reuses the contradiction ledger fields). Also on 口径差异
    # (JIB-RECON-BUGFIX-001): an agent's guide / asking price against independent sale records differs in basis,
    # yet that gap is exactly the promotional-vs-actual signal; the basis difference must not hide it.
    for cx in case.get("contradictions", []):
        if cx.get("kind") not in ("数值冲突", "口径差异") or cx.get("status") == "resolved":
            continue
        sides = [ev.get(x) for x in cx.get("evidence", []) if x in ev]
        origins = [source_origin(srcs.get(e.get("source"), {}), case) in INTERESTED for e in sides]
        if any(origins) and not all(origins):
            if cx["kind"] == "口径差异":
                add("V05", cx.get("id", "?"),
                    f"“{cx.get('subject', '')}”：利益相关方的数字与独立记录口径不同（如指导价与实际成交），且数值不一致",
                    "不要用利益相关方口径的数字代替独立记录；决策以独立记录为准，并写明两者差距")
            else:
                add("V05", cx.get("id", "?"),
                    f"“{cx.get('subject', '')}”：利益相关方给出的数值与独立记录不符",
                    "以独立记录为准（如官方成交登记、审计报表），利益相关方的数字只作为其主张引用")
    return issues
