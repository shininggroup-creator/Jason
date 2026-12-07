"""Numeric statement checker for Chinese / English Markdown.

Checks (heuristic, line-based):
  * percent_vs_point      "从 3% 升到 5%，增长 2%" -> should be 2 个百分点 or 66.7%
  * growth_rate_mismatch  stated growth rate differs from (B-A)/A
  * difference_mismatch   stated absolute change / gap differs from B-A
  * ratio_mismatch        stated "是…的 N 倍" differs from B/A
  * multiplier_ambiguous  "增长 3 倍" / "3 times more" (could mean x3 or x4)
  * multiplier_vs_rate    "是原来的 3 倍，增长 300%" (x3 == +200%)
  * direction_mismatch    "增长" but the value went down (or vice versa)
  * share_sum             shares (占比) do not add to 100%
  * group_sum             parts do not add to the stated total
  * comparison_error      "A 大于 B" while A < B
Unit normalisation (万/亿/千/百万/billion/million/k/M/B) is done in
``tools.jib.common.find_quantities``; ``--normalize`` lists all quantities.

CLI: python3 -m tools.jib.numeric_validator file.md [--tol-pct 0.5] [--tol-rel 0.01]
"""

import argparse
import re
import sys
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .common import (Issue, Quantity, clip, dump_json, find_quantities, find_tables,
                     fmt_num, issues_report, iter_content_lines, paragraphs,
                     parse_cn_small, read_text, split_sentences)


@dataclass
class Config:
    tol_pct: float = 0.5    # absolute tolerance for rates, in percentage points
    tol_rel: float = 0.01   # relative tolerance for amounts (1%)
    tol_sum: float = 1.0    # tolerance for percent sums (rounding)
    tol_bp: float = 2.0     # tolerance for basis-point statements


UP_WORDS = r"(增长|增加|上升|提高|提升|上涨|增幅|涨幅|增速|增长率|升|涨|增|多出|高出|rose|rise[sn]?|increase[sd]?|grew|grow(?:th|s)?|up|gain(?:ed|s)?|higher)"
DOWN_WORDS = r"(下降|减少|降低|下跌|回落|降幅|跌幅|减幅|降|跌|减|少了|fell|fall(?:en|s)?|decline[sd]?|decrease[sd]?|drop(?:ped|s)?|down|lower)"
CHANGE_CTX = re.compile(UP_WORDS + "|" + DOWN_WORDS + r"|(变化|幅度|change|by)", re.I)
UP_RE = re.compile(UP_WORDS, re.I)
DOWN_RE = re.compile(DOWN_WORDS, re.I)
TO_RE = re.compile(r"(到|至|→|->|=>|\bto\b)", re.I)
FROM_RE = re.compile(r"(从|由|\bfrom\b)", re.I)
TO_VERB_RE = re.compile(r"(增至|升至|降至|涨至|跌至|减至|增长到|增加到|上升到|下降到|减少到|提高到|降低到|涨到|跌到|"
                        r"rose to|fell to|increased to|decreased to|grew to|dropped to|declined to)", re.I)
DIFF_WORDS = re.compile(r"(相差|差值|差距|差额|差了|gap|difference)", re.I)

NUM_OR_CN = r"(\d+(?:\.\d+)?|[一二两三四五六七八九十半]{1,3})"
TIMES_OF_RE = re.compile(r"(?:是|为|达到?|相当于|变成)\s*(?:[^，。,；;]{0,20}?)的\s*" + NUM_OR_CN + r"\s*倍")
GROW_TIMES_RE = re.compile(r"(?:增长|增加|提高|上升|扩大|上涨|增|翻)了?\s*" + NUM_OR_CN + r"\s*倍")
FANFAN_RE = re.compile(r"翻了?\s*(一|两|二|三|四|\d)\s*番")
EN_AMBIG_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:-|\s)?(?:fold\s+(?:increase|rise|growth|higher)|times\s+(?:more|higher|larger|greater|bigger))"
                         r"|(?:increased|grew|rose)\s+(?:by\s+)?(\d+(?:\.\d+)?)\s*-?\s*(?:times|fold)", re.I)
