"""Date and period checks for Markdown reports.

Checks:
  * after_cutoff          a date later than the information cut-off (--cutoff YYYY-MM-DD);
                          forecasts ("预计/forecast/到 2030 年") are reported as info
  * fiscal_calendar_mix   fiscal-year (FY/财年) and calendar-year references in one paragraph
  * fy_undefined          FY used but its definition (e.g. 澳洲财年 7月1日–6月30日) never stated
  * period_mix            a quarter figure compared with an annual figure in one sentence
  * yoy_missing_base      同比/环比/YoY without any base period in the sentence

CLI: python3 -m tools.jib.date_validator file.md --cutoff 2026-12-07
"""

import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import calendar
import datetime as dt
import re
import sys
from dataclasses import dataclass
from typing import List, Optional

from .common import Issue, clip, dump_json, issues_report, iter_content_lines, paragraphs, read_text, split_sentences

MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})
MON_RE = r"(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?"
CN_Q = {"一": 1, "二": 2, "三": 3, "四": 4, "1": 1, "2": 2, "3": 3, "4": 4}


@dataclass
class DateRef:
    raw: str
    start: dt.date    # earliest day the reference can mean
    end: dt.date      # latest day
    kind: str         # day | month | year | quarter | half | fiscal_year
    pos: int = 0


def _month_end(y: int, m: int) -> dt.date:
    return dt.date(y, m, calendar.monthrange(y, m)[1])


def _safe_date(y, m, d) -> Optional[dt.date]:
    try:
        return dt.date(y, m, d)
    except ValueError:
        return None


def fiscal_year_range(fy_end_year: int, start_month: int = 7) -> (dt.date, dt.date):
    """Australian FY2026 = 2025-07-01 .. 2026-06-30 (start_month=7)."""
    if start_month == 1:
        return dt.date(fy_end_year, 1, 1), dt.date(fy_end_year, 12, 31)
    return dt.date(fy_end_year - 1, start_month, 1), _month_end(fy_end_year, start_month - 1)


def _mon(s: str) -> int:
    return MONTHS[s.lower().rstrip(".")[:3]]


def _y(s: str) -> int:
    y = int(s)
    return y + 2000 if y < 100 else y


PATTERNS = [
    # 2026-12-07 / 2026/12/07 / 2026.12.07
    ("day", re.compile(r"(?<!\d)((?:19|20)\d{2})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)")),
    ("day_cn", re.compile(r"((?:19|20)\d{2})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]")),
    ("day_en1", re.compile(MON_RE + r"\s+(\d{1,2}),?\s+((?:19|20)\d{2})", re.I)),
    ("day_en2", re.compile(r"(?<!\d)(\d{1,2})\s+" + MON_RE + r"\s+((?:19|20)\d{2})", re.I)),
    ("fy_range", re.compile(r"(?:FY\s?|财年\s?)?((?:19|20)\d{2})\s?[-–/]\s?((?:19|20)?\d{2})\s?(?:财年|财政年度|FY)|FY\s?((?:19|20)\d{2})\s?[-–/]\s?(\d{2,4})", re.I)),
    ("fy", re.compile(r"\bFY\s?'?((?:19|20)?\d{2})(?!\d)|((?:19|20)\d{2})\s?(?:财年|财政年度|会计年度)", re.I)),
    ("quarter", re.compile(r"(?<![A-Za-z])Q([1-4])\s?[ /-]?\s?((?:19|20)\d{2})|((?:19|20)\d{2})\s?[ -]?Q([1-4])(?!\d)|((?:19|20)\d{2})\s*年\s*第?\s*([一二三四1-4])\s*季度?", re.I)),
    ("half", re.compile(r"(?<![A-Za-z])H([12])\s?((?:19|20)\d{2})|((?:19|20)\d{2})\s?H([12])(?!\d)|((?:19|20)\d{2})\s*年\s*(上|下)半年")),
    ("month_cn", re.compile(r"((?:19|20)\d{2})\s*年\s*(\d{1,2})\s*月(?!\s*\d{1,2}\s*[日号])")),
    ("month_en", re.compile(MON_RE + r"\s+((?:19|20)\d{2})", re.I)),
    ("year", re.compile(r"(?<![\d\-/.A-Za-z])((?:19|20)\d{2})(?![\d\-/.])(?:\s*年(?!\s*\d{1,2}\s*月)|(?=\s|[，,。.;；)）]|$))")),
]


