"""Information gaps and unknown questions (RECON-BRAIN-002 round 5, flow steps 5-6).

Reuses requirements / source_map / model. Input: a case file with optional ``requirement`` and the usual
sources/evidence/hypotheses. Findings:
  G1 sub-question still unanswered: no evidence links to it (evidence["question"] == sub-question id)
  G2 hypotheses not discriminated: no evidence separates them (every piece supports all or none)
  G3 indicator with no matching evidence: planned "what would count as yes/no" never observed
  G4 domain checklist item not covered by the requirement at all ("unknown unknowns" prompt)
  G5 absence used as evidence: a "not found" claim must name the channel limit (SK-081, SK-005 step 4)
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
        blob = normalize_text(" ".join(e.get("claim", "") for e in linked))
        for ind in q.get("indicators") or []:
            key = normalize_text(str(ind))[:6]
            if key and key not in blob:
                out.append({"code": "G3", "target": qid, "detail": f"指标未观察到：{str(ind)[:30]}",
                            "fix": "去查这个指标；查不到要写明是覆盖缺口还是确实没有"})
    hyps = [h["id"] for h in case.get("hypotheses", [])]
    if len(hyps) >= 2 and ev:
        def sep(e):
            s, c = set(e.get("supports", [])), set(e.get("contradicts", []))
            return (s and s != set(hyps)) or (c and c != set(hyps))
        if not any(sep(e) for e in ev):
            out.append({"code": "G2", "target": ",".join(hyps), "detail": "没有一条证据能区分各假设",
                        "fix": "找诊断性证据：只在某个假设下才会出现的记录（SK-005）"})
    for e in ev:
        if ABSENT.search(e.get("claim", "")) and not LIMIT.search(e.get("claim", "") + " " + str(e.get("note", ""))):
            out.append({"code": "G5", "target": e.get("id"), "detail": e.get("claim", "")[:40],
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
