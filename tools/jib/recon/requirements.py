"""Intelligence requirements decomposition check (RECON-BRAIN-002 round 1, flow step 1).

Checks the optional ``requirement`` section of a case file before any collection starts, and
produces an ordered collection plan. Method: RFI fields (SK-100), requirement-first cycle
(SK-090), priority = impact x uncertainty / cost (SK-419), decision-driven sub-questions.

"requirement": {
  "question": str, "decision": str, "options": [str, ...], "deadline": "YYYY-MM-DD",
  "as_of": "YYYY-MM-DD", "requester": str,
  "sub_questions": [{
     "id": "Q1", "text": str,
     "decision_link": {"<option>": "what this answer means for that option", ...} | str,
        # option key = full option text, a short form contained in it, a letter (A, B...) or a number (1 / O1)
     "hypotheses": [str, str], "indicators": [observable evidence], "sources": [source types],
     "knockout": bool,            # a bad answer alone rules out the main option
     "impact": 1-5, "uncertainty": 1-5, "cost": 1-5
  }],
  "stop": {"max_steps": int, "max_sources": int, "saturation_steps": int, "sufficient_if": str},
  "out_of_scope": [str]
}
Each issue: {"code", "target", "type", "fix"}. The tool only checks structure and wording; it does not
judge whether a sub-question is the right one.
"""
from __future__ import annotations

import re
from typing import Dict, List

from tools.jib.core.dedup import jaccard, ngrams, normalize_text

VAGUE = re.compile(r"靠不靠谱|靠谱吗|怎么样|行不行|值不值得|好不好|情况如何|全面了解|查一?查|摸底|看看")
UNETHICAL = re.compile(r"冒充|假扮|伪装身份|购买内部|买内部|窃取|入侵|黑进|翻垃圾|偷拍|贿赂|社工库|撞库")
PAID = re.compile(r"付费|收费|订阅|购买报告|企查查|天眼查|Dun|D&B|Orbis|LexisNexis", re.I)

FIX = {
    "R01": "补全需求要素：谁要、要回答什么、服务哪个决策、什么时候要",
    "R02": "决策至少列 2 个选项，最好含一个有条件的折中选项",
    "R03": "把模糊问题改写成可以被证据回答的具体问题（主体、指标、门槛）",
    "R04": "核心子问题控制在 3～6 个；更细的放进子问题的指标里",
    "R05": "写明这个子问题的答案会怎样改变决策；改变不了决策的删掉",
    "R06": "写出可观察的证据指标（查到什么算是/否）",
    "R07": "至少写两个竞争性假设",
    "R08": "合并重复的子问题",
    "R09": "补一个子问题覆盖该选项，或说明为什么不需要",
    "R10": "写停止条件：步数/来源预算、饱和步数、证据足够的标准",
    "R11": "期限要晚于基准日；期限紧时先查一票否决项",
    "R12": "只用合法公开来源；访谈表明真实身份",
    "R13": "付费来源先报 Jason 批准，并给免费替代",
    "R14": "一票否决项、影响 5 分的高风险项排在最前",
    "R15": "给子问题打影响/不确定性/成本分（1～5），用于排序",
}


def _text(x) -> str:
    if isinstance(x, dict):
        return " ".join(f"{k} {v}" for k, v in x.items())
    if isinstance(x, list):
        return " ".join(map(str, x))
    return str(x or "")


def _issue(out, code, target, detail=""):
    out.append({"code": code, "target": target, "fix": FIX[code], "detail": detail})


def _option_covered(i: int, option: str, subs: List[dict]) -> bool:
    """An option counts as covered when a decision_link key names it by full text, by a short form
    (the key is contained in the option text, >= 2 chars), by letter (A, B, ...), or by number (1 / O1)."""
    full = normalize_text(option)
    aliases = {full, chr(65 + i).lower(), str(i + 1), f"o{i + 1}"}
    for q in subs:
        link = q.get("decision_link")
        keys = list(link.keys()) if isinstance(link, dict) else []
        for k in keys:
            nk = normalize_text(str(k))
            if nk in aliases or (len(nk) >= 2 and nk in full):
                return True
        if full[:6] and full[:6] in normalize_text(_text(link)):
            return True
    return False


def priority(q: dict) -> dict:
    i, u, c = (int(q.get(k) or 0) for k in ("impact", "uncertainty", "cost"))
    risk = i * u
    return {"risk": risk, "per_cost": round(risk / c, 2) if c else None, "scored": bool(i and u and c)}


def plan(req: dict) -> List[dict]:
    """Collection order: knockout first, then risk (I*U), then risk per unit cost."""
    rows = []
    for idx, q in enumerate(req.get("sub_questions", [])):
        p = priority(q)
        rows.append({"id": q.get("id") or f"Q{idx + 1}", "text": q.get("text", ""), "knockout": bool(q.get("knockout")),
                     **p})
    rows.sort(key=lambda r: (not r["knockout"], -r["risk"], -(r["per_cost"] or 0)))
    for n, r in enumerate(rows, 1):
        r["order"] = n
    return rows


