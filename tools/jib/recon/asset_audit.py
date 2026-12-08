"""Phase 1/2/4: per-card profile, eight-stage mapping, relation matrix.

python3 -m tools.jib.recon.asset_audit --index skill_index.json --backup normalized.jsonl \
    --votes recon_rows.json --out-private profiles.json --out-public catalog.md

Input files are private (they hold note ids and card text); only the public
catalog (ids, names, stages, flags; no body text, no note ids) is meant for the repo.
Every relation produced here is THEORETICAL (text-derived) until tested.
"""
from __future__ import annotations

import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import json
import re
from collections import Counter, defaultdict
from typing import Dict, List

from tools.jib.core.dedup import jaccard, ngrams, normalize_text
from tools.jib.zh_cli import zh_json

STAGES = [
    ("S1", "情报需求", r"情报需求|关键问题|决策者|问题界定|界定问题|情报问题|PIR|KIQ|requirement|问题拆解|问题树|需求分析|提问"),
    ("S2", "情报收集", r"搜索|检索|查询|OSINT|开源|来源地图|数据库|注册信息|工商|whois|域名|存档|archive|社交媒体|访谈|采访|专利|卫星|影像|地理定位|收集|采集|爬取|公开记录|财报|年报|招聘"),
    ("S3", "情报处理", r"整理|归档|翻译|时间线|结构化|提取|去重|清洗|元数据|编码|标注|摘要|笔记|分类|数据处理"),
    ("S4", "情报鉴别", r"核实|核查|验证|来源评级|可信度|可靠性|真伪|伪造|溯源|反向图片|欺骗|交叉|独立来源|Admiralty|事实核查|fact.?check|谣言|虚假|篡改|辨别"),
    ("S5", "情报分析", r"ACH|竞争性假设|假设|因果|基率|贝叶斯|模式|网络分析|关联|偏差|推理|统计|相关性|归因|结构化分析|对比分析|谬误"),
    ("S6", "情报研判", r"预测|预警|情景|概率|置信|判断|估计|指标|红队|魔鬼代言|决策|研判|不确定性|超级预测"),
    ("S7", "情报输出", r"报告|简报|BLUF|写作|表达|可视化|沟通|呈现|结论先行|置信度用语|汇报"),
    ("S8", "反馈进化", r"复盘|失败|教训|校准|Brier|事后|回顾|评估效果|改进|反馈|学习曲线|错误分析|情报失误"),
]
STAGE_NAMES = {k: n for k, n, _ in STAGES}

# Theoretical tendencies used for potential-conflict detection.
TENDENCY = {
    "more_doubt": r"怀疑|欺骗|反欺骗|魔鬼代言|红队|证伪|不要轻信|太容易得到|反面|质疑|D&D",
    "more_search": r"穷尽|全面收集|多来源|更多信息|继续搜|扩大检索|交叉核实|每一条",
    "stop_decide": r"停止|足够好|满意即可|satisfic|信息价值|边际|截止|时限|先下结论|够用|决策时点",
    "base_rate": r"基率|基础概率|先验|base rate|外部视角",
    "independence": r"独立来源|回声|同一源头|重复计|循环报告|circular",
    "certainty_lang": r"置信度|概率用语|估计性语言|estimative|可能性用语",
}

STEP_RE = re.compile(r"【(步骤|识别清单|操作|流程|方法)[^】]*】")
NUM_LINE = re.compile(r"^\s*(\d+[\.．、]|[-•])\s*\S", re.M)
FORMULA_RE = re.compile(r"[=＝]\s*[\w(（]|公式|×|÷|/\s*\d")
YEAR_RE = re.compile(r"(?<!\d)(19[5-9]\d|20[0-2]\d)(?!\d)")
URL_RE = re.compile(r"https?://[^\s）)｜|，,]+")
SK_RE = re.compile(r"SK-(?:JHS-)?\d{3}")
TIME_SENSITIVE = re.compile(r"(目前|当前|现行|最新|截至|今年)[^。\n]{0,20}\d|(价格|费率|税率|市场份额|用户数|估值|汇率|罚款|门槛)[^。\n]{0,10}\d")
VOLATILE_TOPIC = re.compile(r"搜索|检索|存档|Wayback|反向图片|WHOIS|RDAP|DNS|域名|OSINT|AIS|ADS-B|\bIP\b|ASN|账号|深度伪造|VPN|"
                            r"数据经纪|ELA|C2PA|水印|OAuth|指纹|Cookie|响应头|制裁|监管|游说|登记|公共记录|证书|(?-i:\bTor\b)|CDN|"
                            r"代理|BGP|恶意软件|钓鱼|邮件|招聘|船舶|航班|卫星|(?-i:\bAI\b)|生成式", re.I)
