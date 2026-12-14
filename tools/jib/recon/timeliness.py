"""Information age check. Each evidence item gets an age (days) relative to case.as_of and is
flagged stale when older than the max age for its volatility class (or its own ``max_age_days``, which a
project sets for short-lived items such as listings or quotes). Dates come from the
evidence, else from its source's published date. R11: years mentioned in the claim text are NOT used as the
evidence date (a text may describe an older period); such items stay "无日期" and need a date field."""
from __future__ import annotations

import datetime as dt
from typing import List, Optional

from tools.jib.date_validator import extract_dates

MAX_AGE = {"high": 90, "medium": 365, "low": 3650}   # prices/market | org/ownership/policy | history
DEFAULT_VOL = "medium"


def _parse(s: str) -> Optional[dt.date]:
    if not s:
        return None
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        refs = extract_dates(str(s))
        return refs[0].end if refs else None


def evidence_date(e: dict, src: dict) -> tuple:
    for field, val in (("evidence", e.get("date")), ("source", (src or {}).get("published"))):
        d = _parse(val)
        if d:
            return d, field
    return None, "none"


def check(case: dict, max_age: dict = None) -> List[dict]:
    max_age = {**MAX_AGE, **(max_age or {})}
    as_of = _parse(case.get("as_of")) or dt.date.today()
    srcs = {s["id"]: s for s in case.get("sources", [])}
    out = []
    for e in case.get("evidence", []):
        d, how = evidence_date(e, srcs.get(e.get("source")))
        vol = e.get("volatility") or DEFAULT_VOL
        rec = {"evidence": e["id"], "date": d.isoformat() if d else None, "date_from": how, "volatility": vol}
        if d is None:
            rec.update(status="无日期", age_days=None)
            if extract_dates(str(e.get("claim", ""))):
                rec["text_dates_ignored"] = True      # dates in the text describe content, not when it was observed
        else:
            age = (as_of - d).days
            rec["age_days"] = age
            if age < 0:
                rec["status"] = "日期晚于基准日"
            elif age > (e.get("max_age_days") if isinstance(e.get("max_age_days"), (int, float))
                        and not isinstance(e.get("max_age_days"), bool) else max_age.get(vol, MAX_AGE[DEFAULT_VOL])):
                rec["status"] = "过期"
            else:
                rec["status"] = "有效"
        e["age_status"] = rec["status"]
        out.append(rec)
    return out
