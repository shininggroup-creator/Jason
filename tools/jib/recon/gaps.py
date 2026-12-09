"""Information gaps and unknown questions (RECON-BRAIN-002 round 5, flow steps 5-6).

Reuses requirements / source_map / model. Input: a case file with optional ``requirement`` and the usual
sources/evidence/hypotheses. Findings:
  G1 sub-question still unanswered: no evidence links to it (evidence["question"] == sub-question id)
  G2 hypotheses not discriminated: no evidence separates them (every piece supports all or none)
  G3 indicator with no matching evidence: planned "what would count as yes/no" never observed.
     R11: evidence may name the indicators it observes (evidence["indicators"] = [indicator id or exact text];
     sub-question indicators may be {"id", "text"}). An explicit link is judged on its own (retracted,
     weak source, "not found"); a link only proves relevance, never truth or sufficiency. Without any link the
     old literal match is kept for compatibility but reported as unconfirmed; once a sub-question uses links,
     word overlap alone no longer counts as observed. Per-indicator status: indicator_status().
  G4 domain checklist item not covered by the requirement at all ("unknown unknowns" prompt)
  G5 absence used as evidence: a "not found" claim must name the channel limit (SK-081, SK-005 step 4).
     R11: decided by kind == "absence" plus a meaningful coverage (shared with ACH A03 and consistency);
     old items without kind still fall back to the wording; a failed search is never a finding.
python3 -m tools.jib.recon.gaps case.json [--domain import_supplier]
"""
from __future__ import annotations

import json
import os
import re
import sys
from typing import List

from tools.jib.core.dedup import normalize_text
from tools.jib.recon.source_map import ROOT

CHECKLISTS = os.path.join(ROOT, "config", "recon_domain_checklists.json")
ABSENT = re.compile(r"查不到|未查到|未发现|没有记录|无记录|no record|not found|未见", re.I)
LIMIT = re.compile(r"覆盖|局限|不收录|只收录|只有|未必|不等于|coverage", re.I)
PLACEHOLDER = re.compile(r"^\s*(无|没有|未知|不详|略|待(补|填|查|定|确认)\S{0,2}|暂(无|缺)\S{0,2}|未(填|写)\S{0,2}|"
                         r"n/?a|na|none|null|nil|tbd|todo|unknown|[-—_.。…?？/\\]*)\s*$", re.I)
# a search that did not run cannot bound a "not found": failure stated in words counts too (conservative)
FAIL_TEXT = re.compile(r"失败|打不开|无法打开|无法访问|访问受限|超时|timeout|blocked|(返回|http|状态码?)\s*(403|404|429|5\d\d)\b", re.I)
FAILED = {"failed", "error", "blocked", "失败", "调查失败", "无法访问", "未完成"}
RETRACTED = {"retracted", "withdrawn", "invalid", "撤回", "已撤回", "无效"}
WEAK_KIND = {"inference", "推断", "estimate", "估计", "rumour", "rumor", "传闻"}


def _meaningful(v) -> bool:
    if isinstance(v, (list, tuple)):
        return any(_meaningful(x) for x in v)
    return isinstance(v, str) and bool(v.strip()) and not PLACEHOLDER.match(v)


def coverage_state(e: dict) -> str:
    """valid / missing / placeholder / failed for an item's declared search coverage (R11).
    A coverage value only says what was searched; it does not make the search sufficient."""
    cov = e.get("coverage")
    if str(e.get("search_status", "")).strip().lower() in FAILED:
        return "failed"
    words = " ".join(map(str, cov.values())) if isinstance(cov, dict) else str(cov or "")
    if FAIL_TEXT.search(words + " " + str(e.get("claim", "")) + " " + str(e.get("note", ""))):
        return "failed"
    if isinstance(cov, dict):
        if str(cov.get("status", "")).strip().lower() in FAILED:
            return "failed"
        keys = ("channels", "channel", "scope", "period", "source", "sources")
        return "valid" if any(_meaningful(cov.get(k)) for k in keys) else ("placeholder" if cov else "missing")
    if cov in (None, "", [], ()):
        return "missing"
    return "valid" if _meaningful(cov) else "placeholder"


def absence_type(e: dict):
    """"kind" when the item is declared a not-found (kind == "absence"); "text" for an old item without kind
    whose wording says not found (needs checking); None otherwise. A positive statement that merely contains
    "未发现" (kind given and not absence) is never treated as absence."""
    if e.get("kind") == "absence":
        return "kind"
    if not e.get("kind") and ABSENT.search(str(e.get("claim", ""))):
        return "text"
    return None


