"""Self-correction and retrospective: run every check, produce a correction list, and score
resolved predictions (Brier). The correction list is what the analyst must fix or justify
before the report is released."""
from __future__ import annotations

from collections import Counter
from typing import List

from tools.jib.recon import budget, claims, consistency, contradictions, timeliness
from tools.jib.recon.model import duplicate_sources, register

FIX = {
    "虚假确定性": "降低置信度，或补充独立来源后再定",
    "忽略矛盾证据": "在结论中处理矛盾证据，或先解决矛盾",
    "依据过期": "核实最新情况，或注明信息时点",
    "重复计权风险": "按独立来源组重新计数，不要把转载当佐证",
    "过度怀疑": "多个独立来源一致时，可提高置信度并说明依据",
    "措辞绝对化": "改用与置信度相符的措辞",
    "引用不存在的证据": "补登记证据或删除引用",
    "结论无证据": "补充证据，或改写为待核实的假设",
    "缺置信度": "给出置信度（高/中/低或概率）",
    "事实标注存疑": "改为推断/推测，或补充原始依据",
    "低可靠来源的事实": "标为转述，寻找可靠来源佐证",
    "未解决矛盾": "写明解决依据，或在报告中列为未决",
    "依据全为对方自述": "找独立于对方的来源（官方登记、第三方记录）核实，否则降为低置信或列为待核实",
}


def run_all(case: dict) -> dict:
    register(case)
    kind_issues = claims.check_kinds(case)
    ages = timeliness.check(case)
    contradictions.update_ledger(case)
    cons = consistency.check(case)
    stop = budget.replay(case)
    dups = duplicate_sources(case)
    corrections: List[dict] = []
    for i in kind_issues:
        corrections.append({"target": i["evidence"], "type": i["type"], "fix": FIX[i["type"]], "detail": i["message"]})
    for i in cons:
        corrections.append({"target": i["conclusion"], "type": i["type"], "fix": FIX[i["type"]], "detail": i.get("detail", "")})
    for c in contradictions.open_items(case):
        corrections.append({"target": c["id"], "type": "未解决矛盾", "fix": FIX["未解决矛盾"],
                            "detail": f"{c['kind']}：{c.get('subject', '')}"})
    return {"kinds": kind_issues, "ages": ages, "contradictions": case.get("contradictions", []),
            "consistency": cons, "stop": stop, "duplicate_sources": dups, "corrections": corrections,
            "summary": dict(Counter(c["type"] for c in corrections))}


def brier(predictions: List[dict]) -> dict:
    done = [p for p in predictions if p.get("outcome") in (0, 1, True, False)]
    if not done:
        return {"n": 0, "brier": None}
    s = sum((float(p["p"]) - float(bool(p["outcome"]))) ** 2 for p in done) / len(done)
    return {"n": len(done), "brier": round(s, 4), "pending": len(predictions) - len(done)}
