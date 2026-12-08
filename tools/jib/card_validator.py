"""Skill-card format validator (Phase 2 V2 template + Phase 1 legacy template).

V2 template (auto-detected when line 1 is ``SK-xxx｜中文名｜English Name`` or 【核心原理】 exists):
  line 1  SK-xxx｜中文名｜English Name
  line 2  contains 领域 / 证据等级 / 审核 / 版本
  line 3  检索关键词：... (must contain both Chinese and English keywords)
  required sections: see V2_REQUIRED; 【执行步骤】 >= 5 numbered steps;
  【原始来源】 >= 1 URL; domain S11/S12 or a 【公式与参数】 section requires 【可执行计算示例】.

Legacy (Phase 1, docs/jib/codex-handoff.md §5):
  title  【技能卡 SK-0xx】中文名 | English name   (title may be supplied separately)
  line   英文名：...｜英文检索词：kw1; kw2; ... (>= 5)
  line   类型：...｜来源：...｜提炼：...｜核对状态：...｜可信度：...
  sections per V1_REQUIRED; 【步骤 / 执行方法】 needs numbered steps; 【自测题】 needs 参考答案.

Every SK number referenced must exist in the known-id set (``--ids`` file; any file
containing SK-xxx tokens works, e.g. docs/jib/skill-card-index.md).

CLI: python3 -m tools.jib.card_validator card.md [card2.md ...] [--ids ids.txt] [--title "..."]
"""

import argparse
import re
import sys
from typing import Dict, Iterable, List, Optional, Set

from .common import dump_json, has_cjk, has_latin, read_text

SK_RE = re.compile(r"(?<![A-Za-z])SK\s?[-－_–—]?\s?(\d{1,4})(?!\d)", re.I)
SEP = r"\s*[｜|]\s*"
V2_LINE1 = re.compile(r"^\s*(SK-\d{3,4})" + SEP + r"([^｜|]+?)" + SEP + r"([^｜|]+?)\s*$")
V1_TITLE = re.compile(r"^\s*【技能卡\s*(SK-\d{2,4})】\s*([^|｜]+?)\s*[|｜]\s*(.+?)\s*$")
HEADER_RE = re.compile(r"^\s*(?:#{1,6}\s*)?【([^】]{1,30})】(.*)$")
URL_RE = re.compile(r"https?://[^\s)）】>]+")
STEP_RE = re.compile(r"^\s*(?:[-*]\s*)?(?:(\d{1,2})\s*[.、)）:：]|[（(](\d{1,2})[)）]|第\s*([一二三四五六七八九十\d]{1,3})\s*步|Step\s*(\d{1,2})\b|([①②③④⑤⑥⑦⑧⑨⑩⑪⑫]))", re.I)

V2_REQUIRED = ["核心原理", "什么时候用", "必要输入", "执行步骤", "预期输出", "实际案例",
               "反例与失败条件", "适用边界", "验证方法", "原始来源", "相关技能卡", "自测题"]
V2_LINE2_FIELDS = ["领域", "证据等级", "审核", "版本"]
V2_CALC_DOMAINS = {"S11", "S12"}

V1_REQUIRED = ["什么时候用", "步骤/执行方法", "预期输出", "常见错误", "边界", "相关技能卡", "自测题"]
V1_OPTIONAL = ["需要的输入", "典型案例"]
V1_LINE2_FIELDS = ["类型", "来源", "提炼", "核对状态", "可信度"]


def canon_sk(num: str) -> str:
    return "SK-%03d" % int(num)


def parse_sk_ids(text: str) -> List[str]:
    return [canon_sk(m.group(1)) for m in SK_RE.finditer(text)]


def load_ids(path: str) -> Set[str]:
    return set(parse_sk_ids(read_text(path)))


def _norm_header(name: str) -> str:
    return re.sub(r"\s+", "", name).replace("／", "/")


def split_sections(text: str) -> Dict[str, str]:
    sections: Dict[str, List[str]] = {}
    cur: Optional[str] = None
    for line in text.splitlines():
        m = HEADER_RE.match(line)
        if m and not line.strip().startswith("【技能卡"):
            cur = _norm_header(m.group(1))
            sections.setdefault(cur, [])
            if m.group(2).strip():
                sections[cur].append(m.group(2).strip())
            continue
        if cur is not None:
            sections[cur].append(line)
    return {k: "\n".join(v).strip() for k, v in sections.items()}


INLINE_STEP_RE = re.compile(r"(?:^|[\s；;。，,？?！!：:])(\d{1,2})[.、．)）]\s*(?=\S)")


