"""Unified skill-card schema for old (Phase 1) and new (V2) formats.

Two independent id series are recognised and never mixed:
  * ``SK``      e.g. ``SK-045``      (main JIB library)
  * ``SK-JHS``  e.g. ``SK-JHS-012``  (姜胡说 knowledge base)

Old format (docs/jib/codex-handoff.md §5)::

    【技能卡 SK-0xx】中文名 | English          (title; may live outside the body)
    英文名：...｜英文检索词：a; b; c; d; e
    类型：...｜来源：...｜提炼：...｜核对状态：...｜可信度：...
    【什么时候用】【步骤 / 执行方法】【预期输出】【常见错误】【边界】【相关技能卡】【自测题】

New format (V2, see tools/jib/card_validator.py)::

    SK-xxx｜中文名｜English
    领域：...｜证据等级：B｜审核：...｜版本：v2.0
    检索关键词：...
    【核心原理】...【反例与失败条件】【适用边界】【原始来源】【相关技能卡】...

Rules:
  * every field missing from the card is the string ``"unknown"`` (lists: ``[]`` only for
    ``related`` / ``sources`` when nothing is found is still reported as ``"unknown"``);
  * evidence grade is copied verbatim, never inferred (old-format 可信度 is NOT a grade);
  * review_status / test_status are copied verbatim; only ``promote()`` with an external
    evidence record can raise them.

CLI: python3 -m tools.jib.core.card_schema card.md [--title "..."]
"""

import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import copy
import datetime as _dt
import re
import sys
from typing import Dict, List, Optional, Tuple

from ..card_validator import split_sections
from ..common import dump_json, read_text

UNKNOWN = "unknown"
FIELDS = ["skill_id", "name_zh", "name_en", "domain", "sources", "evidence_grade",
          "source_check_status", "review_status", "test_status", "applicability",
          "failure_conditions", "common_misuse", "related", "version", "review_date",
          "format", "parse_warnings"]

# ---------------------------------------------------------------------------
# Skill ids: two series, kept separate
# ---------------------------------------------------------------------------

_DASH = r"[-－_–—]"
SKILL_ID_RE = re.compile(
    r"(?<![A-Za-z0-9])SK\s?" + _DASH + r"?\s?(?:(?P<jhs>JHS)\s?" + _DASH + r"?\s?)?(?P<num>\d{1,4})(?!\d)",
    re.I)
SERIES = ("SK", "SK-JHS")


def canon_id(series: str, num: int) -> str:
    return "%s-%03d" % (series, num)


def extract_ids(text: str) -> List[Tuple[str, int, str]]:
    """Return [(series, number, canonical_id)] in order of appearance."""
    out = []
    for m in SKILL_ID_RE.finditer(text or ""):
        series = "SK-JHS" if m.group("jhs") else "SK"
        n = int(m.group("num"))
        out.append((series, n, canon_id(series, n)))
    return out


def parse_skill_id(text: str) -> Optional[str]:
    ids = extract_ids(text)
    return ids[0][2] if ids else None


def split_id(skill_id: str) -> Optional[Tuple[str, int]]:
    ids = extract_ids(skill_id)
    return (ids[0][0], ids[0][1]) if ids else None


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

_ID = r"(SK\s?" + _DASH + r"?\s?(?:JHS\s?" + _DASH + r"?\s?)?\d{1,4})"
SEP = r"\s*[｜|]\s*"
NEW_LINE1 = re.compile(r"^\s*" + _ID + SEP + r"([^｜|]+?)" + SEP + r"([^｜|]+?)\s*$", re.I)
OLD_TITLE = re.compile(r"^\s*【技能卡\s*" + _ID + r"】\s*([^|｜]+?)\s*[|｜]\s*(.+?)\s*$", re.I)
URL_RE = re.compile(r"https?://[^\s)）】>，,；;]+")
KV_RE = re.compile(r"^\s*([^：:｜|]{1,12})\s*[：:]\s*(.*?)\s*$")


def _kv_line(line: str) -> Dict[str, str]:
    out = {}
    for part in re.split(r"[｜|]", line):
        m = KV_RE.match(part)
        if m:
            out[m.group(1).strip()] = m.group(2).strip()
    return out


def _first(d: Dict[str, str], *keys) -> str:
    for k in keys:
        v = d.get(k)
        if v:
            return v
    return UNKNOWN


def _section(sections: Dict[str, str], *names) -> str:
    for n in names:
        v = sections.get(n)
        if v and v.strip():
            return v.strip()
    return UNKNOWN


def _related(sections: Dict[str, str], own: Optional[str]):
    body = sections.get("相关技能卡")
    if not body or not body.strip():
        return UNKNOWN
    ids = []
    for _, _, cid in extract_ids(body):
        if cid != own and cid not in ids:
            ids.append(cid)
    return ids or UNKNOWN


