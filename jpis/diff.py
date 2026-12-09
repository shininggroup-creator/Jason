"""昨日与今日比较：排名变化、新进/退出前列、重大机会提醒。纯确定性计算，不调用 AI。"""
from __future__ import annotations

MAJOR_TAG = "真实成交价值明显高于建议买入价"


def _key(a: dict) -> str:
    return a.get("property_id") or a["address"]


def compare_rankings(prev: list[dict], cur: list[dict], top_n: int = 10, watch: dict | None = None) -> dict:
    """prev / cur 为按名次排好的分析结果（含 address、prop_type、prices、score）。按类型分别比较。
    watch：今天仍在库、但因销售状态（Under Offer/Contract/待核实）不进主名单的 {property_id: 状态}。
    这些房源从名单移出不是市场下架，单列为 to_watch，不计入 gone / left_top。"""
    watch = watch or {}
    out = {}
    for t in ("house", "townhouse", "apartment"):
        p = [a for a in prev if a.get("prop_type", "house") == t]
        c = [a for a in cur if a.get("prop_type", "house") == t]
        pr = {_key(a): i + 1 for i, a in enumerate(p)}
        cr = {_key(a): i + 1 for i, a in enumerate(c)}
        entered = [a["address"] for a in c[:top_n] if pr.get(_key(a), 10**6) > top_n]
        left = [a["address"] for a in p[:top_n] if cr.get(_key(a), 10**6) > top_n and _key(a) not in watch]
        moves = []
        for a in c[:top_n]:
            k = _key(a)
            if k in pr and pr[k] != cr[k]:
                moves.append((a["address"], pr[k], cr[k]))
        out[t] = {"entered_top": entered, "left_top": left, "moves": moves,
                  "new_listings": [a["address"] for a in c if _key(a) not in pr],
                  "gone": [a["address"] for a in p if _key(a) not in cr and _key(a) not in watch],
                  "to_watch": [a["address"] for a in p if _key(a) not in cr and _key(a) in watch]}
    return out


def price_changes(prev: list[dict], cur: list[dict]) -> list[dict]:
    pm = {_key(a): a for a in prev}
    res = []
    for a in cur:
        b = pm.get(_key(a))
        if not b:
            continue
        g0, g1 = (b.get("prices") or {}).get("guide_high"), (a.get("prices") or {}).get("guide_high")
        if g0 and g1 and abs(g1 - g0) >= 1000:
            res.append({"address": a["address"], "from": g0, "to": g1, "pct": round((g1 - g0) / g0 * 100, 1)})
    return res


def major_alerts(cur: list[dict], budget: float) -> list[str]:
    """重大机会：独立核对通过且成交价值明显高于建议买入价；或降价后预计成交价低于建议买入上限。只提示，不做任何联系或出价。"""
    out = []
    for a in cur:
        pr = a.get("prices") or {}
        tags = a.get("tags") or []
        if (pr.get("guide_low") or 0) > budget:
            continue
        exp, walk = pr.get("expected_sale"), pr.get("walk_away") or pr.get("fair_mid")
        if MAJOR_TAG in tags and exp and walk and exp <= walk:
            out.append(f"{a['address']}：可比成交价值约 {pr.get('comps_value'):,.0f}，高于建议买入上限 {pr.get('suggested_max'):,.0f}，预计成交 {exp:,.0f} 不高于建议放弃价 {walk:,.0f}（已独立核对）")
        elif any(t.startswith("降价") for t in tags) and pr.get("expected_sale") and pr.get("suggested_max") \
                and pr["expected_sale"] <= pr["suggested_max"]:
            out.append(f"{a['address']}：降价后预计成交 {pr['expected_sale']:,.0f} ≤ 建议买入上限 {pr['suggested_max']:,.0f}")
    return out


def render(cmp: dict, changes: list[dict], alerts: list[str], prev_day: str | None) -> list[str]:
    L = [f"### 与上一期（{prev_day or '无'}）比较"]
    if prev_day is None:
        return L + ["- 没有上一期数据，今天是基线。"]
    lab = {"house": "独立屋", "townhouse": "联排", "apartment": "公寓"}
    for t, d in cmp.items():
        if not any(d.values()):
            continue
        L.append(f"- **{lab[t]}**：新房源 {len(d['new_listings'])} 套，消失（可能已售或撤盘）{len(d['gone'])} 套；"
                 f"新进前 10：{'、'.join(d['entered_top']) or '无'}；跌出前 10：{'、'.join(d['left_top']) or '无'}。")
        if d.get("to_watch"):
            L.append(f"  - 转入观察名单 {len(d['to_watch'])} 套（销售状态为 Under Offer/Under Contract 或待核实，不是市场下架）："
                     + "、".join(d["to_watch"][:8]) + ("等" if len(d["to_watch"]) > 8 else ""))
        for addr, a, b in d["moves"][:5]:
            L.append(f"  - {addr}：第 {a} → 第 {b} 名")
    for x in changes:
        L.append(f"- 价格变动：{x['address']} 指导价上限 {x['from']:,.0f} → {x['to']:,.0f}（{x['pct']:+}%）")
    if len(L) == 1:
        L.append("- 与上一期相比，房源、排名和价格都没有变化。")
    L.append("### 重大机会提醒")
    L += [f"- {x}" for x in alerts] or ["- 今天没有达到提醒标准的房源。"]
    return L
