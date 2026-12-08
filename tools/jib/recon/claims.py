"""Fact vs. inference: classify claim wording and check declared kinds.

kinds: fact (directly observed / documented datum), reported (someone says so),
inference (reasoned from other facts), speculation (guess, rumour, forecast).
Rules are wording-based; they flag, they do not decide truth.
"""
from __future__ import annotations

import re
from typing import List

SPEC = re.compile(r"可能|或许|也许|大概|据传|传闻|传言|网传|猜测|预计|预期|估计|似乎|疑似|恐怕|有望|或将|"
                  r"\b(may|might|could|possibly|perhaps|rumou?r|reportedly|allegedly|expected|likely|speculat\w*)\b", re.I)
INFER = re.compile(r"因此|所以|说明|表明|意味着|推断|推测|可见|由此|显示出|反映出|暗示|"
                   r"\b(suggests?|indicates?|implies|therefore|thus|hence|infer\w*)\b", re.I)
REPORT = re.compile(r"据[^，,。]{0,12}(称|报道|透露|表示|介绍)|声明|声称|宣称|表示|称[，:：]|称将|称其|称已|自称|宣布|通报|"
                    r"\b(said|says|claims?|according to|stated|announced)\b", re.I)
DATUM = re.compile(r"\d|[一二三四五六七八九十百千万亿]+[元家个人次年月日%]|https?://")

KINDS = ("fact", "reported", "inference", "speculation")
KIND_ZH = {"fact": "事实", "reported": "转述", "inference": "推断", "speculation": "推测"}


def classify_why(text: str) -> tuple:
    """(kind, marker). marker is the matched wording, or '' when the kind is only a default."""
    for kind, rx in (("speculation", SPEC), ("inference", INFER), ("reported", REPORT)):
        m = rx.search(text)
        if m:
            return kind, m.group(0)
    return ("fact" if DATUM.search(text) else "inference"), ""


def classify(text: str) -> str:
    return classify_why(text)[0]


def check_kinds(case: dict) -> List[dict]:
    """Fill missing kinds; flag declared 'fact' whose wording is speculative or inferential,
    and 'fact' from a source whose own reliability is unknown or poor (E/F)."""
    issues = []
    rel = {s["id"]: (s.get("reliability") or "F").upper()[:1] for s in case.get("sources", [])}
    for e in case.get("evidence", []):
        auto, marker = classify_why(e.get("claim", ""))
        if not e.get("kind"):
            e["kind"] = auto
            e["kind_auto"] = True
            continue
        # flag only on explicit wording; a plain statement without numbers is not evidence of inference
        # (pilot false positive: a plain registry rule was flagged)
        if e["kind"] == "fact" and auto in ("speculation", "inference") and marker:
            issues.append({"evidence": e["id"], "type": "事实标注存疑",
                           "message": f"标为事实，但措辞像{KIND_ZH[auto]}（“{marker}”）：{e['claim'][:40]}"})
        if e["kind"] == "fact" and rel.get(e.get("source"), "F") in ("E", "F"):
            issues.append({"evidence": e["id"], "type": "低可靠来源的事实",
                           "message": "来源可靠性为 E/F 或未评级，不宜直接当作事实"})
    return issues