def detect_format(content: str, title: str = "") -> str:
    lines = [l for l in (content or "").splitlines() if l.strip()]
    first = lines[0] if lines else ""
    if NEW_LINE1.match(first):
        return "new"
    # Old-format signals win over section names: some old cards also contain 【核心原理】.
    if OLD_TITLE.match(first) or OLD_TITLE.match(title or "") or \
            re.search(r"^\s*英文名\s*[：:]", content or "", re.M) or \
            re.search(r"【步骤\s*/\s*执行方法】", content or ""):
        return "old"
    if "【核心原理】" in (content or ""):
        return "new"
    return UNKNOWN


def _blank_card(fmt: str) -> dict:
    card = {f: UNKNOWN for f in FIELDS}
    card["format"] = fmt
    card["parse_warnings"] = []
    return card


def _parse_new(content: str) -> dict:
    card = _blank_card("new")
    w = card["parse_warnings"]
    lines = [l for l in content.splitlines() if l.strip()]
    m = NEW_LINE1.match(lines[0]) if lines else None
    if m:
        card["skill_id"] = parse_skill_id(m.group(1)) or UNKNOWN
        card["name_zh"], card["name_en"] = m.group(2).strip(), m.group(3).strip()
    else:
        w.append("line1_unparsed")
        card["skill_id"] = parse_skill_id(lines[0]) if lines else None
        card["skill_id"] = card["skill_id"] or UNKNOWN
    meta = _kv_line(lines[1]) if len(lines) > 1 else {}
    if not meta:
        w.append("line2_unparsed")
    card["domain"] = _first(meta, "领域")
    card["evidence_grade"] = _first(meta, "证据等级")
    card["review_status"] = _first(meta, "审核", "审核状态")
    card["version"] = _first(meta, "版本")
    card["source_check_status"] = _first(meta, "原文核对", "核对状态", "原文核对状态")
    card["test_status"] = _first(meta, "测试", "测试状态")
    card["review_date"] = _first(meta, "审核日期", "二审日期")
    secs = split_sections(content)
    src = secs.get("原始来源", "").strip()
    card["sources"] = (URL_RE.findall(src) or [src]) if src else UNKNOWN
    card["applicability"] = _section(secs, "适用边界", "什么时候用")
    card["failure_conditions"] = _section(secs, "反例与失败条件")
    card["common_misuse"] = _section(secs, "常见错误", "常见误用")
    card["related"] = _related(secs, card["skill_id"])
    card["when_to_use"] = _section(secs, "什么时候用")
    kw = lines[2] if len(lines) > 2 else ""
    km = re.match(r"^\s*检索关键词\s*[：:]\s*(.*)$", kw)
    card["keywords"] = [k.strip() for k in re.split(r"[;；,，、]", km.group(1)) if k.strip()] if km else UNKNOWN
    return card


def _parse_old(content: str, title: str) -> dict:
    card = _blank_card("old")
    w = card["parse_warnings"]
    lines = [l for l in content.splitlines() if l.strip()]
    t = title or (lines[0] if lines and lines[0].lstrip().startswith("【技能卡") else "")
    m = OLD_TITLE.match(t) if t else None
    if m:
        card["skill_id"] = parse_skill_id(m.group(1)) or UNKNOWN
        card["name_zh"], card["name_en"] = m.group(2).strip(), m.group(3).strip()
    else:
        w.append("title_missing" if not t else "title_unparsed")
        card["skill_id"] = parse_skill_id(t) or UNKNOWN
    en = next((l for l in lines if re.match(r"^\s*英文名\s*[：:]", l)), "")
    enkv = _kv_line(en)
    if card["name_en"] == UNKNOWN and enkv.get("英文名"):
        card["name_en"] = enkv["英文名"]
    kws = enkv.get("英文检索词")
    card["keywords"] = [k.strip() for k in re.split(r"[;；,，、]", kws) if k.strip()] if kws else UNKNOWN
    meta_line = next((l for l in lines if re.match(r"^\s*类型\s*[：:]", l)), "")
    meta = _kv_line(meta_line)
    if not meta:
        w.append("meta_line_missing")
    card["sources"] = [meta["来源"]] if meta.get("来源") else UNKNOWN
    card["source_check_status"] = _first(meta, "核对状态")
    card["credibility"] = _first(meta, "可信度")  # NOT an evidence grade
    card["extractor"] = _first(meta, "提炼")
    card["card_type"] = _first(meta, "类型")
    card["evidence_grade"] = _first(meta, "证据等级")
    card["review_status"] = _first(meta, "审核", "审核状态")
    card["test_status"] = _first(meta, "测试", "测试状态")
    card["version"] = _first(meta, "版本")
    card["review_date"] = _first(meta, "审核日期", "二审日期")
    card["domain"] = _first(meta, "领域")
    secs = split_sections(content)
    card["applicability"] = _section(secs, "什么时候用")
    card["failure_conditions"] = _section(secs, "边界")
    card["common_misuse"] = _section(secs, "常见错误")
    card["related"] = _related(secs, card["skill_id"])
    return card