EN_TIMES_OF_RE = re.compile(r"(\d+(?:\.\d+)?)\s*times\s+(?:as\s+(?:much|many|large|high|big)|the\s+(?:size|level|amount|value))", re.I)

GT_WORDS = r"(大于|高于|超过|多于|领先于|强于|greater than|higher than|more than|larger than|exceeds?|exceeded|above)"
LT_WORDS = r"(小于|低于|少于|不及|不足|落后于|弱于|less than|lower than|smaller than|fewer than|below)"
CMP_RE = re.compile(GT_WORDS + "|" + LT_WORDS, re.I)
BI_RE = re.compile(r"比")
BI_GT = re.compile(r"^\s*(?:还|更)?(高|多|大|快|强)")
BI_LT = re.compile(r"^\s*(?:还|更)?(低|少|小|慢|弱)")

SHARE_RE = re.compile(r"(?:占比?|份额|比例为?|比重|share of|accounts? for|accounted for)\s*(?:约|为|达|是|of)?\s*$", re.I)
SHARE_KW = re.compile(r"(占比|占|份额|比例|比重|构成|分布|share|proportion|breakdown|composition)", re.I)
COMPLETE_KW = re.compile(r"(合计|总计|共计|分别|其余|其他|其它|剩余|剩下|构成|组成|全部|rest|remaining|other|respectively|breakdown)", re.I)
TOTAL_RE = re.compile(r"(总计|合计|共计|总共|总数|总额|一共|共有|共|in total|a total of|total of|totaling|totalling)\s*(?:为|是|达|约|有)?\s*$", re.I)
PART_KW = re.compile(r"(其中|包括|分别为|分别是|including|of which|consisting of)", re.I)
TOTAL_ROW_RE = re.compile(r"^(合计|总计|总和|小计|共计|total|sum|overall|all)$", re.I)


def _cn_or_num(tok: str) -> Optional[float]:
    try:
        return float(tok)
    except ValueError:
        return parse_cn_small(tok)


def _comparable(qs: List[Quantity]) -> List[Quantity]:
    return [q for q in qs if q.comparable]


def _close(a: float, b: float, tol_abs: float = 0.0, tol_rel: float = 0.0) -> bool:
    return abs(a - b) <= max(tol_abs, tol_rel * max(abs(a), abs(b)))


def _same_family(a: Quantity, b: Quantity) -> bool:
    return (a.kind == "pct") == (b.kind == "pct") and a.kind in ("num", "pct")


def find_from_to(sent: str, qs: List[Quantity]) -> Optional[Tuple[Quantity, Quantity]]:
    for i in range(len(qs) - 1):
        a, b = qs[i], qs[i + 1]
        if not _same_family(a, b):
            continue
        gap = sent[a.end:b.start]
        if len(gap) > 14 or not TO_RE.search(gap):
            continue
        before = sent[max(0, a.start - 16):a.start]
        if FROM_RE.search(before) or TO_VERB_RE.search(gap) or re.search(r"(→|->|=>)", gap):
            return a, b
    return None


def _inherit_scale(q: Quantity, ref: Quantity) -> float:
    if q.kind == "num" and not q.scale and ref.scale:
        return q.number * (ref.value / ref.number if ref.number else 1.0)
    return q.value


def _direction_word(ctx: str) -> Optional[str]:
    up = [m.end() for m in UP_RE.finditer(ctx)]
    down = [m.end() for m in DOWN_RE.finditer(ctx)]
    if not up and not down:
        return None
    if (max(up) if up else -1) > (max(down) if down else -1):
        return "up"
    return "down"


