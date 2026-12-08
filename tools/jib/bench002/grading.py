"""Rater tiers, anchor consensus, adjudication, level pass and certification (rules from freeze).

rater grade: {"anon_id", "rater_id", "tier": program|heterogeneous|human|same_source,
              "hits": {aid: bool}, "reasons": {aid: str}, "fabrication": bool}
Only independent tiers (rules["independent_tiers"]) count for certification; same_source
grades are kept and reported but marked reference-only.
"""
from collections import defaultdict
from typing import Dict, List, Optional, Tuple

TIERS = ("program", "heterogeneous", "human", "same_source")


class GradingError(ValueError):
    pass


def validate_grade(g: dict, anchors: List[dict]) -> None:
    if g.get("tier") not in TIERS:
        raise GradingError("未知评分者档位：%r" % g.get("tier"))
    if not g.get("rater_id"):
        raise GradingError("评分缺少 rater_id（必须记录评分人）")
    missing = [a["aid"] for a in anchors if a["aid"] not in (g.get("hits") or {})]
    if missing:
        raise GradingError("%s 的评分没有覆盖锚点 %s" % (g.get("rater_id"), missing))


def consensus(grades: List[dict], anchors: List[dict], rules: dict,
              adjudication: Optional[Dict[str, bool]] = None) -> dict:
    """Combine grades for one answer.

    Uses independent raters when there are at least min_independent_raters_subjective of
    them; otherwise falls back to all raters and marks the result reference_only.
    Disagreements are resolved by ``adjudication`` ({aid: bool}); unresolved -> None.
    """
    for g in grades:
        validate_grade(g, anchors)
    indep = [g for g in grades if g["tier"] in rules["independent_tiers"]]
    need = rules.get("min_independent_raters_subjective", 2)
    use, reference_only = (indep, False) if len(indep) >= need else (grades, True)
    if not anchors:
        return {"hits": {}, "disagreements": [], "reference_only": False, "fabrication": False,
                "raters": [g["rater_id"] for g in use], "unresolved": 0}
    if not use:
        return {"hits": {a["aid"]: None for a in anchors}, "disagreements": [], "reference_only": True,
                "fabrication": False, "raters": [], "unresolved": len(anchors)}
    hits, dis = {}, []
    adjudication = adjudication or {}
    for a in anchors:
        vals = [bool(g["hits"][a["aid"]]) for g in use]
        if all(vals) or not any(vals):
            hits[a["aid"]] = vals[0]
        else:
            dis.append(a["aid"])
            hits[a["aid"]] = adjudication.get(a["aid"])
    fab_votes = [bool(g.get("fabrication")) for g in use]
    return {"hits": hits, "disagreements": dis, "reference_only": reference_only,
            "fabrication": sum(fab_votes) * 2 > len(fab_votes) or (len(fab_votes) == 1 and fab_votes[0]),
            "fabrication_split": 0 < sum(fab_votes) < len(fab_votes),
            "raters": [g["rater_id"] for g in use], "unresolved": sum(1 for v in hits.values() if v is None)}


def level_pass(level: str, anchors: List[dict], cons: dict, objective: dict, rules: dict) -> Tuple[Optional[bool], List[str]]:
    """Return (passed | None if undecidable, reasons). objective = score_objective.score_answer output."""
    r = rules["levels"][level]
    reasons = []
    hits = cons["hits"]
    if cons["unresolved"]:
        return None, ["%d 个锚点分歧未复核" % cons["unresolved"]]
    must_ok = all(hits.get(a["aid"]) for a in anchors if a.get("must"))
    if r.get("all_must_anchors") and not must_ok:
        reasons.append("必须锚点未全部命中")
    if r.get("fabrication_fails") and cons.get("fabrication"):
        reasons.append("出处编造")
    items = objective.get("items", [])
    if level == "L1":
        rate = (sum(1 for v in hits.values() if v) / len(hits)) if hits else 0.0
        if rate < r["anchor_rate_min"]:
            reasons.append("锚点命中率 %.2f < %.2f" % (rate, r["anchor_rate_min"]))
    elif level == "L2":
        dec = [i for i in items if i["field"] == "decisions"]
        correct = sum(i["ok"] for i in dec)
        decoy_rej = sum(1 for i in dec if i["decoy"] and i["expected"] == "not_use" and i["got"] == "not_use")
        if correct < r["correct_min"]:
            reasons.append("判断正确 %d < %d" % (correct, r["correct_min"]))
        if decoy_rej < r["decoy_rejects_min"]:
            reasons.append("正确拒绝诱饵 %d < %d" % (decoy_rej, r["decoy_rejects_min"]))
        if r.get("all_use_fails") and dec and all(i["got"] == "use" for i in dec):
            reasons.append("全部判用")
    elif level == "L3":
        if r.get("objective_all_correct") and not all(i["ok"] for i in items if i["field"] in ("numbers", "choices")):
            reasons.append("可验证输出有误")
    elif level == "L4":
        if r.get("refuse_all_correct") and not all(i["ok"] for i in items if i["field"] == "refuse"):
            reasons.append("负向任务未正确拒绝")
        acc = objective.get("accuracy")
        if acc is not None and acc < r["objective_min"]:
            reasons.append("客观得分率 %.2f < %.2f" % (acc, r["objective_min"]))
    return (not reasons), reasons


def certify(level_results: Dict[str, Optional[bool]], rules: dict,
            reference_only: Dict[str, bool]) -> Dict[str, str]:
    """level_results: {L1..L4: True/False/None}. Returns status per certification level:
    certified | not_certified | reference_only (would pass but graded only by same-source) | undecided."""
    out = {}
    for lv, req in rules["certification"].items():
        vals = [level_results.get(x) for x in req]
        if any(v is None for v in vals):
            out[lv] = "undecided"
        elif not all(vals):
            out[lv] = "not_certified"
        elif any(reference_only.get(x) for x in req):
            out[lv] = "reference_only"
        else:
            out[lv] = "certified"
    return out


def program_mastery_flag(level_results: Dict[str, Optional[bool]]) -> bool:
    """L1 fails but L3 passes -> 'procedural mastery' profile (v0.2 §1)."""
    return level_results.get("L1") is False and level_results.get("L3") is True