def count_steps(body: str) -> int:
    nums = set()
    n = 0
    for line in body.splitlines():
        m = STEP_RE.match(line)
        if m:
            n += 1
            key = next(g for g in m.groups() if g)
            nums.add(key)
    line_count = min(n, len(nums)) if nums else 0
    # Fallback: steps written inline on one line ("1. ... 2. ... 3. ...").
    # Count the longest consecutive run 1..k of inline step markers.
    inline = set(int(x) for x in INLINE_STEP_RE.findall(body))
    k = 0
    while (k + 1) in inline:
        k += 1
    return max(line_count, k)


def detect_template(text: str, title: str = "") -> str:
    lines = [l for l in text.splitlines() if l.strip()]
    first = lines[0] if lines else ""
    if V2_LINE1.match(first):
        return "v2"
    # v1 signals win over section names: some v1 cards also contain 【核心原理】.
    if V1_TITLE.match(first) or V1_TITLE.match(title or "") or re.search(r"^\s*英文名[：:]", text, re.M) \
            or "【步骤 / 执行方法】" in text or "【步骤/执行方法】" in text:
        return "v1"
    if "【核心原理】" in text:
        return "v2"
    return "unknown"


def _alias_v1_steps(sections: Dict[str, str]) -> Dict[str, str]:
    """Early v1 cards title the steps section 【步骤】, 【步骤（…）】 or 【执行步骤】; treat these as 【步骤 / 执行方法】."""
    if "步骤/执行方法" in sections:
        return sections
    for k in sections:
        if k in ("步骤", "执行步骤") or re.match(r"^步骤[（(]", k):
            out = dict(sections)
            out["步骤/执行方法"] = sections[k]
            return out
    return sections


class _Result:
    def __init__(self, card_id: Optional[str], template: str):
        self.card_id = card_id
        self.template = template
        self.errors: List[dict] = []
        self.warnings: List[dict] = []

    def err(self, code: str, msg: str):
        self.errors.append({"code": code, "message": msg})

    def warn(self, code: str, msg: str):
        self.warnings.append({"code": code, "message": msg})

    def to_dict(self) -> dict:
        return {"id": self.card_id, "template": self.template, "ok": not self.errors,
                "errors": self.errors, "warnings": self.warnings}


def _check_refs(res: _Result, text: str, known: Optional[Set[str]]):
    if known is None:
        return
    own = res.card_id
    missing = sorted({i for i in parse_sk_ids(text) if i != own and i not in known})
    for i in missing:
        res.err("unknown_ref", "引用的 %s 不在已知编号集合中" % i)


def _check_sections_nonempty(res: _Result, sections: Dict[str, str], names: Iterable[str]):
    for name in names:
        if name in sections and not sections[name].strip():
            res.err("empty_section", "【%s】内容为空" % name)


def validate_v2(text: str, known: Optional[Set[str]] = None) -> _Result:
    lines = [l for l in text.splitlines() if l.strip()]
    m = V2_LINE1.match(lines[0]) if lines else None
    res = _Result(m.group(1) if m else (parse_sk_ids(lines[0])[:1] or [None])[0] if lines else None, "v2")
    if not m:
        res.err("line1_format", "第一行应为 `SK-xxx｜中文名｜English Name`")
    else:
        if not has_cjk(m.group(2)):
            res.err("line1_cn_name", "第一行中文名缺少中文")
        if not has_latin(m.group(3)):
            res.err("line1_en_name", "第一行英文名缺少英文")
    line2 = lines[1] if len(lines) > 1 else ""
    for f in V2_LINE2_FIELDS:
        if f not in line2:
            res.err("line2_field", "第二行缺少“%s”" % f)
    line3 = lines[2] if len(lines) > 2 else ""
    km = re.match(r"^\s*检索关键词\s*[：:]\s*(.*)$", line3)
    if not km:
        res.err("line3_keywords", "第三行应以“检索关键词：”开头")
    else:
        kw = km.group(1)
        if not has_cjk(kw) or not has_latin(kw):
            res.err("line3_bilingual", "检索关键词须同时含中文和英文")
    sections = split_sections(text)
    for name in V2_REQUIRED:
        if name not in sections:
            res.err("missing_section", "缺少【%s】" % name)
    _check_sections_nonempty(res, sections, V2_REQUIRED)
    if "执行步骤" in sections:
        n = count_steps(sections["执行步骤"])
        if n < 5:
            res.err("too_few_steps", "【执行步骤】只有 %d 个编号步骤，至少 5 个" % n)
    if "原始来源" in sections and not URL_RE.search(sections["原始来源"]):
        res.err("source_no_url", "【原始来源】至少需要 1 个 URL")
    dm = re.search(r"领域\s*[：:]\s*(S\d{1,2})", line2)
    domain = dm.group(1).upper() if dm else None
    if domain is None:
        res.warn("domain_code", "第二行“领域”未写 S 编号（如 S12），无法判断是否需要计算示例")
    if (domain in V2_CALC_DOMAINS or "公式与参数" in sections) and "可执行计算示例" not in sections:
        res.err("missing_calc_example", "领域 %s 或含【公式与参数】时必须有【可执行计算示例】" % (domain or "?"))
    _check_refs(res, text, known)
    return res


