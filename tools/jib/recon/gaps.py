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
SEARCH_ABSENT = re.compile(r"查不到|未查到|未检索到|没有记录|无记录|no record|not found|"
                           r"(检索|搜索|查询|查阅|查找)\S{0,8}?(未发现|无结果|没有结果)", re.I)
LIMIT = re.compile(r"覆盖|局限|不收录|只收录|只有|未必|不等于|coverage", re.I)
# R11 shared rules for "not found" items (gaps G5, ACH A03, consistency) and indicator links (G3)
LIMIT_STRICT = re.compile(r"覆盖|局限|不收录|只收录|仅收录|不等于|coverage|(仅|只)(查|检索|搜索|浏览|看)", re.I)
PH_WORDS = {"", "无", "没有", "未知", "不详", "略", "na", "none", "null", "nil", "tbd", "todo", "unknown"}
PH_PREFIX = re.compile(r"^(待补|待填|待查|待定|待确认|暂无|暂缺|未填|未写|无相关|没有相关)")
FAILED = {"failed", "error", "blocked", "失败", "调查失败", "无法访问", "未完成"}
# failure stated in coverage/note words (conservative); in the claim only explicit access failures count, so
# "未查到融资失败的报道" is not a failed search
FAIL_TEXT = re.compile(r"失败|failed|failure|\berror\b|未完成|未能完成|打不开|无法打开|无法访问|访问受限|超时|timed? ?out|"
                       r"blocked|(http|返回|状态码)\s*:?\s*(403|404|429|5\d\d)\b(?!\s*(条|个|项|篇))", re.I)
ACCESS_FAIL = re.compile(r"打不开|无法打开|无法访问|访问受限|(查询|检索|搜索|访问|请求|search|query)\S{0,4}\s?(失败|超时|出错|failed)|"
                         r"timed? ?out|(http|返回|状态码)\s*:?\s*(403|404|429|5\d\d)\b(?!\s*(条|个|项|篇))", re.I)
RETRACTED = {"retracted", "withdrawn", "invalid", "撤回", "已撤回", "无效"}
WEAK_KIND = {"inference", "推断", "estimate", "估计", "rumour", "rumor", "传闻"}
STATUS_KEYS = {"status", "状态"}
# M-023: whether linked evidence MEETS the indicator's requirement (separate from link and from reliability).
# Structured first: link {"id", "met"}, evidence.status, evidence.stage vs indicator.requires_stage.
MET_YES = {"yes", "true", "met", "是", "满足", "已满足"}
MET_PART = {"partial", "part", "部分", "部分满足"}
MET_NO = {"no", "false", "not_met", "否", "未满足", "不满足"}
STATUS_NOT_MET = {"pending", "submitted", "applied", "requested", "in_progress", "awaiting", "draft", "planned",
                  "rejected", "denied", "refused", "declined", "expired", "unanswered", "no_reply",
                  "待回复", "待答复", "处理中", "已申请", "申请中", "已提交", "审批中", "待批", "询价中", "草案",
                  "驳回", "被驳回", "拒绝", "被拒", "未获批", "未答复", "未回复", "已过期"}
# statuses that say nothing against the requirement; any other declared status is not trusted blindly
STATUS_OK = {"", "valid", "active", "current", "final", "confirmed", "verified", "approved", "granted", "issued",
             "completed", "received", "answered", "有效", "现行", "已确认", "已核实", "已批准", "获批", "已获批", "已签发",
             "已完成", "已收到", "已答复"}
STATUS_UNKNOWN = {"unknown", "unclear", "未知", "不明", "不详"}
# wording only raises "needs checking"; it never marks a requirement as met
NOT_MET_TEXT = re.compile(r"未答复|尚未答复|未收到(书面)?(答复|回复)|尚未(收到|取得|获得|获批|批准)|处理中|待回复|待答复|审批中|"
                          r"待批|申请中|已提交.{0,6}申请|询价中|审核中|未出结果|(还)?没有(收到)?(答复|回复)|未回复|pending|awaiting|"
                          r"under review|no reply", re.I)
