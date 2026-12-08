"""Chinese intelligence report from a checked case. Structure: question, bottom line,
key judgments (confidence, evidence ids, independent groups), fact/inference split,
source independence, contradictions, stale items, open corrections, budget & stop, gaps."""
from __future__ import annotations

from collections import defaultdict

from tools.jib.recon.claims import KIND_ZH
from tools.jib.recon.model import independence_groups
from tools.jib.recon.review import brier, run_all

CONF_ZH = {"high": "高", "moderate": "中", "medium": "中", "low": "低"}


def _conf(c):
    v = c.get("confidence")
    if isinstance(v, (int, float)):
        return f"{float(v):.0%}"
    return CONF_ZH.get(str(v).lower(), str(v) or "未给")


def render(case: dict, checks: dict = None) -> str:
    checks = checks or run_all(case)
    groups = independence_groups(case)
    ev = {e["id"]: e for e in case.get("evidence", [])}
    src = {s["id"]: s for s in case.get("sources", [])}
    L = [f"# 情报报告：{case.get('question', '')}", ""]
    L += [f"- 决策用途：{case.get('decision', '未写')}", f"- 信息基准日：{case.get('as_of', '未写')}", ""]
    L += ["## 一、结论先行", ""]
    blocking = {c["target"] for c in checks["corrections"] if c["type"] in ("虚假确定性", "结论无证据", "引用不存在的证据", "忽略矛盾证据")}
    for c in case.get("conclusions", []):
        cited = [x for x in c.get("evidence", []) if x in ev]
        ng = len({groups.get(ev[x]["source"]) for x in cited})
        mark = "（⚠ 未通过一致性检查）" if c.get("id") in blocking else ""
        L.append(f"- **{c.get('id')}** {c.get('text', '')}｜置信度：{_conf(c)}｜依据 {len(cited)} 条，"
                 f"独立来源组 {ng} 个{mark}")
    L += ["", "## 二、证据表（事实与推断分开）", "",
          "| 证据 | 类型 | 内容 | 来源 | 来源组 | 日期 | 时效 |", "|---|---|---|---|---|---|---|"]
    ages = {a["evidence"]: a for a in checks["ages"]}
    order = {"fact": 0, "reported": 1, "inference": 2, "speculation": 3}
    for e in sorted(ev.values(), key=lambda e: (order.get(e.get("kind"), 9), e["id"])):
        s = src.get(e.get("source"), {})
        a = ages.get(e["id"], {})
        L.append(f"| {e['id']} | {KIND_ZH.get(e.get('kind'), '?')} | {e.get('claim', '')[:50]} | "
                 f"{(s.get('publisher') or s.get('title') or '?')[:20]} {s.get('reliability', '')} | "
                 f"{groups.get(e.get('source'), '?')} | {a.get('date') or '—'} | {a.get('status', '')} |")
    L += ["", "## 三、来源独立性", ""]
    members = defaultdict(list)
    for sid, g in groups.items():
        members[g].append(sid)
    multi = {g: m for g, m in members.items() if len(m) > 1}
    L.append(f"共 {len(src)} 个来源，归并为 {len(members)} 个独立来源组。")
    for g, m in sorted(multi.items()):
        names = "、".join((src[x].get("publisher") or src[x].get("title") or x)[:16] for x in m)
        L.append(f"- {g}：{names}（同源或互相引用，只算一个）")
    L += ["", "## 四、矛盾证据", ""]
    cx = [c for c in checks["contradictions"] if c.get("kind") != "假设证据相反"]
    if not cx:
        L.append("未发现。")
    for c in cx:
        st = "已解决：" + c["resolution"] if c.get("status") == "resolved" else "**未解决**"
        L.append(f"- {c['id']} {c['kind']}（{c.get('subject', '')}）：{'、'.join(c['evidence'])}｜{st}")
    bal = checks.get("hypothesis_balance") or {}
    if bal:
        L += ["", "各假设的支持与反对证据（这是竞争性假设分析的正常情况，由 ACH 权衡，不是矛盾）：", ""]
        L += [f"- {h}：支持 {v['for']} 条，反对 {v['against']} 条" for h, v in bal.items()]
    stale = [a for a in checks["ages"] if a["status"] in ("过期", "无日期", "日期晚于基准日")]
    L += ["", "## 五、时效问题", ""]
    L += [f"- {a['evidence']}：{a['status']}" + (f"（{a['age_days']} 天）" if a.get("age_days") is not None else "")
          for a in stale] or ["无。"]
    L += ["", "## 六、待修正事项", ""]
    L += [f"- [{c['type']}] {c['target']}：{c['fix']}（{c['detail']}）" for c in checks["corrections"]] or ["无。"]
    st = checks["stop"]
    L += ["", "## 七、过程与预算", "",
          f"- 记录步数 {st['steps']}，停止点：{st['stop_at'] or '未触发'}（{st['reason']}）",
          f"- 停止点之后的多余步数：{st['over_analysis_steps']}",
          f"- 过程日志中新增的独立来源组：{st['independent_groups']}"]
    if case.get("predictions"):
        b = brier(case["predictions"])
        L.append(f"- 预测复盘：已结算 {b['n']} 条，Brier {b['brier']}")
    gaps = case.get("gaps") or []
    L += ["", "## 八、信息缺口与改变判断的条件", ""]
    L += [f"- {g}" for g in gaps] or ["- 未填写（报告不完整）"]
    return "\n".join(L) + "\n"
