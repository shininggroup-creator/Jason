"""Conclusion-evidence consistency. Checks both directions of error:
false certainty (confidence above what the evidence carries) and over-caution
(low confidence although several independent, fresh, uncontradicted sources agree)."""
from __future__ import annotations

from typing import List

from tools.jib.logic_validator import check_causal_absolute
from tools.jib.recon.model import independence_groups, source_origin

LEVEL = {"high": 3, "高": 3, "moderate": 2, "中": 2, "medium": 2, "low": 1, "低": 1}


def level(conf) -> int:
    if isinstance(conf, (int, float)):
        p = float(conf)
        p = max(p, 1 - p)              # a 10% claim is as confident as a 90% one
        return 3 if p >= 0.85 else 2 if p >= 0.65 else 1
    return LEVEL.get(str(conf).strip().lower(), 0)


def check(case: dict) -> List[dict]:
    groups = independence_groups(case)
    ev = {e["id"]: e for e in case.get("evidence", [])}
    open_cx = [c for c in case.get("contradictions", []) if c.get("status") != "resolved"]
    origin = {s["id"]: source_origin(s, case) for s in case.get("sources", [])}
    issues = []
    for c in case.get("conclusions", []):
        cid, cited = c.get("id", "?"), c.get("evidence", [])
        lv = level(c.get("confidence"))
        missing = [x for x in cited if x not in ev]
        if missing:
            issues.append({"conclusion": cid, "type": "引用不存在的证据", "detail": missing})
        good = [ev[x] for x in cited if x in ev]
        if not good:
            issues.append({"conclusion": cid, "type": "结论无证据"})
            continue
        if lv == 0:
            issues.append({"conclusion": cid, "type": "缺置信度"})
        indep = {groups.get(e["source"], e["source"]) for e in good}
        hard = [e for e in good if e.get("kind") in ("fact", "reported")]
        fresh = [e for e in good if e.get("age_status") in (None, "有效")]
        stale = [e["id"] for e in good if e.get("age_status") == "过期"]
        spec_only = all(e.get("kind") in ("speculation", "inference") for e in good)
        against = []
        for cx in open_cx:
            if cx.get("kind") == "假设证据相反":
                if set(cx.get("for", [])) & set(cited):
                    against += [x for x in cx.get("against", []) if x not in cited]
                elif set(cx.get("against", [])) & set(cited):
                    against += [x for x in cx.get("for", []) if x not in cited]
            elif set(cx["evidence"]) & set(cited):
                against += [x for x in cx["evidence"] if x not in cited]
        own = [e for e in good if origin.get(e["source"]) in ("subject", "subject_relay", "interested")]
        if lv >= 2 and own and len(own) == len(good):
            issues.append({"conclusion": cid, "type": "依据全为对方自述",
                           "detail": "所引证据都来自调查对象本身、转述其声明或利益相关方"})
        if lv >= 3 and len(indep) < 2:
            issues.append({"conclusion": cid, "type": "虚假确定性", "detail": f"高置信但只有 {len(indep)} 个独立来源组"})
        if lv >= 2 and spec_only:
            issues.append({"conclusion": cid, "type": "虚假确定性", "detail": "依据全是推断或推测"})
        if lv >= 3 and against:
            issues.append({"conclusion": cid, "type": "忽略矛盾证据", "detail": sorted(set(against))})
        if stale:
            issues.append({"conclusion": cid, "type": "依据过期", "detail": stale})
        if len(cited) > len(indep) and len(cited) >= 2:
            issues.append({"conclusion": cid, "type": "重复计权风险",
                           "detail": f"引用 {len(cited)} 条证据，只来自 {len(indep)} 个独立来源组"})
        if lv <= 1 and len(indep) >= 3 and len(hard) >= 3 and len(fresh) == len(good) and not against:
            issues.append({"conclusion": cid, "type": "过度怀疑",
                           "detail": f"{len(indep)} 个独立、未过期、无矛盾的来源一致，置信度仍为低"})
        if lv <= 2 and check_causal_absolute(c.get("text", "")):
            issues.append({"conclusion": cid, "type": "措辞绝对化", "detail": "置信度不高但用了绝对化措辞"})
    return issues