LIMIT_HEAD = re.compile(r"【[^】]*(边界|局限|失效|不适用|反面|常见错误|误用)[^】]*】")


def _count(rx: str, text: str) -> int:
    return len(re.findall(rx, text, flags=re.I))


def stage_scores(title: str, body: str) -> Dict[str, int]:
    return {k: 3 * _count(rx, title) + _count(rx, body) for k, _, rx in STAGES}


def map_stages(scores: Dict[str, int], min_score: int = 3) -> List[str]:
    top = max(scores.values()) if scores else 0
    if top < min_score:
        return []
    return [k for k, v in sorted(scores.items(), key=lambda x: -x[1]) if v >= max(min_score, top * 0.5)]


PROG_RE = re.compile(r"公式|[=＝]\s*[\w(（\d]|阈值|评分|打分|分级|[A-F]\s*[-—~～]\s*[A-F]|[1-6]\s*[-—~～]\s*[1-6]|判定规则|如果.{0,20}则|检查清单|清单")


def programmable(body: str) -> bool:
    """Can the method become a tool: explicit rules, scales, thresholds or formulas."""
    return len(PROG_RE.findall(body)) >= 2


def strip_related(body: str) -> str:
    """Body without the related-card / self-test tail, so references are real step dependencies."""
    return re.split(r"【(相关技能卡|相关|自测题)[^】]*】", body)[0]


def executability(body: str) -> str:
    """exec: has a step/checklist section with >=3 items or a formula; partial: list items only; theory."""
    has_steps = bool(STEP_RE.search(body))
    items = len(NUM_LINE.findall(body))
    if (has_steps and items >= 3) or (FORMULA_RE.search(body) and items >= 2):
        return "exec"
    if items >= 3:
        return "partial"
    return "theory"


def source_profile(card: dict, body: str) -> dict:
    head = body[:600]
    urls = URL_RE.findall(body)
    src_field = card.get("sources")
    if isinstance(src_field, list):
        urls += [s for s in src_field if s.startswith("http")]
    m = re.search(r"来源[：:]\s*([^｜|\n]+)", head)
    src_text = m.group(1).strip() if m else ""
    wiki = bool(re.search(r"wikipedia|维基", src_text + " ".join(urls), re.I))
    named = len(re.findall(r"《[^》]+》|\([^)]*\d{4}[^)]*\)|（[^）]*\d{4}[^）]*）", src_text))
    m2 = re.search(r"核对状态[：:]\s*([^｜|\n]+)", head)
    check = m2.group(1).strip() if m2 else (card.get("source_check_status") or "unknown")
    m3 = re.search(r"可信度[：:]\s*([^｜|\n]+)", head)
    cred = m3.group(1).strip() if m3 else (card.get("evidence_grade") or "unknown")
    return {
        "source_text": src_text[:120],
        "url_count": len(set(urls)),
        "wiki_only": wiki and named == 0,
        "named_refs": named,
        "check_status": check[:60],
        "credibility": cred[:40],
        "summary_only": bool(re.search(r"总结|未全读|未读原文|AI 总结", check)),
    }


def timeliness(body: str, name: str = "") -> dict:
    """Topic-based: cards that depend on online tools, platforms or regulations go stale;
    history and principles do not. Numeric/wording hits alone proved unreliable (spot check)."""
    years = [int(y) for y in YEAR_RE.findall(body)]
    ts = len(TIME_SENSITIVE.findall(body))
    latest = max(years) if years else None
    volatile = bool(VOLATILE_TOPIC.search(name))
    if volatile and (latest is None or latest < 2025):
        risk = "high"
    elif volatile or ts >= 2:
        risk = "medium"
    else:
        risk = "low"
    return {"latest_year": latest, "time_sensitive_terms": ts, "volatile_topic": volatile, "staleness_risk": risk}