def validate_v1(text: str, known: Optional[Set[str]] = None, title: str = "",
                tags: Optional[List[str]] = None) -> _Result:
    lines = [l for l in text.splitlines() if l.strip()]
    t = title or (lines[0] if lines and lines[0].lstrip().startswith("【技能卡") else "")
    tm = V1_TITLE.match(t) if t else None
    res = _Result(tm.group(1) if tm else (parse_sk_ids(t)[:1] or [None])[0], "v1")
    if not t:
        res.warn("title_missing", "未提供标题，无法检查 `【技能卡 SK-0xx】中文名 | English name`")
    elif not tm:
        res.err("title_format", "标题应为 `【技能卡 SK-0xx】中文名 | English name`")
    else:
        if not has_cjk(tm.group(2)):
            res.err("title_cn_name", "标题中文名缺少中文")
        if not has_latin(tm.group(3)):
            res.err("title_en_name", "标题英文名缺少英文")
    en_line = next((l for l in lines if re.match(r"^\s*英文名\s*[：:]", l)), None)
    if not en_line:
        res.err("en_line", "缺少“英文名：…｜英文检索词：…”行")
    else:
        km = re.search(r"英文检索词\s*[：:]\s*(.*)$", en_line)
        if not km:
            res.err("en_keywords", "英文名行缺少“英文检索词”")
        else:
            kws = [k for k in re.split(r"[;；,，、]", km.group(1)) if k.strip()]
            if len(kws) < 5:
                res.err("en_keywords_count", "英文检索词只有 %d 个，至少 5 个" % len(kws))
    meta = next((l for l in lines if re.match(r"^\s*类型\s*[：:]", l)), "")
    if not meta:
        res.err("meta_line", "缺少“类型：…｜来源：…｜提炼：…｜核对状态：…｜可信度：…”行")
    else:
        for f in V1_LINE2_FIELDS:
            if f not in meta:
                res.err("meta_field", "元信息行缺少“%s”" % f)
    sections = _alias_v1_steps(split_sections(text))
    for name in V1_REQUIRED:
        if name not in sections:
            res.err("missing_section", "缺少【%s】" % name.replace("/", " / "))
    _check_sections_nonempty(res, sections, V1_REQUIRED)
    if "步骤/执行方法" in sections and count_steps(sections["步骤/执行方法"]) < 1:
        res.err("no_numbered_steps", "【步骤 / 执行方法】必须有编号步骤")
    if "自测题" in sections and not re.search(r"(参考答案|答案|答[：:]|Answer)", sections["自测题"], re.I):
        res.err("quiz_no_answer", "【自测题】须含参考答案")
    if tags is not None:
        if len(tags) > 4:
            res.err("too_many_tags", "标签 %d 个，最多 4 个" % len(tags))
        if "技能卡" not in tags:
            res.warn("tag_missing", "标签缺少“技能卡”")
    _check_refs(res, text + "\n" + (title or ""), known)
    return res


def validate_card(text: str, known: Optional[Set[str]] = None, title: str = "",
                  tags: Optional[List[str]] = None) -> dict:
    tpl = detect_template(text, title)
    if tpl == "v1":
        return validate_v1(text, known, title, tags).to_dict()
    res = validate_v2(text, known)
    if tpl == "unknown":
        res.template = "unknown"
        res.warn("template_unknown", "未识别模板，按 V2 规则检查")
    return res.to_dict()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Validate skill cards (V2 / legacy V1).")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--ids", help="file containing the known SK ids (any text with SK-xxx tokens)")
    ap.add_argument("--title", default="", help="card title (legacy cards keep the title outside the body)")
    args = ap.parse_args(argv)
    known = load_ids(args.ids) if args.ids else None
    out = []
    for p in args.files:
        r = validate_card(read_text(p), known, args.title)
        r["file"] = p
        out.append(r)
    dump_json(out[0] if len(out) == 1 else out)
    return 0 if all(r["ok"] for r in out) else 1


if __name__ == "__main__":
    sys.exit(main())