def check_growth(ln: int, sent: str, qs: List[Quantity], cfg: Config) -> List[Issue]:
    issues: List[Issue] = []
    pair = find_from_to(sent, qs)
    if not pair:
        return issues
    a, b = pair
    A, B = a.value, b.value
    for q in qs:
        if q is a or q is b:
            continue
        ctx = sent[max(0, q.start - 16):q.start]
        tail = sent[q.end:q.end + 6]
        if not (CHANGE_CTX.search(ctx) or re.match(r"\s*(的)?(增长|增幅|涨幅|降幅|growth|increase|decline)", tail)):
            continue
        if re.search(r"倍\s*$", sent[q.end:q.end + 2]) or "倍" in sent[q.end:q.end + 2]:
            continue
        word = _direction_word(ctx + tail)
        actual_dir = "up" if B > A else ("down" if B < A else None)
        if word and actual_dir and word != actual_dir and not re.search(r"(相差|差|变化|change|by)", ctx):
            issues.append(Issue(ln, "direction_mismatch", "error", clip(sent),
                                "陈述为%s，但数值从 %s 变为 %s" % ("增长" if word == "up" else "下降", a.raw, b.raw),
                                "核对方向用词或数值"))
        if a.kind == "pct":
            pp = B - A
            rel = (B - A) / A * 100 if A else None
            pp_txt = "%s 个百分点" % fmt_num(abs(pp))
            rel_txt = ("%s%%" % fmt_num(abs(rel))) if rel is not None else "无法计算（基数为 0）"
            if q.kind == "pp":
                if not _close(q.number, abs(pp), cfg.tol_pct):
                    issues.append(Issue(ln, "growth_rate_mismatch", "error", clip(sent),
                                        "%s→%s 实际变化 %s，陈述为 %s" % (a.raw, b.raw, pp_txt, q.raw),
                                        "改为 %s（相对变化 %s）" % (pp_txt, rel_txt)))
            elif q.kind == "bp":
                if not _close(q.number, abs(pp) * 100, cfg.tol_bp):
                    issues.append(Issue(ln, "growth_rate_mismatch", "error", clip(sent),
                                        "%s→%s 实际变化 %s 个基点，陈述为 %s" % (a.raw, b.raw, fmt_num(abs(pp) * 100), q.raw),
                                        "改为 %s 个基点" % fmt_num(abs(pp) * 100)))
            elif q.kind == "pct":
                if rel is not None and _close(q.number, abs(rel), cfg.tol_pct):
                    pass
                elif _close(q.number, abs(pp), cfg.tol_pct):
                    issues.append(Issue(ln, "percent_vs_point", "error", clip(sent),
                                        "百分比与百分点混淆：%s→%s 的差是 %s，不是 %s" % (a.raw, b.raw, pp_txt, q.raw),
                                        "应为 %s 或相对增长 %s" % (pp_txt, rel_txt)))
                else:
                    issues.append(Issue(ln, "growth_rate_mismatch", "error", clip(sent),
                                        "%s→%s：变化 %s，相对变化 %s；陈述为 %s" % (a.raw, b.raw, pp_txt, rel_txt, q.raw),
                                        "核对后改为 %s 或 %s" % (pp_txt, rel_txt)))
        else:
            if q.kind == "pct":
                if not A:
                    continue
                rel = (B - A) / A * 100
                if not _close(q.number, abs(rel), cfg.tol_pct, cfg.tol_rel):
                    issues.append(Issue(ln, "growth_rate_mismatch", "error", clip(sent),
                                        "%s→%s 的相对变化为 %s%%，陈述为 %s" % (a.raw, b.raw, fmt_num(abs(rel)), q.raw),
                                        "改为 %s%%（或核对原始数据）" % fmt_num(abs(rel))))
            elif q.kind == "num":
                stated = _inherit_scale(q, b)
                if not _close(stated, abs(B - A), 0.0, cfg.tol_rel):
                    issues.append(Issue(ln, "difference_mismatch", "error", clip(sent),
                                        "%s→%s 的差值为 %s，陈述为 %s" % (a.raw, b.raw, fmt_num(abs(B - A)), q.raw),
                                        "核对差值"))
        break  # only the first stated change per from-to pair
    return issues