def quality_flags(card: dict, body: str, src: dict) -> List[str]:
    f = []
    if len(body) < 800:
        f.append("正文过短")
    if not card.get("applicability") or card.get("applicability") == "unknown":
        f.append("缺适用条件")
    fc = card.get("failure_conditions") or ""
    if not LIMIT_HEAD.search(body) and (fc in ("", "unknown") or
                                        not re.search(r"不适用|失效|无效|局限|不能|误用|过度|边界|不保证", fc)):
        f.append("缺失效条件")
    if src["url_count"] == 0 and src["named_refs"] == 0 and not src["source_text"]:
        f.append("无来源")
    if src["wiki_only"]:
        f.append("仅维基来源")
    if src["summary_only"]:
        f.append("仅依据总结")
    if "自测题" not in body and card.get("format") == "old":
        f.append("缺自测题")
    return f


def build_profiles(index: dict, backup: Dict[str, dict], votes: List[dict], min_votes: int = 1) -> List[dict]:
    cards = {c["skill_id"]: c for c in index["cards"]}
    out = []
    for v in votes:
        if v.get("votes", 0) < min_votes:
            continue
        c = cards.get(v["sid"])
        if not c:
            continue
        body = (backup.get(c.get("note_id")) or {}).get("content", "")
        title = c.get("title") or c.get("name_zh", "")
        sc = stage_scores(title + " " + c.get("name_zh", ""), body)
        src = source_profile(c, body)
        tend = {k: _count(rx, body) for k, rx in TENDENCY.items()}
        refs = sorted(set(SK_RE.findall(strip_related(body))) - {c["skill_id"]})
        out.append({
            "sid": c["skill_id"], "name_zh": c.get("name_zh", ""), "name_en": c.get("name_en", ""),
            "tier": {3: "高度一致", 2: "核心"}.get(v["votes"], "广义"), "votes": v["votes"],
            "format": c.get("format"), "length": len(body),
            "stages": map_stages(sc), "stage_scores": sc,
            "executability": executability(body), "programmable": programmable(body),
            "source": src, "timeliness": timeliness(body, c.get("name_zh", "") + " " + c.get("name_en", "")),
            "flags": quality_flags(c, body, src),
            "related": sorted(set(c.get("related") or [])), "body_refs": refs,
            "tendency": tend,
        })
        out[-1]["_body"] = body
        out[-1]["_kw"] = {normalize_text(k) for k in (c.get("keywords") or []) if k}
    _duplicates(out)
    for p in out:
        p.pop("_body", None)
        p.pop("_kw", None)
    return out


def _duplicates(profiles: List[dict], thresh: float = 0.30) -> None:
    """Capability overlap: body 3-gram Jaccard is <=0.16 for every pair (no copy-paste),
    so overlap is measured on the retrieval keyword sets plus body 3-grams, max of both."""
    body = {p["sid"]: ngrams(normalize_text(p["_body"])) for p in profiles}
    kw = {p["sid"]: p["_kw"] for p in profiles}
    grams = body
    ids = list(grams)
    for p in profiles:
        p["overlaps"] = []
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            j = max(jaccard(body[a], body[b]), jaccard(kw[a], kw[b]) if kw[a] and kw[b] else 0.0)
            if j >= thresh:
                for x, y in ((a, b), (b, a)):
                    next(p for p in profiles if p["sid"] == x)["overlaps"].append([y, round(j, 3)])


