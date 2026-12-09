"""JIB-BUSINESS-SPRINT-001 虚构最小复现案例。只读调用侦察大脑 api，不改代码。全部为虚构数据。"""
import json, sys
sys.path.insert(0, "/home/user/Jason")
from tools.jib.recon import api

SRC = [{"id": "S1", "publisher": "虚构平台甲", "title": "虚构页面", "url": "https://example.invalid/a", "published": "2026-12-09", "reliability": "B"}]

def show(name, cap, case, **kw):
    r = api.run(cap, case, **kw)
    return {"repro": name, "capability": cap, "status": r["status"],
            "issues": r.get("issues"), "result": r.get("result") if cap in ("stopping", "voi") else None,
            "warnings": r.get("warnings"), "error": r.get("error")}

out = []
# R1 G3：语义已观察到，但措辞与指标前 6 字不同 -> 误报
out.append(show("R1_G3_字面匹配误报", "gaps", {"as_of": "2026-12-09", "sources": SRC,
  "requirement": {"question": "虚构询价是否要求承包商资质", "sub_questions": [
    {"id": "Q1", "text": "是否要求资质", "indicators": ["询价页资质要求字段"]}]},
  "evidence": [{"id": "E1", "source": "S1", "question": "Q1", "kind": "fact", "date": "2026-12-09",
                "claim": "页面写明投标须持有承包商资质认证（资质要求：是）"}]}))
# R2 G5：kind=absence 且写了 coverage，仍报 G5；同一证据 ach/consistency 认可 coverage
case2 = {"as_of": "2026-12-09", "sources": SRC,
  "hypotheses": [{"id": "H1", "text": "有成交记录"}, {"id": "H2", "text": "无成交记录"}],
  "evidence": [{"id": "E1", "source": "S1", "kind": "absence", "date": "2026-12-09", "coverage": "只查了一个平台的公开页面，已售数据需登录",
                "claim": "未查到同型号成交价", "contradicts": ["H1"]},
               {"id": "E2", "source": "S1", "kind": "fact", "date": "2026-12-09", "claim": "平台显示同类挂牌价", "supports": ["H1"]}]}
out.append(show("R2_G5_忽略coverage", "gaps", case2))
out.append(show("R2_对照_ach认可coverage", "ach", case2))
# R3 freshness：absence 证据无 date，正文含年份 -> 被当作该年日期，误报过期
out.append(show("R3_freshness_正文年份误推断", "freshness", {"as_of": "2026-12-09",
  "sources": [{"id": "S1", "publisher": "虚构平台甲", "title": "虚构页面", "url": "https://example.invalid/b", "reliability": "B"}],
  "evidence": [{"id": "E1", "source": "S1", "kind": "absence", "coverage": "只查一个平台",
                "claim": "未查到 2024 年以来同型号的拍卖成交价"}]}))
# R4 stopping 与 voi：voi 认为有正净值的待查项（不应停），但过程回放饱和 -> stopping 仍判停
voi = {"hypotheses": {"H1": 0.5, "H2": 0.5},
       "actions": {"bid": {"H1": 3000, "H2": -4000}, "pass": {"H1": 0, "H2": 0}},
       "checks": [{"id": "K1", "text": "查同型号成交价", "cost": 100,
                   "results": {"high": {"H1": 0.9, "H2": 0.2}, "low": {"H1": 0.1, "H2": 0.8}}}]}
case4 = {"as_of": "2026-12-09", "sources": SRC, "budget": {"saturation_steps": 2},
  "evidence": [{"id": "E1", "source": "S1", "kind": "fact", "date": "2026-12-09", "claim": "虚构挂牌价 5 万"}],
  "log": [{"step": 1, "new_evidence": ["E1"], "conclusion_changed": True},
          {"step": 2, "new_evidence": [], "conclusion_changed": False, "note": "只修正标注，不是收集"},
          {"step": 3, "new_evidence": [], "conclusion_changed": False, "note": "只修正标注，不是收集"}],
  "voi": voi}
out.append(show("R4_voi单独", "voi", case4))
out.append(show("R4_stopping", "stopping", case4))
# R5 供应商身份：卖家/商标与品牌不一致、平台域名近似知名平台，接口无对应检查
out.append(show("R5_供应商身份_gaps加进口清单", "gaps", {"as_of": "2026-12-09",
  "sources": [{"id": "S1", "publisher": "虚构近似域名平台", "title": "X 品牌 F9 托盘车", "url": "https://famous-platform-lookalike.invalid/p/1", "published": "2026-12-09", "reliability": "C", "origin": "interested"}],
  "requirement": {"question": "从虚构供应商代采 X 品牌 F9 是否可行", "sub_questions": [{"id": "Q1", "text": "供应商与产品真实性"}]},
  "evidence": [{"id": "E1", "source": "S1", "question": "Q1", "kind": "fact", "date": "2026-12-09",
                "claim": "页面标题写 X 品牌 F9，但商标字段为 Y，卖家为贸易公司"}]}, domain="import_supplier"))
out.append(show("R5_供应商身份_source_reliability", "source_reliability", {"as_of": "2026-12-09",
  "sources": [{"id": "S1", "publisher": "虚构近似域名平台", "title": "X 品牌 F9 托盘车", "url": "https://famous-platform-lookalike.invalid/p/1", "published": "2026-12-09", "reliability": "B", "origin": "interested"}]}))
# R6 法律规则适用条件：结论无条件引用"进口商视同制造商"，而证据显示制造商在本国有营业场所
out.append(show("R6_法律适用条件_judgment", "judgment", {"as_of": "2026-12-09", "sources": SRC,
  "evidence": [{"id": "E1", "source": "S1", "kind": "fact", "date": "2026-12-09", "claim": "X 品牌制造商在本国设有子公司和仓库"}],
  "conclusions": [{"id": "C1", "text": "进口商将被视为制造商，须承担产品责任", "probability": "很可能", "confidence": "中", "evidence": ["E1"]}],
  "judgment": {"decision": "是否代采", "risks": [{"text": "进口商视同制造商的产品责任"}], "opportunities": [{"text": "价差"}],
               "assumptions": [{"text": "法规适用", "basis": "法规条文"}]}}))
json.dump(out, open(sys.argv[1], "w"), ensure_ascii=False, indent=1)
for o in out:
    print(o["repro"], o["status"], [ (i.get("code"), i.get("detail","")[:40]) for i in (o["issues"] or [])][:6], (o["result"] or {}).get("stop") if o["result"] else "", (o["error"] or {}).get("message","") if o["error"] else "")
