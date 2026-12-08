"""Currency and unit checks for Markdown reports.

Checks:
  * mixed_currency_no_fx  one paragraph uses >=2 currencies but no exchange rate is given
  * fx_without_timepoint  an exchange rate is given but without a date / time point
  * ambiguous_dollar      bare "$" without AUD/USD/... and no document-level currency note
  * ambiguous_yen         "¥/￥" without context telling CNY from JPY
  * magnitude_jump        the same metric differs >= 1000x within the document
  * nominal_vs_real       money growth across years without "实际/通胀调整/不变价" wording

CLI: python3 -m tools.jib.unit_validator file.md [--jump-ratio 1000]
"""

import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import re
import sys
from collections import defaultdict
from typing import Dict, List, Optional, Tuple

from .common import (Issue, clip, dump_json, find_quantities, fmt_num, issues_report,
                     iter_content_lines, paragraphs, read_text)

# (regex, canonical code). Order matters: specific before generic.
CURRENCY_PATTERNS: List[Tuple[str, str]] = [
    (r"\bAUD\b|(?<![A-Z])A\$|AU\$|澳元|澳币|澳大利亚元", "AUD"),
    (r"\bUSD\b|US\$|U\.S\.\s?dollars?|美元|美金", "USD"),
    (r"\bNZD\b|NZ\$|纽元|新西兰元", "NZD"),
    (r"\bHKD\b|HK\$|港元|港币", "HKD"),
    (r"\bSGD\b|(?<![A-Z])S\$|新加坡元|新元", "SGD"),
    (r"\bCAD\b|(?<![A-Z])C\$|加元|加币", "CAD"),
    (r"\bRMB\b|\bCNY\b|人民币|(?<![美澳港日欧加新纽])元(?!素|旦|宵|老|首|年|月|朝|代)", "CNY"),
    (r"\bJPY\b|日元|日圆", "JPY"),
    (r"\bEUR\b|€|欧元", "EUR"),
    (r"\bGBP\b|£|英镑", "GBP"),
]
COMPILED = [(re.compile(p), c) for p, c in CURRENCY_PATTERNS]
BARE_DOLLAR = re.compile(r"(?<![A-Za-z])\$(?=\s?\d)")
YEN = re.compile(r"[¥￥]")
FX_RE = re.compile(r"(汇率|兑|折合|折算|换算|exchange rate|\bFX\b|converted at|@\s?\d|=\s?\d+(\.\d+)?\s?(USD|AUD|CNY|RMB))", re.I)
TIMEPOINT_RE = re.compile(r"((19|20)\d{2}|截至|截止|当日|当天|as of|as at|on \w+ \d|月|日)", re.I)
DOC_CURRENCY_NOTE = re.compile(
    r"(单位[：:]\s*(?:万|亿|千|百万)?\s*(澳元|美元|人民币|元|AUD|USD|CNY|RMB))|((以下|本文|全文|文中)?(金额|货币)[^。\n]{0,10}(均为|均以|单位为|以)\s*(澳元|美元|人民币|AUD|USD|CNY|RMB))"
    r"|(all (figures|amounts) (are )?in (AUD|USD|CNY|RMB|NZD|HKD))|(\$ (refers to|means|denotes) (AUD|USD|NZD|HKD))", re.I)
REAL_RE = re.compile(r"(实际|通胀调整|经通胀|剔除通胀|扣除通胀|不变价|可比价|real terms|inflation[- ]adjusted|constant prices?|in real)", re.I)
GROWTH_RE = re.compile(r"(增长|增加|上涨|增幅|涨幅|提高|翻番|翻了|grew|growth|increase|rose|risen|up \d)", re.I)
YEAR_RE = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")
METRIC_RE = re.compile(r"([一-鿿]{2,8}|[A-Za-z][A-Za-z ]{2,24}?)\s*(?:为|是|达到?|约|共|：|:|of|was|is|were|reached|at)?\s*(?:约|近|超)?\s*$")
STOP_METRIC = {"其中", "分别", "合计", "总计", "增长", "增加", "下降", "减少", "同比", "环比", "约", "共"}


def currencies_in(text: str) -> Dict[str, int]:
    found: Dict[str, int] = {}
    for rx, code in COMPILED:
        for m in rx.finditer(text):
            found.setdefault(code, m.start())
    return found


def _money_amounts(line: str) -> List[Tuple[str, float]]:
    """Return [(raw, value)] for numbers adjacent to a currency marker."""
    out = []
    for q in find_quantities(line):
        if q.kind != "num" or not q.comparable:
            continue
        before = line[max(0, q.start - 5):q.start]
        after = line[q.end:q.end + 6]
        if re.search(r"(\$|¥|￥|€|£|AUD|USD|RMB|CNY|EUR|GBP)\s?$", before) or \
                re.match(r"\s?(元|万元|亿元|美元|澳元|欧元|英镑|日元|港元|人民币|AUD|USD|RMB|CNY|dollars?)", after):
            out.append((q.raw, q.value))
    return out


