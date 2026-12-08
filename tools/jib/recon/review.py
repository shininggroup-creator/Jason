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
    "未查到不等于不存在": "写明查了哪个渠道及其覆盖范围；覆盖不到的“未查到”只是信息缺口，不能当反证",
    "结论假设范围不明": "在 conclusions[].hypothesis 写明结论针对哪个假设，再判断哪些证据与它矛盾",
    "证据自相矛盾": "同一条证据对同一假设既标支持又标反对：改正标注",
    "口径差异": "数值口径不同（定义、单位、地域、方法），不能直接比较：换算到同一口径或分别陈述",
    "时点差异": "数值统计时段不同，属于时间变化：按时间顺序陈述，不当成矛盾",
    "依据全为对方自述": "找独立于对方的来源（官方登记、第三方记录）核实，否则降为低置信或列为待核实",
}


# ledger kind -> correction type (JIB-RECON-BUGFIX-001): only genuine factual conflicts are "未解决矛盾".
# 假设证据相反 (one hypothesis has evidence for and against) is normal in ACH: it is shown as a per-hypothesis
# balance, not a correction (JPIS feedback: `check` reported normal multi-hypothesis evidence as contradictions).
CX_TYPE = {"数值冲突": "未解决矛盾", "口径差异": "口径差异", "时点差异": "时点差异"}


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
        t = CX_TYPE.get(c.get("kind"))
        if t:
            corrections.append({"target": c["id"], "type": t, "fix": FIX[t], "detail": f"{c['kind']}：{c.get('subject', '')}"})
    for x in contradictions.self_contradicting(case):
        corrections.append({"target": x["evidence"], "type": "证据自相矛盾", "fix": FIX["证据自相矛盾"],
                            "detail": "、".join(x["hypotheses"])})
    return {"kinds": kind_issues, "ages": ages, "contradictions": case.get("contradictions", []),
            "hypothesis_balance": contradictions.hypothesis_balance(case),
            "consistency": cons, "stop": stop, "duplicate_sources": dups, "corrections": corrections,
            "summary": dict(Counter(c["type"] for c in corrections))}


def brier(predictions: List[dict]) -> dict:
    done = [p for p in predictions if p.get("outcome") in (0, 1, True, False)]
    if not done:
        return {"n": 0, "brier": None}
    s = sum((float(p["p"]) - float(bool(p["outcome"]))) ** 2 for p in done) / len(done)
    return {"n": len(done), "brier": round(s, 4), "pending": len(predictions) - len(done)}