def check_multiplier(ln: int, sent: str, qs: List[Quantity], cfg: Config) -> List[Issue]:
    issues: List[Issue] = []
    pair = find_from_to(sent, qs)
    ratio_actual = (pair[1].value / pair[0].value) if pair and pair[0].value else None

    for m in GROW_TIMES_RE.finditer(sent):
        n = _cn_or_num(m.group(1))
        if n is None:
            continue
        # skip "增长 3 倍" that is actually "是原来的 3 倍" (handled below)
        hint = ""
        if ratio_actual is not None:
            if _close(ratio_actual, n, 0, cfg.tol_rel):
                hint = "按数据实际是原来的 %s 倍（增长 %s%%），建议写成“是原来的 %s 倍”" % (
                    fmt_num(n), fmt_num((n - 1) * 100), fmt_num(n))
            elif _close(ratio_actual, n + 1, 0, cfg.tol_rel):
                hint = "按数据实际增长 %s%%（是原来的 %s 倍）" % (fmt_num(n * 100), fmt_num(n + 1))
            else:
                hint = "按数据实际是原来的 %s 倍，两种理解都不符" % fmt_num(ratio_actual)
        issues.append(Issue(ln, "multiplier_ambiguous", "warning" if not hint.endswith("不符") else "error",
                            clip(sent),
                            "“%s”有歧义：可理解为是原来的 %s 倍（增长 %s%%），或增长 %s%%（是原来的 %s 倍）" % (
                                m.group(0), fmt_num(n), fmt_num((n - 1) * 100), fmt_num(n * 100), fmt_num(n + 1)),
                            hint or "改写为“是原来的 N 倍”或“增长 X%”"))
    for m in EN_AMBIG_RE.finditer(sent):
        n = float(m.group(1) or m.group(2))
        issues.append(Issue(ln, "multiplier_ambiguous", "warning", clip(sent),
                            "'%s' is ambiguous: x%s or +%s%%?" % (m.group(0), fmt_num(n), fmt_num(n * 100)),
                            "Write 'N times as large as' or 'increased by X%'"))
    for m in FANFAN_RE.finditer(sent):
        k = _cn_or_num(m.group(1)) or 1
        issues.append(Issue(ln, "multiplier_normalized", "info", clip(sent),
                            "“%s”= 是原来的 %s 倍（增长 %s%%）" % (m.group(0), fmt_num(2 ** k), fmt_num((2 ** k - 1) * 100)),
                            ""))

    ratio_stmts = [(m, _cn_or_num(m.group(1))) for m in TIMES_OF_RE.finditer(sent)]
    ratio_stmts += [(m, float(m.group(1))) for m in EN_TIMES_OF_RE.finditer(sent)]
    for m, n in ratio_stmts:
        if n is None:
            continue
        actual = ratio_actual
        label = None
        if actual is None:
            # "X 是 Y 的 N 倍": X = last quantity before 是, Y = quantity inside the match
            before = [q for q in qs if q.end <= m.start() and q.kind in ("num", "pct")]
            inside = [q for q in qs if q.start >= m.start() and q.end <= m.start(1) and q.kind in ("num", "pct")]
            if before and inside and _same_family(before[-1], inside[0]) and inside[0].value:
                actual = before[-1].value / inside[0].value
                label = "%s / %s" % (before[-1].raw, inside[0].raw)
        elif pair:
            label = "%s / %s" % (pair[1].raw, pair[0].raw)
        if actual is not None and not _close(actual, n, 0, cfg.tol_rel):
            issues.append(Issue(ln, "ratio_mismatch", "error", clip(sent),
                                "陈述为 %s 倍，实际 %s = %s 倍" % (fmt_num(n), label, fmt_num(actual)),
                                "改为 %s 倍" % fmt_num(actual)))
        # "是原来的 3 倍，增长 300%"
        for q in qs:
            if q.kind != "pct" or (pair and q in pair):
                continue
            ctx = sent[max(0, q.start - 8):q.start]
            if not UP_RE.search(ctx):
                continue
            if _close(q.number, n * 100, cfg.tol_pct) and not _close(n * 100, (n - 1) * 100, cfg.tol_pct):
                issues.append(Issue(ln, "multiplier_vs_rate", "error", clip(sent),
                                    "是原来的 %s 倍 = 增长 %s%%，不是 %s" % (fmt_num(n), fmt_num((n - 1) * 100), q.raw),
                                    "改为增长 %s%%" % fmt_num((n - 1) * 100)))
    return issues