# asking / listing figures linked to an indicator that asks for an actual sale price
ASK_TEXT = re.compile(r"挂牌|指导价|要价|asking|listing", re.I)
SOLD_TEXT = re.compile(r"成交|过户|sold|sale price", re.I)
# a coverage dict must name what was searched: at least one channel/scope key (substring match) with a meaningful
# value; a date, time range or note alone does not say what was searched
CHANNEL_KEY = re.compile(r"渠道|来源|数据源|平台|网站|系统|数据库|检索词|检索键|关键词|(?<!时间)(?<!日期)范围|"
                         r"(^|[_\-\s])(sources?|channels?|platforms?|sites?|websites?|urls?|databases?|registry|registries|"
                         r"systems?|scope|query|queries|keywords?|search_terms?|feeds?|db|dbs|portals?|news)($|[_\-\s])", re.I)
# keys about when / how much / remarks never name a channel, also under a channel key
NON_CHANNEL_KEY = re.compile(r"(^|[_\-\s])(dates?|times?|timestamp|costs?|fees?|prices?|notes?|remarks?)($|[_\-\s])|"
                             r"日期|时间|费用|价格|备注", re.I)


def is_retracted(e: dict) -> bool:
    return e.get("retracted") is True or str(e.get("status", "")).strip().lower() in RETRACTED


def _words(v) -> str:
    if isinstance(v, dict):
        return " ".join(_words(x) for k, x in v.items() if k not in STATUS_KEYS)
    if isinstance(v, (list, tuple)):
        return " ".join(_words(x) for x in v)
    return str(v) if v is not None else ""


# a value made only of digits and date/time separators says when, not where (M-026)
DATE_ONLY = re.compile(r"^[\d\s\-/.:年月日号时分秒tTzZ+~至到–—,，()（）]*$")


def _meaningful(v, any_key: bool = False) -> bool:
    """Not empty and not a placeholder ("无。", "（无）", "待补充说明", "N/A" ...). Nested dict/list allowed; a dict
    counts only through a channel/scope key (a date or note alone does not say what was searched)."""
    if isinstance(v, dict):
        return any(_meaningful(x, True) for k, x in v.items()
                   if str(k) not in STATUS_KEYS and not NON_CHANNEL_KEY.search(str(k))
                   and (any_key or CHANNEL_KEY.search(str(k))))
    if isinstance(v, (list, tuple)):
        return any(_meaningful(x, any_key) for x in v)
    if not isinstance(v, str):
        return False
    if DATE_ONLY.match(v.strip()):
        return False
    n = re.sub(r"[\W_]+", "", v).lower()
    return not (n in PH_WORDS or (PH_PREFIX.match(n) and len(n) <= 10))


def coverage_state(e: dict) -> str:
    """valid / missing / placeholder / failed for an item's declared search coverage (R11).
    A coverage value only says what was searched; it does not make the search sufficient."""
    cov = e.get("coverage")
    if str(e.get("search_status", "")).strip().lower() in FAILED:
        return "failed"
    if isinstance(cov, dict) and any(str(cov.get(k, "")).strip().lower() in FAILED
                                     or FAIL_TEXT.search(str(cov.get(k, ""))) for k in STATUS_KEYS if cov.get(k)):
        return "failed"
    if FAIL_TEXT.search(_words(cov) + " " + str(e.get("note", ""))) or ACCESS_FAIL.search(str(e.get("claim", ""))):
        return "failed"
    if cov in (None, "", [], (), {}):
        return "missing"
    return "valid" if _meaningful(cov) else "placeholder"


def absence_type(e: dict):
    """"kind": declared not-found (kind == "absence"); "text": old item without kind whose wording says not
    found; "mislabeled": another kind whose wording says not found AND that is used against (or a search miss for) a hypothesis
    (needs checking). A positive statement that merely contains "未发现" is not treated as absence."""
    if e.get("kind") == "absence":
        return "kind"
    if ABSENT.search(str(e.get("claim", ""))):
        if not e.get("kind"):
            return "text"
        marks = e.get("ach")
        marks = marks.values() if isinstance(marks, dict) else [marks]
        if e.get("contradicts") or any(str(m).strip().upper() in ("I", "II") for m in marks):
            return "mislabeled"
        # a search that found nothing used FOR a hypothesis is the same mistake; inspection findings ("未发现泡水")
        # are positive statements and are not caught here
        if SEARCH_ABSENT.search(str(e.get("claim", ""))) and (
                e.get("supports") or any(str(m).strip().upper() in ("C", "CC") for m in marks)):
            return "mislabeled"
    return None


