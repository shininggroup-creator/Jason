"""Shared helpers: number parsing, sentence/paragraph splitting, issue output."""

import json
import re
import sys
from dataclasses import asdict, dataclass, field
from typing import Iterator, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Issues
# ---------------------------------------------------------------------------


@dataclass
class Issue:
    line: int
    type: str
    severity: str  # error | warning | info
    text: str
    message: str
    suggestion: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def dump_json(obj, stream=None) -> None:
    stream = stream or sys.stdout
    stream.write(json.dumps(obj, ensure_ascii=False, indent=2))
    stream.write("\n")


def read_text(path: str) -> str:
    with open(path, "r", encoding="utf-8-sig") as fh:
        return fh.read()


def issues_report(path: str, issues: List[Issue]) -> dict:
    counts = {"error": 0, "warning": 0, "info": 0}
    for it in issues:
        counts[it.severity] = counts.get(it.severity, 0) + 1
    return {
        "file": path,
        "counts": counts,
        "issues": [i.to_dict() for i in sorted(issues, key=lambda x: (x.line, x.type))],
    }


def clip(text: str, limit: int = 160) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

SCALE_WORDS = {
    "万亿": 1e12,
    "千万": 1e7,
    "百万": 1e6,
    "十万": 1e5,
    "亿": 1e8,
    "万": 1e4,
    "千": 1e3,
    "trillion": 1e12,
    "billion": 1e9,
    "million": 1e6,
    "thousand": 1e3,
    "tn": 1e12,
    "bn": 1e9,
    "mn": 1e6,
    "mm": 1e6,
    "t": 1e12,
    "b": 1e9,
    "m": 1e6,
    "k": 1e3,
}

_NUM = r"(?P<num>[-+−]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)"
_SCALE = (
    r"(?:\s?(?P<sw>万亿|千万|百万|十万|亿|万|千(?![米克瓦])|trillion|billion|million|thousand"
    r"|tn\b|bn\b|mn\b|mm\b)|(?P<sl>[kKMBT])(?![A-Za-z]))"
)
_PCT = (
    r"\s?(?P<pct>%|％|个百分点|百分点|percentage points?|percent(?:age)?\b|per cent|"
    r"pp(?![A-Za-z])|个基点|基点|bps?(?![A-Za-z]))"
)
QUANTITY_RE = re.compile(
    r"(?<![A-Za-z0-9_.\-/])" + _NUM + r"(?:" + _SCALE + r")?(?:" + _PCT + r")?"
)

CN_DIGITS = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
             "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "半": 0.5}


def parse_cn_small(text: str) -> Optional[float]:
    """Parse small Chinese numerals (0-99), e.g. '三', '十二', '二十'."""
    text = text.strip()
    if not text:
        return None
    if all(c in CN_DIGITS for c in text):
        if len(text) == 1:
            return float(CN_DIGITS[text])
        if text[0] == "十":
            return 10.0 + (CN_DIGITS[text[1]] if len(text) > 1 else 0)
        if len(text) == 2 and text[1] == "十":
            return CN_DIGITS[text[0]] * 10.0
        if len(text) == 3 and text[1] == "十":
            return CN_DIGITS[text[0]] * 10.0 + CN_DIGITS[text[2]]
    return None


def parse_number(text: str) -> float:
    return float(text.replace(",", "").replace("−", "-"))


@dataclass
class Quantity:
    raw: str
    number: float          # as written, before scale
    value: float           # after applying scale word
    kind: str              # num | pct | pp | bp
    scale: str = ""
    start: int = 0
    end: int = 0
    year_like: bool = False
    date_part: bool = False

    @property
    def comparable(self) -> bool:
        return not (self.year_like or self.date_part)


def _kind_of(pct: Optional[str]) -> str:
    if not pct:
        return "num"
    p = pct.lower()
    if p in ("%", "％") or p.startswith("percent") or p == "per cent":
        return "pct"
    if "基点" in p or p.startswith("bp"):
        return "bp"
    return "pp"


