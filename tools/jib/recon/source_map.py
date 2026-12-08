"""Source map (RECON-BRAIN-002 round 3, flow step 2: collection).

Suggests channels for a sub-question and checks the planned sources of a ``requirement`` section
(see requirements.py). Channel registry: config/recon_source_map.json (candidate, see its note).

Checks per sub-question:
  S01 only subject-controlled sources (own website, press release, documents the counterparty supplies)
  S02 no official / primary channel although one exists for the topic and jurisdiction
  S03 every planned source sits in one origin family (e.g. aggregator + the registry it copies) -> no independent cross-check
  S04 jurisdiction gap: a topic tied to a jurisdiction (e.g. AU compliance) planned only with other-jurisdiction channels
Coverage limits of matched channels are returned so "not found" is not read as "does not exist".
"""
from __future__ import annotations

import json
import os
import re
from typing import Dict, List

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
REGISTRY = os.path.join(ROOT, "config", "recon_source_map.json")

TOPIC_WORDS = {
    "entity_existence": r"主体|存续|注册|登记|营业执照|ABN|真实存在|空壳",
    "ownership": r"股东|受益所有|实际控制|实控|持股|关联",
    "litigation": r"诉讼|官司|裁判|涉诉|法院|纠纷",
    "enforcement": r"被执行|失信|限高|行政处罚|处罚|异常名录",
    "compliance": r"认证|准入|合规|标准|CEC|RCM|EESS|AS/NZS|安全标准|证书",
    "product_recall": r"召回",
    "ip_trademark": r"商标|专利|品牌注册",
    "procurement": r"中标|招标|政府采购|公共采购",
    "security_interest": r"抵押|担保|PPSR|动产",
    "trade_record": r"出口|进口|海关|提单|贸易记录",
    "reputation": r"口碑|评价|投诉|舆情|好评|差评",
    "scam_warning": r"诈骗|骗局|卷款",
}
SUBJECT_WORDS = r"对方提供|对方官网|官网|新闻稿|宣传|报价单|样品|委托人提供|自述|对方"
JUR_WORDS = {"AU": r"澳洲|澳大利亚|Australia|AU\b|ASIC|ABN|CEC|ACCC|PPSR", "CN": r"中国|深圳|国内|大陆|工商|统一社会信用",
             "VN": r"越南|Vietnam|平阳|胡志明|河内"}
# jurisdictions whose words appear in a sub-question override the case-level ones; a foreign jurisdiction with
# no channel in the registry yields no suggestion ("需人工补充") instead of falling back to AU channels.
JUR_BOUND_TOPICS = {"compliance", "litigation", "enforcement", "entity_existence", "ownership", "ip_trademark", "security_interest"}
FAMILY = {"commercial_aggregator": "official", "official": "official", "industry_body": "official",
          "media": "subject", "subject": "subject", "user_generated": "user"}


def load(path: str = REGISTRY) -> List[dict]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)["channels"]


def topics_of(text: str) -> List[str]:
    return [t for t, rx in TOPIC_WORDS.items() if re.search(rx, text or "", re.I)]


def jurisdictions_of(text: str) -> List[str]:
    return [j for j, rx in JUR_WORDS.items() if re.search(rx, text or "", re.I)]


def suggest(topics: List[str], jurs: List[str], channels: List[dict] = None) -> List[dict]:
    """Official free channels first, then partial/paid, then aggregators/media; subject self-report last."""
    channels = channels or load()
    rank = {"official": 0, "industry_body": 1, "commercial_aggregator": 2, "media": 3, "user_generated": 4, "subject": 5}
    acc = {"free": 0, "partial": 1, "paid": 2}
    hits = [c for c in channels if set(c["topics"]) & set(topics) and (c["jur"] in jurs or c["jur"] in ("GLOBAL", "ANY") or not jurs)]
    return sorted(hits, key=lambda c: (rank.get(c["kind"], 9), acc.get(c["access"], 9), c["id"]))


def match_sources(sources_text: str, channels: List[dict]) -> List[dict]:
    out = []
    for c in channels:
        keys = [c["id"].split("-", 1)[-1]] + re.split(r"[（）()、，,\s]+", c["name"])
        if any(k and len(k) >= 2 and k.lower() in sources_text.lower() for k in keys):
            out.append(c)
    return out


def check(req: dict, channels: List[dict] = None) -> List[dict]:
    channels = channels or load()
    by_id = {c["id"]: c for c in channels}
    base_jurs = jurisdictions_of(" ".join([req.get("question", ""), req.get("decision", "")]))
    issues = []
    for i, q in enumerate(req.get("sub_questions", [])):
        qid = q.get("id") or f"Q{i + 1}"
        text = q.get("text", "") + " " + " ".join(map(str, q.get("indicators") or []))
        src = " ".join(map(str, q.get("sources") or []))
        tps = topics_of(text)
        jurs = jurisdictions_of(text) or base_jurs
        matched = match_sources(src, channels)
        subject_only = bool(re.search(SUBJECT_WORDS, src)) and not [c for c in matched if c["kind"] != "subject"]
        if subject_only:
            issues.append({"code": "S01", "target": qid, "detail": "只有对方自述或对方提供的材料",
                           "fix": "加一个独立于对方的渠道；对方提供的证书要回到发证机构核验"})
        options = [c for c in suggest(tps, jurs, channels) if c["kind"] in ("official", "industry_body")]
        if options and not [c for c in matched if c["kind"] in ("official", "industry_body")]:
            issues.append({"code": "S02", "target": qid, "detail": "未用一手官方渠道",
                           "fix": "可用：" + "；".join(c["name"] for c in options[:3])})
        fams = {FAMILY.get(c["kind"], c["kind"]) for c in matched}
        if len(matched) >= 2 and len(fams) == 1 and "official" not in fams:
            issues.append({"code": "S03", "target": qid, "detail": "计划来源同源", "fix": "加一个不同来源族的渠道交叉核对"})
        bound = set(tps) & JUR_BOUND_TOPICS
        if bound and jurs and matched and not [c for c in matched if c["jur"] in jurs or c["jur"] in ("GLOBAL", "ANY")]:
            issues.append({"code": "S04", "target": qid, "detail": f"主题 {','.join(sorted(bound))} 属于 {','.join(jurs)}，计划渠道不在该辖区",
                           "fix": "用目标辖区的官方渠道"})
        q["_source_limits"] = [f"{c['name']}：{c['limits']}" for c in matched if c.get("limits")]
    return issues


def render(req: dict) -> str:
    issues = check(req)
    L = ["# 来源地图检查", ""]
    for i, q in enumerate(req.get("sub_questions", [])):
        qid = q.get("id") or f"Q{i + 1}"
        tps = topics_of(q.get("text", "") + " " + " ".join(map(str, q.get("indicators") or [])))
        jurs = jurisdictions_of(q.get("text", "")) or jurisdictions_of(req.get("question", ""))
        sug = suggest(tps, jurs)[:5]
        L.append(f"- **{qid}** {q.get('text', '')[:40]}｜主题 {','.join(tps) or '未识别'}｜建议渠道：" +
                 ("；".join(f"{c['name']}（{c['access']}）" for c in sug) or "无匹配，需人工补充"))
        for lim in q.get("_source_limits", []):
            L.append(f"  - 覆盖局限：{lim}")
    L += ["", f"## 待修正（{len(issues)}）", ""] + [f"- [{x['code']}] {x['target']}：{x['detail']}。{x['fix']}" for x in issues]
    return "\n".join(L) + "\n"