def absence_bounded(e: dict) -> bool:
    """The not-found names its channel limit: a meaningful coverage, or (old style, no coverage given) limit
    wording in claim/note. Placeholder or failed coverage never counts."""
    st = coverage_state(e)
    if st == "valid":
        return True
    return st == "missing" and bool(LIMIT.search(str(e.get("claim", "")) + " " + str(e.get("note", ""))))


def domain_items(domain: str, path: str = CHECKLISTS) -> List[dict]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)["checklists"][domain]["items"]


def _req_text(req: dict) -> str:
    parts = [req.get("question", ""), req.get("decision", "")] + list(req.get("out_of_scope") or [])
    for q in req.get("sub_questions", []):
        parts += [q.get("text", ""), " ".join(map(str, q.get("indicators") or [])), " ".join(map(str, q.get("hypotheses") or []))]
    return " ".join(parts)


def coverage(req: dict, domain: str, path: str = CHECKLISTS) -> List[dict]:
    text = _req_text(req)
    return [{"code": "G4", "target": it["id"], "detail": it["risk"],
             "fix": "补进某个子问题的指标，或在 out_of_scope 写明为什么不适用"}
            for it in domain_items(domain, path) if not re.search(it["kw"], text, re.I)]


def _indicators(q: dict) -> List[dict]:
    out = []
    for ind in q.get("indicators") or []:
        if isinstance(ind, dict):
            text = str(ind.get("text") or ind.get("id") or "")
            out.append({"id": str(ind.get("id") or text), "text": text})
        else:
            out.append({"id": str(ind), "text": str(ind)})
    return out


def _links(e: dict) -> List[str]:
    v = e.get("indicators")
    if isinstance(v, (str, int)):
        v = [v]
    return [str(x) for x in v] if isinstance(v, (list, tuple)) else []


def indicator_status(case: dict):
    """Per-indicator linkage status (R11) and the G3 issues it implies.
    Status: 已关联 / 尚未观察到 / 关联不明确 / 证据不足 / 已撤回或无效. Linkage is judged separately from the truth,
    source reliability, age and strength of the evidence, which the other checks report; a link never raises
    confidence."""
    req = case.get("requirement") or {}
    ev = case.get("evidence", [])
    srcs = {}
    for s in case.get("sources", []):
        for k in (s.get("id"), s.get("local_id")):
            if k:
                srcs[k] = s
    subqs = req.get("sub_questions", [])
    where = {}                                  # indicator id or text -> [(qid, indicator)]
    for q in subqs:
        for ind in _indicators(q):
            for k in {ind["id"], ind["text"]}:
                where.setdefault(k, []).append((q.get("id"), ind))
    issues: List[dict] = []
    hits = {}                                   # (qid, indicator id) -> [evidence]
    structured = set()                          # sub-questions whose evidence uses explicit links
    for e in ev:
        keys = _links(e)
        if not keys:
            continue
        if e.get("question"):
            structured.add(e.get("question"))
        for k in keys:
            places = where.get(k, [])
            own = [(qid, ind) for qid, ind in places if not e.get("question") or qid == e.get("question")]
            if own and len({(qid, ind["id"]) for qid, ind in own}) == 1:
                qid, ind = own[0]
                hits.setdefault((qid, ind["id"]), []).append(e)
                structured.add(qid)
            else:
                why = "指向其他子问题的指标" if places and not own else ("对应不唯一" if own else "无法对应任何已登记的指标")
                issues.append({"code": "G3", "target": e.get("id"), "detail": f"显式关联{why}：{k}（不计为观察）",
                               "fix": "改正 evidence.indicators，写本子问题指标的 id 或原文"})
    rows = []
    for q in subqs:
        qid = q.get("id")
        linked = [e for e in ev if e.get("question") == qid]
        blob = normalize_text(" ".join(str(e.get("claim", "")) for e in linked))
        for ind in _indicators(q):
            text = ind["text"]
            got = hits.get((qid, ind["id"]), [])
            live = [e for e in got if str(e.get("status", "")).strip().lower() not in RETRACTED]
            observed = [e for e in live if e.get("kind") != "absence"]
            strong = [e for e in observed
                      if str(srcs.get(e.get("source"), {}).get("reliability", "")).upper() not in ("D", "E", "F")
                      and str(e.get("kind", "")).lower() not in WEAK_KIND]
            note, report = "", True
            if strong:
                status, report = "已关联", False
            elif observed:
                status = "证据不足"
                note = f"指标证据不足：{text[:30]}（关联证据来源可靠性低或只是推断：{', '.join(str(e.get('id')) for e in observed)}）"
            elif live:
                status = "尚未观察到"
                note = f"指标未观察到：{text[:30]}（关联证据只有“未查到”）"
            elif got:
                status = "已撤回或无效"
                note = f"指标证据已撤回或无效：{text[:30]}（{', '.join(str(e.get('id')) for e in got)}）"
            else:
                key = normalize_text(text)[:6]
                literal = bool(key) and key in blob
                if qid in structured:
                    status = "关联不明确" if literal else "尚未观察到"
                    note = f"指标未观察到：{text[:30]}" + ("（只有文字相似，没有证据显式关联到该指标）" if literal else "")
                elif literal:          # old literal match kept for compatibility: not reported, but unconfirmed
                    status, report = "关联不明确", False
                    note = "旧格式：文字相似，按旧规则视为已观察，未确认"
                elif linked:
                    status = "关联不明确"
                    note = f"指标未观察到：{text[:30]}（关联不明确：子问题已有证据，但没有标注对应指标，文字也不匹配；不等于没有证据）"
                else:
                    status = "尚未观察到"
                    note = f"指标未观察到：{text[:30]}"
            rows.append({"question": qid, "indicator": ind["id"], "text": text, "status": status,
                         "evidence": [e.get("id") for e in got], "reported": report, "note": note})
            if report:
                issues.append({"code": "G3", "target": qid, "detail": note,
                               "fix": "去查这个指标，或在 evidence.indicators 标注对应证据；查不到要写明是覆盖缺口还是确实没有"})
    return issues, rows