def extract_dates(text: str, fy_start_month: int = 7) -> List[DateRef]:
    refs: List[DateRef] = []
    taken: List[range] = []

    def free(a, b):
        return all(b <= r.start or a >= r.stop for r in taken)

    for kind, rx in PATTERNS:
        for m in rx.finditer(text):
            if not free(m.start(), m.end()):
                continue
            g = m.groups()
            ref = None
            try:
                if kind == "day":
                    d = _safe_date(int(g[0]), int(g[1]), int(g[2]))
                    ref = d and DateRef(m.group(0), d, d, "day")
                elif kind == "day_cn":
                    d = _safe_date(int(g[0]), int(g[1]), int(g[2]))
                    ref = d and DateRef(m.group(0), d, d, "day")
                elif kind == "day_en1":
                    d = _safe_date(int(g[2]), _mon(g[0]), int(g[1]))
                    ref = d and DateRef(m.group(0), d, d, "day")
                elif kind == "day_en2":
                    d = _safe_date(int(g[2]), _mon(g[1]), int(g[0]))
                    ref = d and DateRef(m.group(0), d, d, "day")
                elif kind == "fy_range":
                    y1, y2s = (g[0], g[1]) if g[0] else (g[2], g[3])
                    y2 = int(y1[:2] + y2s) if len(y2s) == 2 else int(y2s)
                    s, e = fiscal_year_range(y2, fy_start_month)
                    ref = DateRef(m.group(0), s, e, "fiscal_year")
                elif kind == "fy":
                    y = _y(g[0] or g[1])
                    s, e = fiscal_year_range(y, fy_start_month)
                    ref = DateRef(m.group(0), s, e, "fiscal_year")
                elif kind == "quarter":
                    if g[0]:
                        q, y = int(g[0]), int(g[1])
                    elif g[2]:
                        y, q = int(g[2]), int(g[3])
                    else:
                        y, q = int(g[4]), CN_Q[g[5]]
                    ref = DateRef(m.group(0), dt.date(y, 3 * q - 2, 1), _month_end(y, 3 * q), "quarter")
                elif kind == "half":
                    if g[0]:
                        h, y = int(g[0]), int(g[1])
                    elif g[2]:
                        y, h = int(g[2]), int(g[3])
                    else:
                        y, h = int(g[4]), (1 if g[5] == "上" else 2)
                    ref = DateRef(m.group(0), dt.date(y, 6 * h - 5, 1), _month_end(y, 6 * h), "half")
                elif kind == "month_cn":
                    y, mo = int(g[0]), int(g[1])
                    if 1 <= mo <= 12:
                        ref = DateRef(m.group(0), dt.date(y, mo, 1), _month_end(y, mo), "month")
                elif kind == "month_en":
                    mo = _mon(g[0])
                    y = int(g[1])
                    ref = DateRef(m.group(0), dt.date(y, mo, 1), _month_end(y, mo), "month")
                elif kind == "year":
                    y = int(g[0])
                    ref = DateRef(m.group(0).strip(), dt.date(y, 1, 1), dt.date(y, 12, 31), "year")
            except (KeyError, ValueError, TypeError):
                ref = None
            if ref:
                ref.pos = m.start()
                refs.append(ref)
                taken.append(range(m.start(), m.end()))
    refs.sort(key=lambda r: r.pos)
    return refs


FORECAST_RE = re.compile(r"(预计|预测|预期|将|计划|目标|有望|展望|到\s*$|至\s*$|截至\s*$|by\s*$|forecast|projected|expected|estimate|plan|target|outlook|will)", re.I)
FY_RE = re.compile(r"(\bFY\s?'?\d{2,4}|财年|财政年度|会计年度|fiscal year)", re.I)
FY_DEF_RE = re.compile(r"(7\s*月\s*1?\s*日?\s*[至到\-–~]\s*(次年)?\s*6\s*月|6\s*月\s*30\s*日|July\s*1?\s*(to|-|–)\s*June|ending\s+(30\s+)?June|year ended 30 June|7–6\s*月|7-6\s*月|澳洲财年|澳大利亚财年|自然年|日历年|calendar year|ending\s+\w+\s+\d{1,2})", re.I)
QUARTER_RE = re.compile(r"(?<![A-Za-z])Q[1-4](?!\d)|季度|单季|quarter(ly)?", re.I)
ANNUAL_RE = re.compile(r"全年|年度|整年|年均|annual(ly)?|full[- ]year|\bFY|财年", re.I)
COMPARE_RE = re.compile(r"(比|较|相比|对比|vs\.?|versus|compared|同比|环比|高于|低于|超过|不及|占)", re.I)
YOY_RE = re.compile(r"(同比|环比|year[- ]on[- ]year|year[- ]over[- ]year|\bYoY\b|\by/y\b|\bQoQ\b|month[- ]on[- ]month|\bMoM\b)", re.I)
BASE_RE = re.compile(r"(去年同期|上年同期|上年|去年|前一年|上一年|上季度|上一季度|上月|上个月|基期|相比|较|比\s*\S{0,8}(年|季|月)|"
                     r"last year|prior year|previous year|a year (ago|earlier)|prior quarter|previous quarter|same period|"
                     r"vs\.?\s|versus|compared (with|to))", re.I)


