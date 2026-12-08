"""Contradiction ledger: detect value conflicts and hypothesis conflicts, keep them open
until a resolution is written. Unresolved contradictions must surface in the report."""
from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from typing import List

from tools.jib.core.dedup import normalize_text


def _num(v):
    try:
        return float(str(v).replace(",", "").replace("%", ""))
    except (TypeError, ValueError):
        return None


FACT_KINDS = ("数值冲突",)          # genuinely incompatible statements about one fact
BASIS_KIND, PERIOD_KIND, HYP_KIND = "口径差异", "时点差异", "假设证据相反"


_CN_Q = {"一": "1", "二": "2", "三": "3", "四": "4"}


def _period(e: dict):
    """Canonical observation period ("2024", "2024-Q3", "2024-06"), or None when absent or not parseable.
    Spelling variants of one period ("2024" / "2024年", "2024-06" / "2024年6月") compare equal (independent
    review of BUGFIX-001); an unparseable period returns None so the pair stays a factual conflict."""
    m = e.get("metric") if isinstance(e.get("metric"), dict) else {}
    p = e.get("period") or m.get("period")
    if p in (None, ""):
        return None
    t = str(p).strip()
    y = re.fullmatch(r"(\d{4})\s*年?(?:\s*[-/.]?\s*(?:[Qq]\s*([1-4])|第\s*([1-4一二三四])\s*季度?|(\d{1,2})\s*月?))?", t)
    if not y:
        return None
    year, q1, q2, mon = y.groups()
    if q1 or q2:
        return f"{year}-Q{q1 or _CN_Q.get(q2, q2)}"
    if mon:
        return f"{year}-{int(mon):02d}" if 1 <= int(mon) <= 12 else None
    return year


BASIS_KEYS = ("definition", "unit", "geography", "region", "basis", "method", "scope")


def _basis_differs(a: dict, b: dict) -> bool:
    """Both items describe their basis and a basis key differs (BUGFIX-001). Only basis keys count (notes or
    other fields do not), and a value contained in the other ("上海" / "上海市") is the same basis."""
    ma, mb = a.get("metric"), b.get("metric")
    if not (isinstance(ma, dict) and isinstance(mb, dict)):
        return False
    for k in set(ma) & set(mb) & set(BASIS_KEYS):
        x, y = normalize_text(str(ma[k])), normalize_text(str(mb[k]))
        if x and y and x not in y and y not in x:
            return True
    return False


def _hyp_marks(e: dict):
    """(supported, contradicted) hypotheses: explicit ACH marks (C / I / II) count as well as supports/contradicts."""
    def ids(v):
        return {str(x) for x in v if isinstance(x, (str, int))} if isinstance(v, list) else set()
    sup, con = ids(e.get("supports")), ids(e.get("contradicts"))
    ach_marks = e.get("ach") if isinstance(e.get("ach"), dict) else {}
    for h, m in ach_marks.items():
        if m == "C":
            sup.add(h)
        elif m in ("I", "II"):
            con.add(h)
    return sup, con