def check_difference(ln: int, sent: str, qs: List[Quantity], cfg: Config) -> List[Issue]:
    m = DIFF_WORDS.search(sent)
    if not m or find_from_to(sent, qs):
        return []
    before = [q for q in qs if q.end <= m.start() and q.kind in ("num", "pct")]
    after = [q for q in qs if q.start >= m.end()]
    if len(before) < 2 or not after:
        return []
    x, y, d = before[-2], before[-1], after[0]
    if not _same_family(x, y):
        return []
    gap = abs(x.value - y.value)
    if x.kind == "pct":
        if d.kind == "pct":
            if _close(d.number, gap, cfg.tol_pct):
                return [Issue(ln, "percent_vs_point", "warning", clip(sent),
                              "两个百分比之差应以“百分点”表述：%s 与 %s 相差 %s 个百分点" % (x.raw, y.raw, fmt_num(gap)),
                              "改为“相差 %s 个百分点”" % fmt_num(gap))]
            return [Issue(ln, "difference_mismatch", "error", clip(sent),
                          "%s 与 %s 相差 %s 个百分点，陈述为 %s" % (x.raw, y.raw, fmt_num(gap), d.raw), "核对差值")]
        if d.kind == "pp" and not _close(d.number, gap, cfg.tol_pct):
            return [Issue(ln, "difference_mismatch", "error", clip(sent),
                          "%s 与 %s 相差 %s 个百分点，陈述为 %s" % (x.raw, y.raw, fmt_num(gap), d.raw), "核对差值")]
        return []
    if d.kind == "num":
        stated = _inherit_scale(d, x)
        if not _close(stated, gap, 0, cfg.tol_rel):
            return [Issue(ln, "difference_mismatch", "error", clip(sent),
                          "%s 与 %s 相差 %s，陈述为 %s" % (x.raw, y.raw, fmt_num(gap), d.raw), "核对差值")]
    return []


def check_comparison(ln: int, sent: str, qs: List[Quantity], cfg: Config) -> List[Issue]:
    issues: List[Issue] = []
    for m in CMP_RE.finditer(sent):
        gt = m.group(1) is not None
        before = [q for q in qs if q.end <= m.start() and q.kind in ("num", "pct")]
        after = [q for q in qs if q.start >= m.end() and q.kind in ("num", "pct")]
        if not before or not after:
            continue
        x, y = before[-1], after[0]
        if not _same_family(x, y):
            continue
        if sent[m.end():y.start].strip() == "" and re.search(r"(超过|多于|more than|above|不足|less than|below)", m.group(0), re.I) \
                and m.start() - x.end > 12:
            # "超过 300 家" style quantifier, not a comparison between two values
            continue
        if re.search(r"[，,]\s*$", sent[x.end:m.start()]) is None and m.start() - x.end > 20:
            continue
        bad = (gt and x.value <= y.value) or ((not gt) and x.value >= y.value)
        if bad:
            issues.append(Issue(ln, "comparison_error", "error", clip(sent),
                                "陈述 %s “%s” %s，但 %s %s %s" % (x.raw, m.group(0), y.raw, fmt_num(x.value),
                                                            "≤" if gt else "≥", fmt_num(y.value)),
                                "核对比较方向或数值"))
    for m in BI_RE.finditer(sent):
        before = [q for q in qs if q.end <= m.start() and q.kind in ("num", "pct")]
        after = [q for q in qs if q.start >= m.end() and q.kind in ("num", "pct")]
        if not before or not after:
            continue
        x, y = before[-1], after[0]
        if not _same_family(x, y) or y.start - m.end() > 15:
            continue
        rest = sent[y.end:y.end + 8]
        rest = re.sub(r"^\s*(的|还|要|更)?", "", rest)
        if BI_GT.match(rest) and x.value <= y.value:
            issues.append(Issue(ln, "comparison_error", "error", clip(sent),
                                "陈述 %s 比 %s 高/多，但数值相反" % (x.raw, y.raw), "核对比较方向或数值"))
        elif BI_LT.match(rest) and x.value >= y.value:
            issues.append(Issue(ln, "comparison_error", "error", clip(sent),
                                "陈述 %s 比 %s 低/少，但数值相反" % (x.raw, y.raw), "核对比较方向或数值"))
    return issues


