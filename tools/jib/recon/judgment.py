"""Synthesis judgment check (RECON-BRAIN-002 round 7; SK-003 ICD 203, SK-002 KAC, SK-264 opportunities, SK-049 warning).

Reads the case's "judgment" block:
  {"bottom_line": str, "recommendation": option text / letter / number,
   "assumptions": [{"text", "basis": "有依据"|"不确定"|"无依据", "indicator"}],
   "risks": [{"text", "likelihood", "impact", "indicator", "mitigation"}],
   "opportunities": [{"text", "likelihood", "value", "indicator", "test"}],
   "changes_if": [str]}                       # what would change the judgment
plus "conclusions" (text, probability, confidence, hypothesis) and requirement.options / decision.

Issues:
  J01 bottom line / recommendation names no decision option
  J02 estimative word does not match the stated probability (ICD 203 seven bands)
  J03 one conclusion mixes words from different bands, or likelihood and confidence in one sentence (ICD 203)
  J04 risks listed but no opportunity considered (coverage: weigh both sides)
  J05 risk or opportunity without likelihood, impact/value, or an indicator to watch
  J06 no key assumption listed, or an assumption "无依据" with no indicator / follow-up
  J07 conclusion confidence >= moderate while ACH flags a weak linchpin, or the conclusion's hypothesis
      is not the ACH leader and no reason is given
  J08 nothing listed that would change the judgment
  J11 the structured scope marks of one signal disagree (scope vs decision id vs linked items): reported,
      never resolved silently (second review of PR #4)
  J10 (depth-aware) more stop signals for THIS decision than the chosen depth allows (light: 2, professional: 4)
Depth "轻量" runs only J01 J02 J03 J07 J09 J10: a low-risk, reversible decision does not need a full risk,
opportunity and assumption register (round 6-8 test T4: demanding them led to added preconditions).
  J09 scope creep: a check that belongs to a LATER decision shows up among the signals that would stop or
      change THIS decision. Decided by structure first ("scope", "decision" vs judgment.decision_id, "links"
      to risk/assumption ids); wording ("大单", "明年" ...) and text similarity are only fallbacks. Found in the round 6-8
      test: the bottom line said "the test report only matters for the big order", yet the stop list said
      "no test report -> pause the sample order", turning a deferred check into a precondition.
Bare Chinese "可能" is NOT treated as a band word: in everyday Chinese it usually means "possible",
so mapping it to ICD 203's "likely (55-80%)" would raise false alarms.
"""
from __future__ import annotations

import json
import re
import sys
from typing import List, Optional, Tuple

from tools.jib.recon import ach
from tools.jib.core.dedup import ngrams, normalize_text

# ICD 203 (2015) seven bands; Chinese row as in the directive text note in the knowledge base.
BANDS: List[Tuple[str, float, float, List[str]]] = [
    ("几乎不可能", 0.01, 0.05, ["几乎不可能", "almost no chance", "remote"]),
    ("极不可能", 0.05, 0.20, ["极不可能", "很不可能", "very unlikely", "highly improbable"]),
    ("不太可能", 0.20, 0.45, ["不太可能", "不大可能", "unlikely", "improbable"]),
    ("约莫对半", 0.45, 0.55, ["约莫对半", "大约对半", "五五开", "roughly even chance", "roughly even odds"]),
    ("可能", 0.55, 0.80, ["大概率", "较可能", "可能性较大", "likely", "probable", "probably"]),
    ("很可能", 0.80, 0.95, ["很可能", "极有可能", "very likely", "highly probable"]),
    ("几乎确定", 0.95, 0.99, ["几乎确定", "基本确定", "almost certain", "almost certainly", "nearly certain"]),
]
LATER = re.compile(r"后续|以后|将来|下一步|大单|大货|明年|正式订单|later|future|full order", re.I)
CONF_WORDS = re.compile(r"(高|中等?|低)(信心|置信度?)|(high|moderate|low) confidence", re.I)
CONF_RANK = {"high": 3, "高": 3, "moderate": 2, "medium": 2, "中": 2, "low": 1, "低": 1}


def bands_in(text: str) -> List[str]:
    """Band names whose words occur in text; longest words first, matched spans removed."""
    t = text.lower()
    words = sorted(((w.lower(), b[0]) for b in BANDS for w in b[3]), key=lambda x: -len(x[0]))
    found = []
    for w, name in words:
        pat = re.escape(w) if re.search(r"[一-鿿]", w) else r"\b" + re.escape(w) + r"\b"
        if re.search(pat, t):
            found.append(name)
            t = re.sub(pat, " ", t)
    return list(dict.fromkeys(found))


def band_of(p: float) -> Optional[str]:
    for name, lo, hi, _ in BANDS:
        if lo <= p <= hi or (name == "几乎确定" and p > hi) or (name == "几乎不可能" and p < lo):
            return name
    return None


def _prob(c: dict) -> Optional[float]:
    v = c.get("probability")
    if isinstance(v, (int, float)):
        return float(v) / (100 if v > 1 else 1)
    m = re.search(r"(\d{1,3})\s*%", c.get("text", ""))
    return int(m.group(1)) / 100 if m else None


