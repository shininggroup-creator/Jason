"""把水岸房源记录转成侦察大脑案件，调用 V1.1 通用能力（不新增房地产代码到侦察大脑）。"""
from __future__ import annotations

from tools.jib.recon import api

from . import checklist, facility, models

CAPS = ("verification", "independence", "gaps", "ach", "freshness")


def case_for(rec: dict, day: str) -> dict:
    url = rec.get("url") or "agency"
    S = [{"id": "S1", "publisher": rec.get("agency") or "中介官网", "url": url, "published": day,
          "reliability": "C", "origin": "interested", "text": f"挂牌 {(rec.get('price') or {}).get('text')}"}]
    E = [{"id": "E1", "source": "S1", "claim": f"广告称：{(rec.get('facility_text') or '无浮桥描述')[:120]}",
          "kind": "reported", "subject": "facility", "supports": ["H1"], "contradicts": [], "date": day}]
    n = checklist.normalize(rec.get("checks"))
    k = 2
    for i in checklist.IDS:
        c = n[i]
        if c["status"] == "unknown" or not c["source"]:
            continue
        sid = f"S{k}"
        S.append({"id": sid, "publisher": c["source"], "url": c["source"], "published": day,
                  "reliability": "A" if ".qld.gov.au" in c["source"] else "B", "text": c["note"]})
        E.append({"id": f"E{k}", "source": sid, "claim": f"{checklist.NAME[i]}：{c['note']}", "kind": "fact",
                  "subject": i, "question": f"Q{i}", "supports": ["H3"] if c["status"] == "issue" else [], "contradicts": [], "date": day})
        k += 1
    B = models.model_b(rec)
    hyp = {"possible_undervalued": "H1", "fair": "H2", "expensive": "H2"}.get(B["verdict"], "H3")
    fac = facility.classify(rec.get("facility"))
    covered = [i for i in checklist.IDS if n[i]["status"] != "unknown" and n[i]["source"]]
    req = {"question": f"{rec.get('address')} 是否被低估", "decision": "是否进入下一轮人工核查",
           "sub_questions": [{"id": f"Q{i}", "text": checklist.NAME[i] + "（" + checklist.RECON_KW.get(i, "") + "）"}
                             for i in covered]}
    return {"question": f"{rec.get('address')} 是否被低估，私人码头是否存在、合法、可用", "requirement": req,
            "decision": "是否进入下一轮人工核查", "as_of": day, "sources": S, "evidence": E,
            "hypotheses": [{"id": "H1", "text": "价格低于合理价值"}, {"id": "H2", "text": "价格基本合理或偏贵"},
                           {"id": "H3", "text": "低价或高价由隐藏风险 / 未核实设施解释"}],
            "conclusions": [{"id": "C1", "hypothesis": hyp, "confidence": "low",
                             "text": f"模型 B：{B['verdict']}；设施：{fac['label_zh']}", "evidence": [e["id"] for e in E]}],
            "log": [{"step": 1, "action": "collect", "new_evidence": [e["id"] for e in E]}],
            "budget": {"max_steps": 5, "saturation_steps": 2},
            "domain": "qld_waterfront"}


def check(rec: dict, day: str) -> dict:
    case = case_for(rec, day)
    out = {}
    for cap in CAPS:
        try:
            kw = {"domain": "qld_waterfront", "checklist": checklist.CHECKLIST_PATH} if cap == "gaps" else {}
            r = api.run(cap, case, **kw)
            out[cap] = {"status": r["status"], "issues": [f"{i.get('code', '')} {i.get('detail', '')}"[:140] for i in r.get("issues", [])][:5],
                        "error": (r.get("error") or {}).get("message")}
        except Exception as e:  # noqa: BLE001
            out[cap] = {"status": "error", "error": str(e)[:200]}
    return out