def check_text(text: str, cutoff: Optional[dt.date] = None, fy_start_month: int = 7) -> List[Issue]:
    issues: List[Issue] = []
    for ln, line in iter_content_lines(text):
        for sent, _ in split_sentences(line):
            refs = extract_dates(sent, fy_start_month)
            if cutoff:
                for r in refs:
                    if r.start > cutoff:
                        before = sent[max(0, r.pos - 12):r.pos]
                        forecast = FORECAST_RE.search(before) or re.search(r"(预计|预测|forecast|projected|expected|will)", sent, re.I)
                        issues.append(Issue(ln, "after_cutoff", "info" if forecast else "warning", clip(sent),
                                            "日期 %s（最早 %s）晚于信息截止日 %s%s" % (
                                                r.raw, r.start.isoformat(), cutoff.isoformat(),
                                                "，看起来是预测" if forecast else ""),
                                            "确认是否为预测；若是事实陈述，请核对日期或来源"))
            if YOY_RE.search(sent):
                if not refs and not BASE_RE.search(sent):
                    issues.append(Issue(ln, "yoy_missing_base", "warning", clip(sent),
                                        "出现“同比/环比”但未写明报告期或基期", "写明“2026 年 Q3 同比（对比 2025 年 Q3）”"))
            if QUARTER_RE.search(sent) and ANNUAL_RE.search(sent) and COMPARE_RE.search(sent):
                issues.append(Issue(ln, "period_mix", "warning", clip(sent),
                                    "同一句中季度数据与年度数据并列比较", "确认口径一致（季度 vs 季度，年度 vs 年度），或年化后再比较"))
    # paragraph-level fiscal / calendar mix
    fy_seen = False
    for para in paragraphs(text):
        ptext = " ".join(l for _, l in para)
        refs = extract_dates(ptext, fy_start_month)
        has_fy = bool(FY_RE.search(ptext))
        fy_seen = fy_seen or has_fy
        has_cal = any(r.kind in ("year", "day", "month", "quarter", "half") for r in refs)
        if has_fy and has_cal and not FY_DEF_RE.search(ptext):
            issues.append(Issue(para[0][0], "fiscal_calendar_mix", "warning", clip(ptext),
                                "同一段落同时出现财年与日历年/季度表述",
                                "注明口径：澳洲财年 FY2026 = 2025-07-01 至 2026-06-30；中国/美国多为日历年"))
    if fy_seen and not FY_DEF_RE.search(text):
        first = next((ln for ln, l in iter_content_lines(text) if FY_RE.search(l)), 1)
        issues.append(Issue(first, "fy_undefined", "info", "",
                            "文中使用财年（FY/财年）但未说明起止月份",
                            "例如“本文 FY 指澳洲财年（7 月 1 日至次年 6 月 30 日）”"))
    return issues


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="检查 Markdown 文档中的日期和期间。")
    ap.add_argument("files", nargs="+", help="要检查的文件（可多个）")
    ap.add_argument("--cutoff", help="信息截止日期，格式 YYYY-MM-DD")
    ap.add_argument("--fy-start-month", type=int, default=7, help="财年起始月份（澳洲=7，美国政府=10，中国=1）")
    ap.add_argument("--list-dates", action="store_true", help="同时列出提取到的所有日期")
    args = ap.parse_args(argv)
    cutoff = dt.date.fromisoformat(args.cutoff) if args.cutoff else None
    reps = []
    for p in args.files:
        text = read_text(p)
        rep = issues_report(p, check_text(text, cutoff, args.fy_start_month))
        if args.list_dates:
            rep["dates"] = [{"line": ln, "raw": r.raw, "kind": r.kind, "start": r.start.isoformat(), "end": r.end.isoformat()}
                            for ln, line in iter_content_lines(text) for r in extract_dates(line, args.fy_start_month)]
        reps.append(rep)
    dump_json(reps[0] if len(reps) == 1 else reps)
    return 0


if __name__ == "__main__":
    sys.exit(main())
