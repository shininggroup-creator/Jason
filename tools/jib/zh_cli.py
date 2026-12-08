"""Chinese argparse messages: import this module (``import tools.jib.zh_cli``) before parsing, and
usage / help / error text that argparse itself prints is shown in Chinese. Tools keep English names
for commands and options (AGENTS.md rule 2)."""
from __future__ import annotations

import argparse

ZH = {
    "usage: ": "用法：",
    "positional arguments": "位置参数",
    "options": "选项",
    "optional arguments": "可选参数",
    "show this help message and exit": "显示本帮助并退出",
    "the following arguments are required: %s": "缺少必需参数：%s",
    "unrecognized arguments: %s": "无法识别的参数：%s",
    "invalid choice: %(value)r (choose from %(choices)s)": "无效选项：%(value)r（可选：%(choices)s）",
    "argument %(argument_name)s: %(message)s": "参数 %(argument_name)s：%(message)s",
    "%(prog)s: error: %(message)s\n": "%(prog)s：错误：%(message)s\n",
    "expected one argument": "需要一个参数值",
    "invalid %(type)s value: %(value)r": "%(type)s 类型的值无效：%(value)r",
    "ambiguous option: %(option)s could match %(matches)s": "选项不明确：%(option)s 可能是 %(matches)s",
    "not allowed with argument %s": "不能和参数 %s 同时使用",
    "one of the arguments %s is required": "必须提供以下参数之一：%s",
    "required": "必需",
}


def _zh(s: str) -> str:
    return ZH.get(s, s)


argparse._ = _zh
_orig_ngettext = argparse.ngettext


def _ngettext(singular, plural, n):
    return _zh(_orig_ngettext(singular, plural, n))


argparse.ngettext = _ngettext


# ---- printed summaries: translate known keys so what a person sees is Chinese ----
import json as _json

KEYS = {
    "answers": "答卷数", "questions": "题数", "jobs": "任务数", "missing": "缺答", "graded": "已评分", "regraded": "重评数",
    "todo": "待办", "graders": "评分者", "budget_left": "剩余预算", "spent_usd_upper_bound": "花费上限（美元）",
    "calls": "调用次数", "mode": "模式", "estimate": "估算", "dry_run": "演练", "execute": "执行",
    "anchor_pairs": "锚题对数", "kappa": "一致性 kappa", "group": "组", "tool_calls": "工具调用", "kbsearch_calls": "知识库检索次数",
    "card_reads": "读卡次数", "violations": "违规", "n_violations": "违规数", "n": "数量", "families": "题族数",
    "applies_true": "适用", "applies_false": "不适用", "missing_answer": "缺答", "review_floor": "审核下限", "allowed": "允许数",
    "stats": "统计", "written": "已写入", "returncode": "返回码", "packet": "作答包", "chars": "字数", "accuracy": "正确率",
    "base_prompt_sha": "基础提示词哈希", "summary": "汇总", "corrections": "待修正事项", "stop": "停止判断",
    "duplicate_sources": "重复来源", "steps": "步数", "stop_at": "应停步", "reason": "原因", "wasted_steps": "多余步数",
    "target": "对象", "type": "类型", "fix": "修改建议", "detail": "详情", "a": "来源甲", "b": "来源乙",
}


def zh_obj(o):
    if isinstance(o, dict):
        return {KEYS.get(k, k): zh_obj(v) for k, v in o.items()}
    if isinstance(o, list):
        return [zh_obj(x) for x in o]
    return o


def zh_json(o, **kw) -> str:
    kw.pop("ensure_ascii", None)
    return _json.dumps(zh_obj(o), ensure_ascii=False, **kw)