def find_quantities(text: str) -> List[Quantity]:
    out: List[Quantity] = []
    for m in QUANTITY_RE.finditer(text):
        num = parse_number(m.group("num"))
        sw = m.group("sw")
        sl = m.group("sl")
        scale = (sw or sl or "")
        mult = SCALE_WORDS.get(scale.lower(), 1.0) if scale else 1.0
        kind = _kind_of(m.group("pct"))
        raw = m.group(0).strip()
        q = Quantity(raw=raw, number=num, value=num * mult, kind=kind, scale=scale,
                     start=m.start(), end=m.end())
        after = text[m.end(): m.end() + 3]
        before = text[max(0, m.start() - 3): m.start()]
        is_int = re.fullmatch(r"[-+]?\d+", m.group("num")) is not None
        if kind == "num" and not scale and is_int and 1900 <= num <= 2100:
            q.year_like = True
        if kind == "num" and not scale:
            if re.match(r"\s?(年|月|日|号|季度|季|财年|点钟|时|分钟|秒|岁以下|周|期)", after):
                q.date_part = True
            if re.search(r"(Q|H|FY|第|SK-?|No\.|#)\s?$", before, re.I):
                q.date_part = True
            if re.match(r"\s?(st|nd|rd|th)\b", after):
                q.date_part = True
        out.append(q)
    return out


def normalize_quantity(text: str) -> Optional[float]:
    """'3.5亿' -> 350000000.0 ; '1.2 billion' -> 1.2e9 ; '5k' -> 5000.0."""
    qs = find_quantities(text)
    return qs[0].value if qs else None


def fmt_num(x: float) -> str:
    if abs(x - round(x)) < 1e-9:
        return str(int(round(x)))
    return ("%.2f" % x).rstrip("0").rstrip(".")


# ---------------------------------------------------------------------------
# Text structure
# ---------------------------------------------------------------------------

_SENT_SPLIT = re.compile(r"[。！？!?；;]|(?<=[^\d\s.])\.(?=\s|$)")


def split_sentences(line: str) -> List[Tuple[str, int]]:
    """Return [(sentence, start_offset)] for one line."""
    out = []
    start = 0
    for m in _SENT_SPLIT.finditer(line):
        seg = line[start: m.end()]
        if seg.strip():
            out.append((seg, start))
        start = m.end()
    if line[start:].strip():
        out.append((line[start:], start))
    return out


def iter_content_lines(text: str) -> Iterator[Tuple[int, str]]:
    """Yield (lineno, line) skipping fenced code blocks."""
    in_code = False
    for i, line in enumerate(text.splitlines(), 1):
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        yield i, line


def paragraphs(text: str) -> List[List[Tuple[int, str]]]:
    """Group content lines into paragraphs (blank lines and headings split)."""
    paras: List[List[Tuple[int, str]]] = []
    cur: List[Tuple[int, str]] = []
    for ln, line in iter_content_lines(text):
        s = line.strip()
        if not s or s.startswith("#"):
            if cur:
                paras.append(cur)
            cur = []
            if s.startswith("#"):
                paras.append([(ln, line)])
            continue
        cur.append((ln, line))
    if cur:
        paras.append(cur)
    return paras


def is_table_line(line: str) -> bool:
    s = line.strip()
    return s.startswith("|") and s.count("|") >= 2


def parse_table_row(line: str) -> List[str]:
    s = line.strip().strip("|")
    return [c.strip() for c in s.split("|")]


def is_table_sep(line: str) -> bool:
    return re.fullmatch(r"\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?", line.strip()) is not None


@dataclass
class Table:
    header: List[str]
    rows: List[Tuple[int, List[str]]] = field(default_factory=list)
    header_line: int = 0


def find_tables(text: str) -> List[Table]:
    tables: List[Table] = []
    lines = list(iter_content_lines(text))
    i = 0
    while i < len(lines):
        ln, line = lines[i]
        if is_table_line(line) and i + 1 < len(lines) and is_table_sep(lines[i + 1][1]):
            t = Table(header=parse_table_row(line), header_line=ln)
            j = i + 2
            while j < len(lines) and is_table_line(lines[j][1]):
                t.rows.append((lines[j][0], parse_table_row(lines[j][1])))
                j += 1
            tables.append(t)
            i = j
        else:
            i += 1
    return tables


def has_cjk(text: str) -> bool:
    return re.search(r"[一-鿿]", text) is not None


def has_latin(text: str) -> bool:
    return re.search(r"[A-Za-z]{2,}", text) is not None