def _conf_rank(v) -> int:
    if isinstance(v, (int, float)):
        return 3 if v >= 0.8 else 2 if v >= 0.55 else 1
    return CONF_RANK.get(str(v).strip().lower()[:8], CONF_RANK.get(str(v)[:1], 0))


def _names_option(text: str, options: List[str]) -> bool:
    t = normalize_text(str(text))
    if not t:
        return False
    for i, o in enumerate(options):
        no = normalize_text(o)
        letter, num = chr(65 + i).lower(), str(i + 1)
        if no and (no in t or t in no or no[:4] in t):
            return True
        if re.search(rf"(选项|方案|option)\s*({letter}|{num}|o{num})(?![a-z0-9])", t, re.I) or t in (letter, num, f"o{num}"):
            return True
    return False


LIGHT_CODES = {"J01", "J02", "J03", "J07", "J09", "J10", "J11"}
MAX_STOP = {"轻量": 2, "专业": 4, "深度": 6}


def _item_scope(r: dict, j: dict):
    """Scope of a risk / assumption / opportunity: explicit "scope", then "decision" vs judgment.decision_id,
    then (auxiliary) wording. Returns ("本次" | "后续" | None, basis)."""
    if r.get("scope") in ("本次", "后续"):
        return r["scope"], "scope 标识"
    if r.get("decision") and j.get("decision_id"):
        return ("本次" if r["decision"] == j["decision_id"] else "后续"), "decision 编号"
    if LATER.search(str(r.get("text", ""))):
        return "后续", "文字推断"
    return None, ""


def signal_scope(sig, j: dict):
    """Scope of one changes_if entry. Structured marks decide first; wording is only a fallback
    (code review JIB-RECON-CODE-REVIEW-001 P1-1, P1-2).
    Structured marks: the signal's own "scope"; its "decision" vs judgment.decision_id; the scopes of the items
    it "links" to. If they disagree, the result is "冲突" and nothing is chosen silently (second review).
    Returns (scope, basis, misplaced, related_text): misplaced = listed for THIS decision but belongs to a later one."""
    items = {r.get("id"): r for k in ("risks", "assumptions", "opportunities") for r in (j.get(k) or []) if r.get("id")}
    d = sig if isinstance(sig, dict) else {"signal": str(sig)}
    text = str(d.get("signal", ""))
    marks = []                                    # (scope, source)
    if d.get("scope") in ("本次", "后续"):
        marks.append((d["scope"], f"scope={d['scope']}"))
    if d.get("decision") and j.get("decision_id"):
        marks.append(("本次" if d["decision"] == j["decision_id"] else "后续", f"decision={d['decision']}（本次为 {j['decision_id']}）"))
    rel = ""
    for x in d.get("links") or []:
        if x in items:
            sc = _item_scope(items[x], j)[0]
            if sc:
                marks.append((sc, f"关联 {x}={sc}"))
                if sc == "后续" and not rel:
                    rel = str(items[x].get("text", ""))
    scopes = {m[0] for m in marks}
    if len(scopes) > 1:
        return "冲突", "；".join(m[1] for m in marks), False, rel
    if scopes:
        scope = scopes.pop()
        explicit_future = d.get("scope") == "后续"
        return scope, "；".join(m[1] for m in marks), scope == "后续" and not explicit_future, rel
    if LATER.search(text):
        return "后续", "文字推断（信号本身写的是后续决策）", True, ""
    g = ngrams(normalize_text(text), 2)
    for r in (j.get(k) or [] for k in ("risks", "assumptions", "opportunities")):
        for it in r:
            if _item_scope(it, j)[0] == "后续" and len(g & ngrams(normalize_text(f"{it.get('text', '')} {it.get('indicator', '')}"), 2)) >= 3:
                return "后续", "辅助：文字相似", True, str(it.get("text", ""))
    return "本次", "默认", False, ""


def _this_decision_signals(j: dict) -> list:
    # conflicting marks are counted as THIS decision: the conservative choice for a stop-signal cap
    return [s for s in (j.get("changes_if") or []) if signal_scope(s, j)[0] in ("本次", "冲突")]


def check(case: dict, depth: str = "专业") -> List[dict]:
    out = _check(case)
    j = case.get("judgment") or {}
    n = len(_this_decision_signals(j))
    if n > MAX_STOP.get(depth, 4):
        out.append({"code": "J10", "target": "changes_if", "detail": f"本次决策的停止或改判信号有 {n} 条，超过{depth}档上限 {MAX_STOP.get(depth, 4)} 条",
                    "fix": "只保留真正会让人停手的信号；其他改为后续决策的检查或观察项"})
    if depth == "轻量":
        out = [x for x in out if x["code"] in LIGHT_CODES]
    return out


