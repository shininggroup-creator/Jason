"""Heuristic logic checks for Markdown reports (keyword based, NOT semantic).

Checks:
  * causal_without_evidence  causal claim (导致/造成/因为…所以/cause/leads to …) with no
                             evidence marker ([1], [^1], (Author, 2020), 来源/据/数据显示/http …)
                             in the same or neighbouring sentence
  * absolute_claim           absolute wording (必然/一定/所有/always/never …)
  * correlation_to_causation correlation wording followed by causal wording (same or next sentence)
  * new_number_in_conclusion a number in the conclusion section that never appears in the body

Limitations: keyword matching only; cannot judge whether evidence actually supports
the claim, misses implicit causality, and flags legitimate uses ("所有样本均…").

CLI: python3 -m tools.jib.logic_validator file.md
"""

import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import re
import sys
from typing import List, Tuple

from .common import (Issue, clip, dump_json, find_quantities, issues_report, iter_content_lines,
                     read_text, split_sentences)

CAUSAL_RE = re.compile(r"(导致|造成|引起|引发|致使|使得|促使|归因于|因为.{0,40}所以|由于.{0,40}(因此|导致|所以|使)|"
                       r"\bcaus(e|es|ed|ing)\b|\blead(s)? to\b|\bled to\b|\bresult(s|ed)? in\b|\bdue to\b|\bbecause\b|"
                       r"\bdriv(e|es|en|ing)\b(?! license))", re.I)
EVIDENCE_RE = re.compile(r"(\[\^?\d+\]|\[[A-Za-z][^\]]{0,40}\d{4}[^\]]*\]|[（(][^）)]{0,40}(19|20)\d{2}[a-z]?[）)]|"
                         r"来源|出处|(?<!数)据(?!说)|根据|研究(显示|表明|发现)|数据(显示|表明)|调查(显示|发现)|报告(显示|指出)|实验|"
                         r"统计|参见|见\s*SK-\d+|SK-\d+|https?://|\]\(|according to|source:|study|studies|survey|"
                         r"et al\.?|evidence|data show)", re.I)
ABSOLUTE_RE = re.compile(r"(必然|必定|一定|肯定|绝对|所有|全部都|全都|永远|从不|从来不|毫无疑问|毋庸置疑|百分之百|无一例外|"
                         r"\balways\b|\bnever\b|\bcertainly\b|\bundoubtedly\b|\bdefinitely\b|\bguarantee[sd]?\b|"
                         r"\bwithout exception\b|\beveryone\b|\bno one\b|\bimpossible\b|\ball of\b)", re.I)
HEDGE_NEAR = re.compile(r"(不一定|未必|不必然|并非所有|不是所有|not always|not all|never been shown)", re.I)
CORR_RE = re.compile(r"(相关|关联|正相关|负相关|同步|伴随|同时(上升|下降|出现)|correlat|associated with|association)", re.I)
THEREFORE_RE = re.compile(r"^\s*(因此|所以|可见|由此可见|这说明|说明|therefore|thus|hence|so\b)", re.I)
CONCL_HEAD_RE = re.compile(r"^\s*#{1,6}\s*.*(结论|总结|小结|结语|要点|摘要|Conclusion|Summary|Takeaways|TL;?DR)", re.I)
CONCL_START_RE = re.compile(r"^\s*(综上|总之|总而言之|结论[：:]|In conclusion|To conclude|In summary)", re.I)


def _sentences(text: str) -> List[Tuple[int, str]]:
    out = []
    for ln, line in iter_content_lines(text):
        if line.strip().startswith("#"):
            continue
        for s, _ in split_sentences(line):
            if s.strip():
                out.append((ln, s))
    return out


def check_causal_absolute(text: str) -> List[Issue]:
    issues: List[Issue] = []
    sents = _sentences(text)
    for i, (ln, s) in enumerate(sents):
        # neighbouring sentences on the same line (Markdown paragraph line) only
        neighbours = " ".join(x[1] for x in sents[max(0, i - 1): i + 2] if x[0] == ln)
        if CAUSAL_RE.search(s):
            if not EVIDENCE_RE.search(neighbours):
                issues.append(Issue(ln, "causal_without_evidence", "warning", clip(s),
                                    "因果断言（“%s”）附近没有证据或引用标记" % CAUSAL_RE.search(s).group(0)[:12],
                                    "补充数据来源/引用，或改为“可能与…有关”"))
            if CORR_RE.search(s):
                issues.append(Issue(ln, "correlation_to_causation", "warning", clip(s),
                                    "同一句同时出现相关与因果表述，可能把相关当因果",
                                    "说明排除混杂的依据（实验、自然实验、时序、机制），参见 SK-020"))
        elif i > 0 and CORR_RE.search(sents[i - 1][1]) and (THEREFORE_RE.search(s) and CAUSAL_RE.search(s) or
                                                             THEREFORE_RE.search(s) and re.search(r"(是.*原因|because|cause)", s, re.I)):
            issues.append(Issue(ln, "correlation_to_causation", "warning", clip(sents[i - 1][1] + s),
                                "前句为相关关系，本句据此得出因果结论", "补充因果识别依据"))
        m = ABSOLUTE_RE.search(s)
        if m and not HEDGE_NEAR.search(s):
            issues.append(Issue(ln, "absolute_claim", "info", clip(s),
                                "绝对化表述“%s”" % m.group(0), "核对是否真的无例外；否则改为“多数/通常/在…条件下”"))
    return issues


def split_conclusion(text: str) -> Tuple[List[Tuple[int, str]], List[Tuple[int, str]]]:
    """Return (body_lines, conclusion_lines)."""
    body, concl = [], []
    in_concl = False
    for ln, line in iter_content_lines(text):
        s = line.strip()
        if s.startswith("#"):
            in_concl = bool(CONCL_HEAD_RE.match(s))
            continue
        if CONCL_START_RE.match(s):
            concl.append((ln, line))
            continue
        (concl if in_concl else body).append((ln, line))
    return body, concl


def _num_keys(line: str):
    for q in find_quantities(line):
        if q.year_like or q.date_part:
            continue
        if q.kind == "num" and not q.scale and float(q.number).is_integer() and abs(q.number) <= 10:
            continue  # small counts like "3 点建议"
        yield q, (q.kind if q.kind != "num" else "num", round(q.value, 6))


def check_conclusion_numbers(text: str) -> List[Issue]:
    body, concl = split_conclusion(text)
    if not concl:
        return []
    known = set()
    for _, line in body:
        for _, key in _num_keys(line):
            known.add(key)
    issues = []
    for ln, line in concl:
        for q, key in _num_keys(line):
            alt = [key]
            if key[0] == "pct":
                alt.append(("pp", key[1]))
            elif key[0] == "pp":
                alt.append(("pct", key[1]))
            if not any(a in known for a in alt):
                issues.append(Issue(ln, "new_number_in_conclusion", "warning", clip(line),
                                    "结论中的数字 %s 未在正文出现" % q.raw, "在正文给出该数字的来源和计算过程，或删除"))
    return issues


def validate_text(text: str) -> List[Issue]:
    return check_causal_absolute(text) + check_conclusion_numbers(text)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="对 Markdown 文档做启发式逻辑检查。")
    ap.add_argument("files", nargs="+", help="要检查的文件（可多个）")
    args = ap.parse_args(argv)
    reps = [issues_report(p, validate_text(read_text(p))) for p in args.files]
    dump_json(reps[0] if len(reps) == 1 else reps)
    return 0


if __name__ == "__main__":
    sys.exit(main())