def check_share_sum_paragraph(para: List[Tuple[int, str]], cfg: Config) -> List[Issue]:
    text = "\n".join(l for _, l in para)
    if text.lstrip().startswith("|"):
        return []
    shares: List[Tuple[int, Quantity]] = []
    for ln, line in para:
        for q in find_quantities(line):
            if q.kind == "pct" and SHARE_RE.search(line[max(0, q.start - 12):q.start]):
                shares.append((ln, q))
    if len(shares) < 2:
        return []
    total = sum(q.number for _, q in shares)
    first_ln = shares[0][0]
    snippet = clip(" ".join(l.strip() for _, l in para))
    if total > 100 + cfg.tol_sum:
        return [Issue(first_ln, "share_sum", "error", snippet,
                      "占比之和为 %s%%，超过 100%%" % fmt_num(total), "核对各项占比或口径（是否可多选）")]
    if total < 100 - cfg.tol_sum and (len(shares) >= 3 or COMPLETE_KW.search(text)):
        return [Issue(first_ln, "share_sum", "warning", snippet,
                      "占比之和为 %s%%，不等于 100%%" % fmt_num(total), "补充“其他”项或核对数字")]
    return []


def check_group_sum_line(ln: int, line: str, cfg: Config) -> List[Issue]:
    qs = [q for q in find_quantities(line) if q.comparable]
    for i, q in enumerate(qs):
        if q.kind != "num" or not TOTAL_RE.search(line[max(0, q.start - 12):q.start]):
            continue
        rest = line[q.end:]
        pm = PART_KW.search(rest)
        if not pm or pm.start() > 20:
            continue
        parts = [p for p in qs[i + 1:] if p.kind == "num" and p.start >= q.end + pm.end()]
        if len(parts) < 2:
            continue
        s = sum(_inherit_scale(p, q) for p in parts)
        if _close(s, q.value, 0, cfg.tol_rel):
            continue
        sev = "error" if s > q.value else "warning"
        return [Issue(ln, "group_sum", sev, clip(line),
                      "分组之和 %s %s 总数 %s" % (fmt_num(s), ">" if s > q.value else "<", q.raw),
                      "核对分组或补全未列出的分组")]
    return []