def absence_bounded(e: dict, strict: bool = False) -> bool:
    """The not-found names its channel limit. strict (ACH A03, as before R11): only a meaningful structured
    coverage counts. Otherwise (G5, consistency) an explicit limit statement in claim/note also counts when no
    coverage is given; ordinary words such as "只有" do not. Placeholder or failed coverage never counts."""
    st = coverage_state(e)
    if st == "valid":
        return True
    if strict or st != "missing":
        return False
    return bool(LIMIT_STRICT.search(str(e.get("claim", "")) + " " + str(e.get("note", ""))))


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
            out.append({"id": str(ind.get("id") or text), "text": text, "requires_stage": ind.get("requires_stage")})
        else:
            out.append({"id": str(ind), "text": str(ind)})
    return out


def _link_items(e: dict) -> List[tuple]:
    """[(key, met)]: a link is an indicator id/text, or {"id": ..., "met": yes/partial/no/unknown} (R11, M-023)."""
    v = e.get("indicators")
    if isinstance(v, (str, int, dict)):
        v = [v]
    if not isinstance(v, (list, tuple)):
        return []
    out = []
    for x in v:
        if isinstance(x, dict):
            k = x.get("id") or x.get("text")
            if k is not None:
                out.append((str(k), x.get("met")))
        elif isinstance(x, (str, int)):
            out.append((str(x), None))
    return out


def _links(e: dict) -> List[str]:
    return [k for k, _ in _link_items(e)]