def check_currency(text: str) -> List[Issue]:
    issues: List[Issue] = []
    doc_note = DOC_CURRENCY_NOTE.search(text) is not None
    for para in paragraphs(text):
        ptext = " ".join(l for _, l in para)
        first = para[0][0]
        cur = currencies_in(ptext)
        if len(cur) >= 2:
            if not FX_RE.search(ptext):
                issues.append(Issue(first, "mixed_currency_no_fx", "warning", clip(ptext),
                                    "同一段落混用币种 %s，未注明汇率" % "/".join(sorted(cur)),
                                    "注明汇率及时点，例如“按 2026-12-01 汇率 1 AUD = 0.65 USD 折算”"))
            elif not TIMEPOINT_RE.search(ptext[max(0, FX_RE.search(ptext).start() - 30):][:90]):
                issues.append(Issue(first, "fx_without_timepoint", "warning", clip(ptext),
                                    "给出了汇率但未注明时点", "补充汇率日期或期间平均口径"))
        for ln, line in para:
            if BARE_DOLLAR.search(line) and not doc_note:
                issues.append(Issue(ln, "ambiguous_dollar", "warning", clip(line),
                                    "“$” 未标明币种（AUD/USD/NZD/HKD…）",
                                    "写成 A$ / US$ 或在文首注明“金额单位：澳元”"))
            if YEN.search(line):
                if not re.search(r"(人民币|RMB|CNY|元|日元|JPY)", ptext):
                    issues.append(Issue(ln, "ambiguous_yen", "info", clip(line),
                                        "“¥” 可指人民币或日元", "写成 RMB/CNY 或 JPY"))
    return issues


def _metric_name(line: str, start: int) -> Optional[str]:
    m = METRIC_RE.search(line[max(0, start - 30):start])
    if not m:
        return None
    name = m.group(1).strip()
    name = re.sub(r"^(的|和|与|及|其|年|月)+", "", name)
    name = re.sub(r"(的|为|是|约|达|共)+$", "", name)
    if re.fullmatch(r"[\u4e00-\u9fff]+", name) and len(name) > 4:
        name = name[-4:]  # keep the trailing words: "后来公司收入" -> "公司收入"
    if len(name) < 2 or name in STOP_METRIC:
        return None
    return name.lower()


def check_magnitude(text: str, ratio: float = 1000.0) -> List[Issue]:
    seen: Dict[str, List[Tuple[int, str, float, str]]] = defaultdict(list)
    for ln, line in iter_content_lines(text):
        for q in find_quantities(line):
            if q.kind != "num" or not q.comparable or q.value <= 0:
                continue
            name = _metric_name(line, q.start)
            if name:
                seen[name].append((ln, q.raw, q.value, line))
    issues = []
    for name, vals in seen.items():
        if len(vals) < 2:
            continue
        lo = min(vals, key=lambda v: v[2])
        hi = max(vals, key=lambda v: v[2])
        if lo[2] > 0 and hi[2] / lo[2] >= ratio:
            issues.append(Issue(hi[0], "magnitude_jump", "warning", clip(hi[3]),
                                "指标“%s”前后相差 %s 倍：第 %d 行 %s vs 第 %d 行 %s" % (
                                    name, fmt_num(hi[2] / lo[2]), lo[0], lo[1], hi[0], hi[1]),
                                "核对单位（万/亿/千/百万）是否写错或口径不同"))
    return issues


def check_nominal_real(text: str) -> List[Issue]:
    issues = []
    doc_real = REAL_RE.search(text) is not None
    for para in paragraphs(text):
        ptext = " ".join(l for _, l in para)
        years = set(YEAR_RE.findall(ptext))
        if len(years) < 2 or not GROWTH_RE.search(ptext):
            continue
        amounts = []
        for _, line in para:
            amounts += _money_amounts(line)
        if not amounts or REAL_RE.search(ptext) or doc_real:
            continue
        issues.append(Issue(para[0][0], "nominal_vs_real", "info", clip(ptext),
                            "跨年份（%s）比较金额增长，未说明是名义值还是实际值" % "、".join(sorted(years)),
                            "注明“名义”或给出通胀调整后的实际增长（不变价）"))
    return issues


def validate_text(text: str, jump_ratio: float = 1000.0) -> List[Issue]:
    return check_currency(text) + check_magnitude(text, jump_ratio) + check_nominal_real(text)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="检查 Markdown 文档中的币种和单位。")
    ap.add_argument("files", nargs="+", help="要检查的文件（可多个）")
    ap.add_argument("--jump-ratio", type=float, default=1000.0, help="数量级跳变阈值")
    args = ap.parse_args(argv)
    reps = [issues_report(p, validate_text(read_text(p), args.jump_ratio)) for p in args.files]
    dump_json(reps[0] if len(reps) == 1 else reps)
    return 0


if __name__ == "__main__":
    sys.exit(main())