def check(case: dict, domain: str = None, checklist_path: str = None) -> List[dict]:
    """``checklist_path``: a checklist file owned by a specialist project (same format as
    config/recon_domain_checklists.json), so sector knowledge stays in that project, not in the recon brain."""
    req = case.get("requirement") or {}
    ev = case.get("evidence", [])
    out: List[dict] = []
    for q in req.get("sub_questions", []):
        qid = q.get("id")
        linked = [e for e in ev if e.get("question") == qid]
        if not linked:
            out.append({"code": "G1", "target": qid, "detail": q.get("text", "")[:40], "fix": "补收集，或在报告中列为信息缺口"})
    out += indicator_status(case)[0]
    hyps = [h["id"] for h in case.get("hypotheses", [])]
    if len(hyps) >= 2 and ev:
        def sep(e):
            s, c = set(e.get("supports", [])), set(e.get("contradicts", []))
            return (s and s != set(hyps)) or (c and c != set(hyps))
        if not any(sep(e) for e in ev):
            out.append({"code": "G2", "target": ",".join(hyps), "detail": "没有一条证据能区分各假设",
                        "fix": "找诊断性证据：只在某个假设下才会出现的记录（SK-005）"})
    for e in ev:
        kind = absence_type(e)
        if not kind:
            continue
        st = coverage_state(e)
        if st == "failed":
            out.append({"code": "G5", "target": e.get("id"), "detail": "调查失败，不等于没有记录：" + str(e.get("claim", ""))[:30],
                        "fix": "换渠道重查，或列为信息缺口；失败的查询不能作为否定证据"})
            continue
        if absence_bounded(e):
            continue
        why = {"placeholder": "覆盖范围只有占位文字", "missing": "没写覆盖范围"}[st]
        if kind == "text":
            why += "；旧格式（未写 kind）按文字判为未查到，需核实"
        out.append({"code": "G5", "target": e.get("id"), "detail": f"{str(e.get('claim', ''))[:40]}（{why}）",
                    "fix": "写明查了哪个渠道、该渠道的覆盖局限；查不到不等于不存在"})
    if domain:
        out += coverage(req, domain, checklist_path or CHECKLISTS)
    return out


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    domain = argv[argv.index("--domain") + 1] if "--domain" in argv else None
    case = json.load(open(argv[0], encoding="utf-8"))
    res = check(case, domain)
    for r in res:
        print(f"[{r['code']}] {r['target']}：{r['detail']}｜{r['fix']}")
    print(f"共 {len(res)} 项")
    return 1 if res else 0


if __name__ == "__main__":
    raise SystemExit(main())
