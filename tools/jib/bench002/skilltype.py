"""Skill type classification: method | procedure | checklist | case. Manual override wins."""
import re
from typing import Dict, Optional

CASE_WORDS = ("案例", "复盘", "事件", "丑闻", "危机", "失败", "教训")
CHECK_WORDS = ("清单", "检查表", "自检", "红旗", "核查表", "checklist")
PROC_WORDS = ("取证", "流程", "操作", "保全", "分析步骤", "核查流程", "排查", "邮件头", "DNS", "存档")


def classify(title: str, text: str = "", override: Optional[Dict[str, str]] = None, card: str = "") -> str:
    if override and card in override:
        return override[card]
    t = (title or "")
    if any(w in t for w in CASE_WORDS) or re.search(r"[：:].*(?:与|和).*(?:案|事件)", t):
        return "case"
    if any(w.lower() in t.lower() for w in CHECK_WORDS):
        return "checklist"
    if any(w in t for w in PROC_WORDS):
        return "procedure"
    return "method"