def parse_card(content: str, title: str = "") -> dict:
    """Parse one card. ``format`` is 'old', 'new' or 'unknown' (not a skill card)."""
    fmt = detect_format(content, title)
    if fmt == "new":
        card = _parse_new(content)
    elif fmt == "old":
        card = _parse_old(content, title)
    else:
        card = _blank_card(UNKNOWN)
        card["parse_warnings"].append("not_a_skill_card")
        return card
    if card["skill_id"] != UNKNOWN:
        card["id_series"] = split_id(card["skill_id"])[0]
    else:
        card["id_series"] = UNKNOWN
        card["parse_warnings"].append("skill_id_missing")
    card["promotions"] = []
    return card


def is_card(card: dict) -> bool:
    return card.get("format") in ("old", "new")


# ---------------------------------------------------------------------------
# Guarded status promotion
# ---------------------------------------------------------------------------

TEST_LEVELS = {"unknown": -1, "untested": 0, "未测试": 0,
               "retrieval_passed": 1, "检索测试通过": 1,
               "capability_passed": 2, "能力测试通过": 2}
REVIEW_TARGETS = {"same_source_reviewed": 1, "second_reviewed": 2, "deployed": 3}
SAME_SOURCE_REVIEWERS = {"claude"}  # same-source review never counts as second review


class PromotionError(ValueError):
    pass


def _norm_test(status: str) -> int:
    return TEST_LEVELS.get((status or "").strip(), -1)


def _check_evidence(evidence) -> dict:
    if not isinstance(evidence, dict):
        raise PromotionError("缺少外部证据记录")
    reviewer = str(evidence.get("reviewer") or "").strip()
    date = str(evidence.get("date") or "").strip()
    if not reviewer:
        raise PromotionError("证据记录缺少二审方（reviewer）")
    if not date:
        raise PromotionError("证据记录缺少日期（date）")
    try:
        d = _dt.date.fromisoformat(date)
    except ValueError:
        raise PromotionError("证据日期格式应为 YYYY-MM-DD")
    if d > _dt.date.today():
        raise PromotionError("证据日期晚于今天")
    if evidence.get("same_source"):
        raise PromotionError("同源复核不能作为升级证据")
    return {"reviewer": reviewer, "date": date, "record_ref": str(evidence.get("record_ref") or ""),
            "note": str(evidence.get("note") or "")}


def promote(card: dict, field: str, target: str, evidence: dict) -> dict:
    """Return a NEW card with ``field`` raised to ``target``; the input is not modified.

    field: 'review_status' (targets: same_source_reviewed / second_reviewed / deployed)
           or 'test_status' (targets: retrieval_passed / capability_passed).
    evidence: {"reviewer", "date" (YYYY-MM-DD), optional "record_ref", "note"}.
    Raises PromotionError when evidence is missing/invalid, the target is not higher than
    the current status, or a same-source reviewer is used for an independent level.
    """
    from .config import normalize_review, review_rank
    ev = _check_evidence(evidence)
    if field == "review_status":
        if target not in REVIEW_TARGETS:
            raise PromotionError("review_status 目标无效")
        cur = review_rank(card.get("review_status"))
        if REVIEW_TARGETS[target] <= cur:
            raise PromotionError("目标等级不高于当前等级，拒绝")
        if REVIEW_TARGETS[target] >= 2:
            rv = ev["reviewer"].lower()
            author = str(card.get("extractor") or "").lower()
            if rv in SAME_SOURCE_REVIEWERS or (author not in ("", UNKNOWN) and rv == author):
                raise PromotionError("二审方不能与写卡方同源")
        if target == "deployed" and normalize_review(card.get("review_status")) != "second_reviewed":
            raise PromotionError("部署前必须先完成二审")
    elif field == "test_status":
        if target not in ("retrieval_passed", "capability_passed"):
            raise PromotionError("test_status 目标无效")
        if TEST_LEVELS[target] <= _norm_test(card.get("test_status")):
            raise PromotionError("目标状态不高于当前状态，拒绝")
    else:
        raise PromotionError("只能升级 review_status 或 test_status")
    new = copy.deepcopy(card)
    new.setdefault("promotions", []).append(
        dict(ev, field=field, previous=card.get(field, UNKNOWN), target=target))
    new[field] = target
    return new


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="把技能卡解析成统一结构。")
    ap.add_argument("files", nargs="+", help="要检查的文件（可多个）")
    ap.add_argument("--title", default="", help="标题")
    args = ap.parse_args(argv)
    out = [dict(parse_card(read_text(p), args.title), file=p) for p in args.files]
    dump_json(out[0] if len(out) == 1 else out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