def check_tables(text: str, cfg: Config) -> List[Issue]:
    issues: List[Issue] = []
    for t in find_tables(text):
        ncol = len(t.header)
        for c in range(1, ncol):
            vals = []
            total = None
            for ln, row in t.rows:
                if c >= len(row):
                    continue
                qs = [q for q in find_quantities(row[c]) if not q.date_part]
                if len(qs) != 1:
                    continue
                label = re.sub(r"[*_`\s]", "", row[0]) if row else ""
                if TOTAL_ROW_RE.match(label):
                    total = (ln, qs[0])
                else:
                    vals.append((ln, qs[0]))
            if len(vals) < 2:
                continue
            kinds = {q.kind for _, q in vals}
            if len(kinds) != 1:
                continue
            kind = kinds.pop()
            s = sum(q.value for _, q in vals)
            head = t.header[c]
            if total is not None:
                tv = total[1].value
                tol_ok = _close(s, tv, cfg.tol_sum) if kind == "pct" else _close(s, tv, 0, cfg.tol_rel)
                if not tol_ok:
                    issues.append(Issue(total[0], "group_sum", "error", "表格列“%s”" % head,
                                        "各行之和 %s ≠ 合计行 %s" % (fmt_num(s), total[1].raw),
                                        "核对各行数字或合计"))
            elif kind == "pct" and SHARE_KW.search(head + " " + " ".join(t.header)):
                # Only columns that look like a composition (sum roughly 100) are
                # checked; independent ratios per row (e.g. usage %) are skipped.
                if not _close(s, 100.0, cfg.tol_sum) and 80.0 <= s <= 120.0:
                    issues.append(Issue(t.header_line, "share_sum", "error" if s > 100 else "warning",
                                        "表格列“%s”" % head,
                                        "占比列之和为 %s%%，不等于 100%%" % fmt_num(s),
                                        "核对各项占比或补充“其他”行"))
    return issues


def validate_text(text: str, cfg: Optional[Config] = None) -> List[Issue]:
    cfg = cfg or Config()
    issues: List[Issue] = []
    for ln, line in iter_content_lines(text):
        if line.strip().startswith("|"):
            # table cells: still run sentence-level checks on the raw row text
            pass
        for sent, _ in split_sentences(line):
            qs = _comparable(find_quantities(sent))
            issues += check_growth(ln, sent, qs, cfg)
            issues += check_multiplier(ln, sent, qs, cfg)
            issues += check_difference(ln, sent, qs, cfg)
            issues += check_comparison(ln, sent, qs, cfg)
        issues += check_group_sum_line(ln, line, cfg)
    for para in paragraphs(text):
        issues += check_share_sum_paragraph(para, cfg)
    issues += check_tables(text, cfg)
    return _dedupe(issues)


def _dedupe(issues: List[Issue]) -> List[Issue]:
    seen = set()
    out = []
    for i in issues:
        key = (i.line, i.type, i.message)
        if key not in seen:
            seen.add(key)
            out.append(i)
    return out


def list_quantities(text: str) -> List[dict]:
    out = []
    for ln, line in iter_content_lines(text):
        for q in find_quantities(line):
            if q.comparable:
                out.append({"line": ln, "raw": q.raw, "value": q.value, "kind": q.kind})
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Check numeric statements in Markdown (zh/en).")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--tol-pct", type=float, default=0.5, help="tolerance for rates, percentage points")
    ap.add_argument("--tol-rel", type=float, default=0.01, help="relative tolerance for amounts")
    ap.add_argument("--tol-sum", type=float, default=1.0, help="tolerance for percent sums")
    ap.add_argument("--tol-bp", type=float, default=2.0, help="tolerance for basis points")
    ap.add_argument("--normalize", action="store_true", help="also list all normalised quantities")
    ap.add_argument("--fail-on-error", action="store_true", help="exit 1 if any error-level issue")
    args = ap.parse_args(argv)
    cfg = Config(args.tol_pct, args.tol_rel, args.tol_sum, args.tol_bp)
    reports = []
    n_err = 0
    for path in args.files:
        text = read_text(path)
        rep = issues_report(path, validate_text(text, cfg))
        if args.normalize:
            rep["quantities"] = list_quantities(text)
        n_err += rep["counts"]["error"]
        reports.append(rep)
    dump_json(reports[0] if len(reports) == 1 else reports)
    return 1 if (args.fail_on_error and n_err) else 0


if __name__ == "__main__":
    sys.exit(main())