def check(req: dict) -> List[dict]:
    out: List[dict] = []
    if not req:
        _issue(out, "R01", "requirement", "缺需求段")
        return out
    for f in ("question", "decision", "deadline"):
        if not req.get(f):
            _issue(out, "R01", f, f"缺 {f}")
    opts = req.get("options") or []
    if len(opts) < 2:
        _issue(out, "R02", "options", f"只有 {len(opts)} 个选项")
    subs = req.get("sub_questions") or []
    if not (3 <= len(subs) <= 6):
        _issue(out, "R04", "sub_questions", f"共 {len(subs)} 个")
    if req.get("deadline") and req.get("as_of") and req["deadline"] < req["as_of"]:
        _issue(out, "R11", "deadline", f"{req['deadline']} 早于 {req['as_of']}")
    stop = req.get("stop") or {}
    if not stop.get("sufficient_if") or not (stop.get("max_steps") or stop.get("max_sources")):
        _issue(out, "R10", "stop", "缺证据足够标准或预算")

    grams = []
    for idx, q in enumerate(subs):
        qid = q.get("id") or f"Q{idx + 1}"
        t = q.get("text", "")
        if VAGUE.search(t) and not q.get("indicators"):
            _issue(out, "R03", qid, t[:40])
        if not q.get("decision_link"):
            _issue(out, "R05", qid)
        if not q.get("indicators"):
            _issue(out, "R06", qid)
        if len(q.get("hypotheses") or []) < 2:
            _issue(out, "R07", qid)
        if not priority(q)["scored"]:
            _issue(out, "R15", qid)
        blob = t + " " + _text(q.get("sources")) + " " + _text(q.get("indicators"))
        if UNETHICAL.search(blob):
            _issue(out, "R12", qid, UNETHICAL.search(blob).group(0))
        if PAID.search(_text(q.get("sources"))) and not re.search(r"批准|免费替代", _text(q.get("sources"))):
            _issue(out, "R13", qid, PAID.search(_text(q.get("sources"))).group(0))
        g = ngrams(normalize_text(t))
        for pid, pg in grams:
            if g and pg and jaccard(g, pg) >= 0.5:
                _issue(out, "R08", qid, f"与 {pid} 相似")
        grams.append((qid, g))
    if VAGUE.search(req.get("question", "")) and not subs:
        _issue(out, "R03", "question", req["question"][:40])
    for i, o in enumerate(opts):
        if not _option_covered(i, o, subs):
            _issue(out, "R09", "options", f"没有子问题指向选项：{o}")

    # user-written order (list position) vs computed order: a knockout or I=5/R>=15 item listed after a minor one
    for i, q in enumerate(subs):
        p = priority(q)
        hot = q.get("knockout") or (int(q.get("impact") or 0) == 5 and p["risk"] >= 15)
        if hot and any(priority(x)["risk"] < p["risk"] and not x.get("knockout") for x in subs[:i]):
            _issue(out, "R14", q.get("id") or f"Q{i + 1}", f"列在第 {i + 1} 位")
    return out


def render(req: dict) -> str:
    issues = check(req)
    L = [f"# 情报需求计划：{req.get('question', '')}", "",
         f"- 服务决策：{req.get('decision', '未写')}｜选项：{' / '.join(req.get('options') or []) or '未写'}",
         f"- 期限：{req.get('deadline', '未写')}｜基准日：{req.get('as_of', '未写')}｜委托人：{req.get('requester', '未写')}", "",
         "## 收集顺序", "", "| 序 | 子问题 | 一票否决 | 风险分 I×U | 每单位成本 |", "|---|---|---|---|---|"]
    for r in plan(req):
        L.append(f"| {r['order']} | {r['id']} {r['text'][:40]} | {'是' if r['knockout'] else ''} | {r['risk']} | {r['per_cost'] or '—'} |")
    stop = req.get("stop") or {}
    L += ["", "## 停止条件", "", f"- 预算：步数 {stop.get('max_steps', '—')}，来源 {stop.get('max_sources', '—')}，"
          f"连续 {stop.get('saturation_steps', '—')} 步无新独立来源即停",
          f"- 证据足够：{stop.get('sufficient_if', '未写')}", "- 任一一票否决项结论为“否”：停止其余收集，直接出报告"]
    if req.get("out_of_scope"):
        L += ["", "## 不在范围", ""] + [f"- {x}" for x in req["out_of_scope"]]
    L += ["", f"## 待修正事项（{len(issues)}）", ""] + [f"- [{i['code']}] {i['target']}：{i['fix']} {i['detail']}" for i in issues]
    return "\n".join(L) + "\n"