def relation_matrix(profiles: List[dict]) -> List[dict]:
    """Theoretical relations among cards: dependency (body cites the other card as a step),
    complement (linked, different primary stage), potential conflict (opposed tendencies,
    same stage). All flagged status='理论'."""
    by = {p["sid"]: p for p in profiles}
    rels = []
    seen = set()
    for p in profiles:
        for r in set(p["related"]) | set(p["body_refs"]):
            if r not in by or (p["sid"], r) in seen:
                continue
            seen.add((p["sid"], r))
            q = by[r]
            kind = "依赖" if r in p["body_refs"] else "互补"
            if kind == "互补" and p["stages"][:1] == q["stages"][:1]:
                kind = "同环节关联"
            rels.append({"a": p["sid"], "b": r, "type": kind, "status": "理论"})
    pairs = [("more_doubt", "stop_decide"), ("more_search", "stop_decide"), ("more_doubt", "base_rate")]
    for i, p in enumerate(profiles):
        for q in profiles[i + 1:]:
            if not set(p["stages"][:2]) & set(q["stages"][:2]):
                continue
            for x, y in pairs:
                if (p["tendency"][x] >= 3 and q["tendency"][y] >= 3 and q["tendency"][x] < 2) or \
                   (q["tendency"][x] >= 3 and p["tendency"][y] >= 3 and p["tendency"][x] < 2):
                    rels.append({"a": p["sid"], "b": q["sid"], "type": "潜在冲突", "axis": f"{x}↔{y}", "status": "理论"})
                    break
    return rels


def summarize(profiles: List[dict], rels: List[dict]) -> dict:
    stage_cov = defaultdict(lambda: Counter())
    for p in profiles:
        for s in p["stages"][:2]:
            stage_cov[s][p["tier"]] += 1
            stage_cov[s]["exec" if p["executability"] == "exec" else "non_exec"] += 1
    return {
        "n": len(profiles),
        "tiers": Counter(p["tier"] for p in profiles),
        "executability": Counter(p["executability"] for p in profiles),
        "programmable": sum(p["programmable"] for p in profiles),
        "flags": Counter(f for p in profiles for f in p["flags"]),
        "staleness": Counter(p["timeliness"]["staleness_risk"] for p in profiles),
        "unmapped": [p["sid"] for p in profiles if not p["stages"]],
        "stage_coverage": {k: dict(v) for k, v in sorted(stage_cov.items())},
        "relations": Counter(r["type"] for r in rels),
        "overlap_pairs": sum(len(p["overlaps"]) for p in profiles) // 2,
    }


def to_markdown(profiles: List[dict], summ: dict) -> str:
    L = ["| 编号 | 名称 | 层级 | 主环节 | 操作性 | 可程序化 | 时效风险 | 质检标记 |", "|---|---|---|---|---|---|---|---|"]
    ex = {"exec": "有步骤", "partial": "半结构", "theory": "理论"}
    tl = {"low": "低", "medium": "中", "high": "高"}
    order = {"高度一致": 0, "核心": 1, "广义": 2}
    for p in sorted(profiles, key=lambda p: (order[p["tier"]], p["sid"])):
        st = "、".join(STAGE_NAMES[s] for s in p["stages"][:2]) or "未映射"
        L.append(f"| {p['sid']} | {p['name_zh'][:28]} | {p['tier']} | {st} | {ex[p['executability']]} | {'是' if p['programmable'] else '否'} | "
                 f"{tl[p['timeliness']['staleness_risk']]} | {'、'.join(p['flags']) or '—'} |")
    return "\n".join(L) + "\n"


def load_backup(path: str) -> Dict[str, dict]:
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            out[d["note_id"]] = d
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", required=True, help="技能索引文件")
    ap.add_argument("--backup", required=True, help="知识备份文件")
    ap.add_argument("--votes", required=True, help="投票结果文件")
    ap.add_argument("--out-private", required=True, help="私有输出目录")
    ap.add_argument("--out-public", help="公开输出路径")
    a = ap.parse_args(argv)
    index = json.load(open(a.index, encoding="utf-8"))
    profiles = build_profiles(index, load_backup(a.backup), json.load(open(a.votes, encoding="utf-8")))
    rels = relation_matrix(profiles)
    summ = summarize(profiles, rels)
    json.dump({"profiles": profiles, "relations": rels, "summary": summ},
              open(a.out_private, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=dict)
    if a.out_public:
        open(a.out_public, "w", encoding="utf-8").write(to_markdown(profiles, summ))
    print(zh_json(summ, ensure_ascii=False, default=dict))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
