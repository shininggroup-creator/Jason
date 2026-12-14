"""Conclusion-evidence consistency. Checks both directions of error:
false certainty (confidence above what the evidence carries) and over-caution
(low confidence although several independent, fresh, uncontradicted sources agree)."""
from __future__ import annotations

from typing import List

from tools.jib.logic_validator import check_causal_absolute
from tools.jib.recon.contradictions import FACT_KINDS, HYP_KIND, _hyp_marks
from tools.jib.recon.gaps import LIMIT, absence_bounded
from tools.jib.recon.model import independence_groups, source_origin

LEVEL = {"high": 3, "高": 3, "moderate": 2, "中": 2, "medium": 2, "low": 1, "低": 1}


def level(conf) -> int:
    if isinstance(conf, (int, float)):
        p = float(conf)
        p = max(p, 1 - p)              # a 10% claim is as confident as a 90% one
        return 3 if p >= 0.85 else 2 if p >= 0.65 else 1
    return LEVEL.get(str(conf).strip().lower(), 0)


def _absence_unbounded(e: dict) -> bool:
    """A "not found" item (kind == "absence", as in ACH A03) that names no channel coverage: a gap, not proof
    of absence (SK-081). Wording alone does not decide it: "转账来自此前未发现的账户" is a positive finding."""
    # R11: same rule as gaps G5 and ACH A03 (placeholder or failed coverage does not count)
    return e.get("kind") == "absence" and not absence_bounded(e)


def scope(c: dict, ev: dict, hyps: List[str]):
    """Hypotheses a conclusion is about (JIB-RECON-BUGFIX-001).
    Explicit conclusions[].hypothesis (str or list) wins; otherwise the hypotheses every cited item supports;
    None when it cannot be told (then every hypothesis is in scope: the conservative old behaviour)."""
    h = c.get("hypothesis")
    if h not in (None, "", [], {}):
        items = h if isinstance(h, list) else [h]
        ids = set()
        for x in items:
            x = x.get("id") if isinstance(x, dict) else x
            if isinstance(x, (str, int)) and str(x):
                ids.add(str(x))
        known = set(map(str, hyps)) if hyps else ids
        if ids and ids <= known:
            return ids, True
        return None, False      # unreadable or unknown hypothesis: conservative old rule, nothing silently dropped
    sets = [_hyp_marks(ev[x])[0] for x in c.get("evidence", []) if x in ev and _hyp_marks(ev[x])[0]]
    inferred = set.intersection(*sets) if sets else set()
    return (inferred or None), False


def check(case: dict) -> List[dict]:
    groups = independence_groups(case)
    ev = {e["id"]: e for e in case.get("evidence", [])}
    open_cx = [c for c in case.get("contradictions", []) if c.get("status") != "resolved"]
    origin = {s["id"]: source_origin(s, case) for s in case.get("sources", [])}
    hyps = [h.get("id") for h in case.get("hypotheses", [])]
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
        # Contradicting evidence, scoped (JIB-RECON-BUGFIX-001):
        #  - 假设证据相反 on H counts only when the conclusion is about H, and only H's AGAINST items count.
        #    Evidence for a rival hypothesis is competition (ACH), not a contradiction of this conclusion;
        #    evidence supporting several hypotheses is not against any of them.
        #  - factual conflicts (数值冲突) count when the conclusion cites one side.
        #  - 口径差异 / 时点差异 are not contradictions (verification V01 / timeliness handle them).
        #  - "not found" without channel coverage is a gap, not a contradiction (reported separately).
        sc, explicit = scope(c, ev, hyps)
        against, absent = [], []
        for cx in open_cx:
            if cx.get("kind") == HYP_KIND:
                if sc is None:          # scope unknown: old conservative rule
                    if set(cx.get("for", [])) & set(cited):
                        against += [x for x in cx.get("against", []) if x not in cited]
                    elif set(cx.get("against", [])) & set(cited):
                        against += [x for x in cx.get("for", []) if x not in cited]
                elif cx.get("subject") in sc:
                    against += [x for x in cx.get("against", []) if x not in cited]
            elif cx.get("kind") in FACT_KINDS and set(cx.get("evidence", [])) & set(cited):
                against += [x for x in cx["evidence"] if x not in cited]
        for x in list(against):
            if x in ev and _absence_unbounded(ev[x]):
                against.remove(x)
                absent.append(x)
        if absent:
            issues.append({"conclusion": cid, "type": "未查到不等于不存在", "detail": sorted(set(absent))})
        if lv >= 3 and against and not explicit and (sc is None or len(sc) > 1):
            issues.append({"conclusion": cid, "type": "结论假设范围不明",
                           "detail": "结论没写 hypothesis，所引证据同时支持多个假设，无法判断哪些反证针对它"})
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