def _check(case: dict) -> List[dict]:
    out: List[dict] = []
    add = lambda code, target, detail, fix: out.append({"code": code, "target": target, "detail": detail, "fix": fix})
    j = case.get("judgment") or {}
    req = case.get("requirement") or {}
    options = req.get("options") or case.get("options") or []
    bl = j.get("bottom_line", "")
    if options and not (_names_option(j.get("recommendation", ""), options) or _names_option(bl, options)):
        add("J01", "bottom_line", "结论没有落到任何一个决策选项上", "写明建议选哪个选项；若建议暂缓，写明要等到什么条件")
    for c in case.get("conclusions", []):
        cid, text = c.get("id", "?"), c.get("text", "")
        found = bands_in(text)
        p = _prob(c)
        if p is not None and found and band_of(p) not in found:
            add("J02", cid, f"用语“{'、'.join(found)}”与概率 {p:.0%}（ICD 203 应为“{band_of(p)}”）不符", "让用语和数字落在同一档")
        if len(found) > 1:
            add("J03", cid, f"同一判断混用不同档的用语：{'、'.join(found)}", "一个判断只用一档用语")
        for s in re.split(r"[。；;！!？?\n]|\.\s", text):
            if bands_in(s) and CONF_WORDS.search(s):
                add("J03", cid, "可能性用语与信心等级出现在同一句（ICD 203 要求分开）", "分两句：先写可能性，再写信心及理由")
                break
    risks, opps = j.get("risks") or [], j.get("opportunities") or []
    if risks and not opps:
        add("J04", "opportunities", "只列了风险，没有考虑机会", "补上机会（或写明为何没有），避免只看一面")
    for kind, items, val in (("风险", risks, "impact"), ("机会", opps, "value")):
        for i, r in enumerate(items, 1):
            miss = [zh for k, zh in (("likelihood", "可能性"), (val, "影响" if val == "impact" else "价值"), ("indicator", "观察指标")) if not r.get(k)]
            if miss:
                add("J05", f"{kind}{i}", f"“{str(r.get('text', ''))[:20]}”缺少：{'、'.join(miss)}", "补齐，才能排序和跟踪")
    asm = j.get("assumptions") or []
    if not asm:
        add("J06", "assumptions", "没有列出关键假设", "列出结论依赖的前提（含隐含前提），逐条标明依据")
    for i, a in enumerate(asm, 1):
        if a.get("basis") in ("无依据", "不确定") and not (a.get("indicator") or a.get("follow_up")):
            add("J06", f"假设{i}", f"“{str(a.get('text', ''))[:20]}”{a.get('basis')}，却没有观察指标或补查安排", "设观察指标，或安排补查，或在报告里明示")
    if case.get("hypotheses") and case.get("evidence"):
        res = ach.analyse(case)
        weak = [f["target"] for f in res["flags"] if f["code"] == "A02"]
        for c in case.get("conclusions", []):
            if _conf_rank(c.get("confidence")) >= 2 and weak and set(weak) & set(c.get("evidence", [])):
                add("J07", c.get("id", "?"), f"置信度不低，但所依据的关键证据薄弱：{'、'.join(weak)}", "先复核关键证据，或降低置信度")
            h = c.get("hypothesis")
            if h and res["leader"] and h != res["leader"] and not c.get("why_not_leader"):
                add("J07", c.get("id", "?"), f"结论采用 {h}，但竞争性假设分析中领先的是 {res['leader']}", "说明理由（why_not_leader），或改用领先假设")
    for i, sig in enumerate(j.get("changes_if") or [], 1):
        scope, basis, misplaced, rel = signal_scope(sig, j)
        if scope == "冲突":
            st = sig.get("signal", "") if isinstance(sig, dict) else str(sig)
            add("J11", f"改判信号{i}", f"“{st[:20]}”的范围标记互相矛盾：{basis}",
                "统一 scope、decision 和 links，写清它属于本次还是后续决策")
            continue
        if misplaced:
            st = sig.get("signal", "") if isinstance(sig, dict) else str(sig)
            add("J09", f"改判信号{i}", f"“{st[:20]}”属于后续决策" + (f"（“{rel[:16]}”）" if rel else "") + f"的核查，却列为本次决策的改判信号（依据：{basis}）",
                "后续决策的核查单独列出、写明属于哪个决策（scope 或 decision）；不要把它变成本次决策的前提")
    if not (j.get("changes_if") or case.get("gaps")):
        add("J08", "changes_if", "没有写出什么情况会改变判断", "列出会推翻或修正判断的信号")
    return out


def render(case: dict, depth: str = "专业") -> str:
    iss = check(case, depth)
    j = case.get("judgment") or {}
    L = [f"# 综合研判检查（{depth}档）", "", f"结论：{j.get('bottom_line', '（未写）')}", f"建议：{j.get('recommendation', '（未写）')}", "",
         f"## 待修正事项（{len(iss)}）", ""]
    L += [f"- [{x['code']}] {x['target']}：{x['detail']}。{x['fix']}" for x in iss] or ["- 无"]
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    case = json.load(open(argv[0], encoding="utf-8"))
    sys.stdout.write(render(case))
    return 1 if check(case) else 0


if __name__ == "__main__":
    raise SystemExit(main())
