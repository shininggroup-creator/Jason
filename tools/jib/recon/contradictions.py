"""Contradiction ledger: detect value conflicts and hypothesis conflicts, keep them open
until a resolution is written. Unresolved contradictions must surface in the report."""
from __future__ import annotations

import hashlib
from collections import defaultdict
from typing import List

from tools.jib.core.dedup import normalize_text


def _num(v):
    try:
        return float(str(v).replace(",", "").replace("%", ""))
    except (TypeError, ValueError):
        return None


def detect(case: dict, rel_tol: float = 0.05) -> List[dict]:
    """New contradictions:
    - value: two evidence items on the same subject (+unit) whose values differ by > rel_tol
      (non-numeric values: differ after normalisation);
    - hypothesis: one item supports H while another contradicts H.
    Existing ledger entries (same evidence set) keep their status."""
    found = []
    by_subj = defaultdict(list)
    for e in case.get("evidence", []):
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
                    found.append({"evidence": sorted([a["id"], b["id"]]), "kind": "数值冲突",
                                  "subject": a["subject"], "values": [a["value"], b["value"]]})
    sup, con = defaultdict(set), defaultdict(set)
    for e in case.get("evidence", []):
        for h in e.get("supports", []):
            sup[h].add(e["id"])
        for h in e.get("contradicts", []):
            con[h].add(e["id"])
    for h in sup:
        if con.get(h):
            found.append({"evidence": sorted(sup[h] | con[h]), "kind": "假设证据相反", "subject": h,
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
        raise ValueError("resolution text required")
    for c in case.get("contradictions", []):
        if c["id"] == cx_id:
            c["status"], c["resolution"] = "resolved", resolution
            return c
    raise KeyError(cx_id)


def open_items(case: dict) -> List[dict]:
    return [c for c in case.get("contradictions", []) if c.get("status") != "resolved"]