def requirement_met(e: dict, ind: dict, met=None) -> str:
    """是 / 部分 / 否 / 未知 / 需核实: does this linked, reliable evidence meet the indicator's requirement?
    Uses the declared link "met", evidence.status and evidence.stage against indicator.requires_stage. Wording that
    says the matter is still pending only ever leads to 需核实 (field and text disagree, or no field says)."""
    from .verification import stage_rank
    m = str(met).strip().lower() if met is not None else None
    st = str(e.get("status") or "").strip().lower()
    claim = str(e.get("claim", ""))
    pending_text = bool(NOT_MET_TEXT.search(claim)) or (
        bool(ASK_TEXT.search(claim)) and bool(SOLD_TEXT.search(str(ind.get("text", "")))))
    if m in MET_NO or st in STATUS_NOT_MET:
        return "否"
    if m in STATUS_UNKNOWN or st in STATUS_UNKNOWN:
        return "未知"
    if m is not None and m not in MET_YES | MET_PART:
        return "未知"                     # a declared "met" that cannot be read never passes
    need = stage_rank(ind.get("requires_stage"))
    if ind.get("requires_stage") and need < 0:
        return "未知"                     # requirement stage not on the stage ladder: cannot be checked
    if need >= 0:
        have = stage_rank(e.get("stage"))
        if have < 0:
            return "未知"
        if have < need:
            return "否"
    if m in MET_PART:
        return "部分"
    if pending_text or st not in STATUS_OK:
        return "需核实"                   # wording says pending, or a status this check does not know
    return "是"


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
    qids = [q.get("id") or f"Q{idx + 1}" for idx, q in enumerate(subqs)]   # same default as requirements.py
    issues: List[dict] = []
    for dup in sorted({x for x in qids if qids.count(x) > 1}):
        issues.append({"code": "G3", "target": dup, "detail": f"子问题 id 重复：{dup}（两个子问题的指标合并判断，显式关联可能对应错误）",
                       "fix": "给每个子问题唯一 id"})
    by_q = {}
    for qid, q in zip(qids, subqs):
        by_q.setdefault(qid, []).extend(_indicators(q))
    for qid, inds in by_q.items():
        ids = [ind["id"] for ind in inds]
        for dup in sorted({x for x in ids if ids.count(x) > 1}):
            issues.append({"code": "G3", "target": qid, "detail": f"指标 id 重复：{dup}（显式关联无法区分，按未观察处理）",
                           "fix": "给每个指标唯一 id"})
    hits = {}                                   # (qid, indicator id) -> [evidence]
    structured = set()                          # sub-questions whose evidence uses explicit links
    mets = {}                                   # (qid, indicator id, evidence) -> declared "met" of that link
    for e in ev:
        raw = e.get("indicators")
        if raw is None:
            continue
        keys = _links(e)
        if not keys:
            if raw not in ([], (), ""):
                issues.append({"code": "G3", "target": e.get("id"), "detail": "evidence.indicators 格式无法识别（应为指标 id 或原文的列表）",
                               "fix": "改成列表，例如 [\"I1\"]"})
            continue
        q = e.get("question")
        if not q or q not in by_q:
            issues.append({"code": "G3", "target": e.get("id"), "detail": "显式关联须同时写本证据所属的子问题（question），未计为观察",
                           "fix": "补 evidence.question"})
            continue
        structured.add(q)
        inds = by_q[q]
        for k in keys:
            by_id = [ind for ind in inds if ind["id"] == k]
            cand = by_id or [ind for ind in inds if ind["text"] == k]
            if len(cand) == 1 and [ind["id"] for ind in inds].count(cand[0]["id"]) == 1:
                hits.setdefault((q, cand[0]["id"]), []).append(e)
                mets[(q, cand[0]["id"], id(e))] = dict(_link_items(e)).get(k)
                continue
            elsewhere = any(k in {ind["id"], ind["text"]} for qq, ii in by_q.items() if qq != q for ind in ii)
            why = "对应不唯一" if cand else ("指向其他子问题的指标" if elsewhere else "无法对应任何已登记的指标")
            issues.append({"code": "G3", "target": e.get("id"), "detail": f"显式关联{why}：{k}（不计为观察）",
                           "fix": "改正 evidence.indicators，写本子问题指标的 id 或原文"})

    def _rel(e):
        src = e.get("source")
        s = srcs.get(src) if isinstance(src, str) else None
        r = str((s or {}).get("reliability") or "").strip().upper()
        return r[:1]

    rows = []
    for qid in dict.fromkeys(qids):
        linked = [e for e in ev if e.get("question") == qid]
        # retracted and "not found" items never make an indicator observed, not even by wording (legacy branch)
        blob = normalize_text(" ".join(str(e.get("claim", "")) for e in linked
                                       if not is_retracted(e) and e.get("kind") != "absence"))
        for ind in by_q.get(qid, []):
            text = ind["text"]
            got = hits.get((qid, ind["id"]), [])
            live = [e for e in got if not is_retracted(e)]
            observed = [e for e in live if e.get("kind") != "absence"]
            # unrated / unknown source counts as weak, as claims.py does (linkage never vouches for a source)
            strong = [e for e in observed if _rel(e) in ("A", "B", "C") and str(e.get("kind", "")).lower() not in WEAK_KIND]
            note, report, met = "", True, None
            if strong:
                status = "已关联"
                found = [(e.get("id", f"#{n}"), requirement_met(e, ind, mets.get((qid, ind["id"], id(e)))))
                         for n, e in enumerate(strong)]
                for met in ("是", "部分", "需核实", "否", "未知"):
                    if met in [v for _, v in found]:
                        break
                ids = ", ".join(str(i) for i, v in found if v == met)
                if met == "是":
                    report = False
                else:
                    note = {"部分": f"指标要求只部分满足：{text[:30]}（{ids}；关联成立，但只覆盖部分要求）",
                            "需核实": f"指标要求是否满足需核实：{text[:30]}（{ids}；正文显示尚未完成或口径不同，字段没有说明已满足）",
                            "否": f"指标要求尚未满足：{text[:30]}（{ids}；状态或阶段显示尚未完成）",
                            "未知": f"指标要求是否满足未知：{text[:30]}（{ids}；状态未知或没写阶段，不能自动通过）"}[met]
            elif observed:
                status = "证据不足"
                note = f"指标证据不足：{text[:30]}（关联证据来源可靠性低、未评级或只是推断：{', '.join(str(e.get('id')) for e in observed)}）"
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
            rows.append({"question": qid, "indicator": ind["id"], "text": text, "status": status, "met": met,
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
        if not kind or is_retracted(e):
            continue
        st = coverage_state(e)
        if st == "failed":
            out.append({"code": "G5", "target": e.get("id"), "detail": "调查失败，不等于没有记录：" + str(e.get("claim", ""))[:30],
                        "fix": "换渠道重查，或列为信息缺口；失败的查询不能作为否定证据"})
            continue
        if kind != "mislabeled" and absence_bounded(e):
            continue
        why = {"placeholder": "覆盖范围只有占位文字", "missing": "没写覆盖范围", "valid": "已写覆盖范围"}[st]
        if kind == "mislabeled":
            why = f"需核实：正文是“未查到”且用于判断假设，但 kind 写成 {e.get('kind')}；{why}"
        elif kind == "text":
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