def detect(case: dict, rel_tol: float = 0.05) -> List[dict]:
    """New contradictions:
    - value: two evidence items on the same subject (+unit) whose values differ by > rel_tol
      (non-numeric values: differ after normalisation). Classified (JIB-RECON-BUGFIX-001):
        口径差异  both items state a basis (metric) and it differs  -> not comparable, not a factual conflict
        时点差异  both items state an observation period and it differs -> a change over time, not a conflict
        数值冲突  otherwise (same or unknown basis and period) -> a genuine factual contradiction; an item with no
                 basis or period stays here: what was not stated is not assumed to differ
    - hypothesis (假设证据相反): one item supports H while another contradicts H. This is a tension inside ONE
      hypothesis for ACH to weigh, not a factual contradiction; evidence supporting several hypotheses only
      matters for the hypothesis that also has evidence against it.
    Existing ledger entries (same evidence set) keep their status."""
    found = []
    by_subj = defaultdict(list)
    for e in case.get("evidence", []):
        if e.get("status") == "retracted":
            continue
        if e.get("subject") and e.get("value") not in (None, ""):
            by_subj[(normalize_text(e["subject"]), normalize_text(str(e.get("unit", ""))))].append(e)
    for (subj, _), items in by_subj.items():
        for i, a in enumerate(items):
            for b in items[i + 1:]:
                va, vb = _num(a["value"]), _num(b["value"])
                if va is not None and vb is not None:
                    diff = abs(va - vb) > rel_tol * max(abs(va), abs(vb), 1e-9)
                else:
                    diff = normalize_text(str(a["value"])) != normalize_text(str(b["value"]))
                if diff:
                    pa, pb = _period(a), _period(b)
                    kind = (BASIS_KIND if _basis_differs(a, b) else
                            PERIOD_KIND if pa and pb and pa != pb else "数值冲突")
                    found.append({"evidence": sorted([a["id"], b["id"]]), "kind": kind,
                                  "subject": a["subject"], "values": [a["value"], b["value"]]})
    sup, con = defaultdict(set), defaultdict(set)
    for e in case.get("evidence", []):
        if e.get("status") == "retracted":
            continue
        s_, c_ = _hyp_marks(e)
        for h in s_:
            sup[h].add(e["id"])
        for h in c_:
            con[h].add(e["id"])
    for h in sup:
        if con.get(h):
            found.append({"evidence": sorted(sup[h] | con[h]), "kind": HYP_KIND, "subject": h,
                          "for": sorted(sup[h]), "against": sorted(con[h])})
    return found


def update_ledger(case: dict) -> List[dict]:
    ledger = case.setdefault("contradictions", [])
    known = {tuple(c["evidence"]): c for c in ledger}
    for f in detect(case):
        key = tuple(f["evidence"])
        if key in known:
            known[key].update({k: v for k, v in f.items() if k not in ("status", "resolution")})
            continue
        f["id"] = "CX-" + hashlib.sha1("|".join(key).encode()).hexdigest()[:6]
        f["status"] = "open"
        f["resolution"] = ""
        ledger.append(f)
        known[key] = f
    return ledger


def resolve(case: dict, cx_id: str, resolution: str) -> dict:
    if not resolution.strip():
        raise ValueError("必须写明解决依据")
    for c in case.get("contradictions", []):
        if c["id"] == cx_id:
            c["status"], c["resolution"] = "resolved", resolution
            return c
    raise KeyError(cx_id)


def open_items(case: dict) -> List[dict]:
    return [c for c in case.get("contradictions", []) if c.get("status") != "resolved"]


def open_facts(case: dict) -> List[dict]:
    """Open GENUINE contradictions only (incompatible values on one fact). A hypothesis with evidence both for
    and against is normal in ACH and is weighed there; basis / period differences are not contradictions.
    Use this, not open_items, wherever a contradiction blocks stopping or marks evidence as disputed
    (JIB-RECON-BUGFIX-001)."""
    return [c for c in open_items(case) if c.get("kind") in FACT_KINDS]


def hypothesis_balance(case: dict) -> dict:
    """{H: {"for": n, "against": n}} over live evidence, for the report (weighing belongs to ACH)."""
    out = {h.get("id"): {"for": 0, "against": 0} for h in case.get("hypotheses", [])}
    for e in case.get("evidence", []):
        if e.get("status") == "retracted":
            continue
        s_, c_ = _hyp_marks(e)
        for h in s_:
            out.setdefault(h, {"for": 0, "against": 0})["for"] += 1
        for h in c_:
            out.setdefault(h, {"for": 0, "against": 0})["against"] += 1
    return out


def self_contradicting(case: dict) -> List[dict]:
    """One evidence item both supports and contradicts the same hypothesis: a coding error to fix."""
    out = []
    for e in case.get("evidence", []):
        if e.get("status") == "retracted":
            continue
        s_, c_ = _hyp_marks(e)
        both = sorted(s_ & c_)
        if both:
            out.append({"evidence": e.get("id"), "hypotheses": both})
    return out
