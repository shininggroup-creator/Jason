"""模型 A（常规住宅价值）与模型 B（水岸住宅价值），以及两模型比较。

原则（与墨尔本 JPIS value.py 相同，思路复用，代码不共享）：
- “合理价格”是模型区间，不是估值；可比成交不足时结论为 insufficient_evidence。
- 不得单凭挂牌价低于区域中位价认定低估：没有 ≥2 笔可比成交时，模型不给出“可能低估”。
- 私人码头的价值只在“存在 + 合法 + 可用”都核实后计入；未核实时计入潜在成本（审批补办、拆除或更换）。
- 未知项不按安全处理：每个未知的关键水岸项都放宽区间，并阻止“可能低估”结论。
ASSUMPTIONS 里的参数均为假设，未用昆州成交校准，交 DeepSeek 复核。
"""
from __future__ import annotations

import statistics

from . import checklist, facility

MODEL_VERSION = "water-v0.1-2026-12-09"

ASSUMPTIONS = {
    "typical_land_sqm": 650,              # 中位价对应的典型地块（墨尔本 JPIS 假设沿用，昆州未校准）
    "land_elasticity": 0.35,              # 地块面积弹性（同上，待 DeepSeek 用昆州成交校准）
    "frontage_elasticity": 0.30,          # 临水岸线长度弹性（假设）
    "typical_frontage_m": 20,             # 典型运河地块岸线（假设）
    "comps_weight": 0.7,                  # 有 ≥2 笔可比成交时可比占 70%，模型占 30%
    "band_pct": 10,                       # 基础区间半宽
    "unknown_band_step_pct": 2.5,         # 每个未知关键水岸项再放宽
    "band_cap_pct": 25,
    "undervalued_ratio": 0.92,            # 预计成交价 / 合理价中值 低于此值才进入“可能低估”候选
    "expensive_ratio": 1.10,
    "pontoon_contingency": (30_000, 120_000),   # 浮桥补办审批、维修或更换（假设，未询价）
    "wall_rebuild_per_m": (2_500, 6_000),       # 护岸墙重建每延米（假设，未询价）
    "nav_constraint_discount_pct": (3, 10),     # 桥梁或水深限制大船时的折价（假设）
    "comp_max_age_days": 730,
    "draft_limit_m": 1.5,                 # 官方最大吃水 ≤ 此值视为限制大船（Redland Aquatic Paradise 为 1.5 m）
}
CRITICAL_WATER_ITEMS = ["W04", "W06", "W08", "W09"]


def _price_ref(rec: dict) -> float | None:
    p = rec.get("price") or {}
    return p.get("hi") or p.get("lo")


def _adj(comp: dict, subj: dict, frontage: bool) -> float:
    a = ASSUMPTIONS
    v = comp["price"]
    if comp.get("land_sqm") and subj.get("land_sqm"):
        v *= (subj["land_sqm"] / comp["land_sqm"]) ** a["land_elasticity"]
    if frontage and comp.get("frontage_m") and subj.get("frontage_m"):
        v *= (subj["frontage_m"] / comp["frontage_m"]) ** a["frontage_elasticity"]
    return v


def _band(expected: float, half_pct: float) -> dict:
    h = half_pct / 100
    return {"expected": round(expected, -3), "low": round(expected * (1 - h), -3), "high": round(expected * (1 + h), -3),
            "half_band_pct": round(half_pct, 1)}


def _verdict(price: float | None, fair: dict | None, n_comps: int, blockers: list) -> tuple[str, str]:
    a = ASSUMPTIONS
    if price is None:
        return "insufficient_evidence", "无公开价格"
    if not fair:
        return "insufficient_evidence", "无模型基准"
    r = price / fair["expected"]
    if r > a["expensive_ratio"]:
        return "expensive", f"价格 / 合理中值 = {r:.2f}"
    if n_comps < 2:
        return "insufficient_evidence", f"可比成交 {n_comps} 笔（<2），不据中位价认定低估；比值 {r:.2f}"
    if r < a["undervalued_ratio"]:
        if blockers:
            return "low_price_possibly_explained", f"比值 {r:.2f}，但未排除：{'、'.join(blockers)}"
        return "possible_undervalued", f"比值 {r:.2f}，关键风险项已核实"
    return "fair", f"比值 {r:.2f}"


def model_a(rec: dict) -> dict:
    """常规住宅：区域独立屋中位价 + 地块面积；可比成交不区分是否临水。"""
    m = rec.get("market") or {}
    median = m.get("suburb_median_house")
    comps = [c for c in (m.get("comps") or []) if c.get("price")]
    model = None
    if median:
        model = median * ((rec.get("land_sqm") or ASSUMPTIONS["typical_land_sqm"]) / ASSUMPTIONS["typical_land_sqm"]) ** ASSUMPTIONS["land_elasticity"]
    fair = None
    if len(comps) >= 2:
        cv = statistics.median(_adj(c, rec, False) for c in comps)
        exp = ASSUMPTIONS["comps_weight"] * cv + (1 - ASSUMPTIONS["comps_weight"]) * (model or cv)
        fair = _band(exp, ASSUMPTIONS["band_pct"])
    elif model:
        fair = _band(model, ASSUMPTIONS["band_pct"] + 5)
    price = _price_ref(rec)
    s = checklist.summary(rec.get("checks"), checklist.MODEL_A_ITEMS)
    blockers = [checklist.NAME[i] for i in s["issue"]]
    v, why = _verdict(price, fair, len(comps), blockers)
    return {"model": "A", "fair": fair, "price": price, "n_comps": len(comps), "verdict": v, "why": why,
            "below_median": bool(price and median and price < median), "risks_seen": s["issue"],
            "contingency": (0, 0)}


def model_b(rec: dict) -> dict:
    """水岸住宅：只用临水可比成交（按地块和岸线调整）；码头、通航、护岸墙、风暴潮单独处理。"""
    a = ASSUMPTIONS
    m = rec.get("market") or {}
    comps = [c for c in (m.get("comps") or []) if c.get("price") and c.get("waterfront")]
    fac = facility.classify(rec.get("facility"))
    s = checklist.summary(rec.get("checks"))
    unknown_crit = [i for i in CRITICAL_WATER_ITEMS if i in s["unknown"]]
    notes, c_lo, c_hi = [], 0, 0

    if fac["label"].startswith("private") and fac["label"] != "private_legal_usable":
        lo, hi = a["pontoon_contingency"]
        if fac["legal"] != "approval_found":
            c_lo, c_hi = c_lo + lo, c_hi + hi
            notes.append(f"浮桥合法性未核实：计潜在成本 ${lo:,}–${hi:,}（补办审批、整改或拆除，假设）")
    wall = rec.get("wall") or {}
    fm = rec.get("frontage_m")
    if wall.get("condition") == "poor" and wall.get("owner") in ("owner", None) and fm:
        lo, hi = a["wall_rebuild_per_m"]
        c_lo, c_hi = c_lo + lo * fm, c_hi + hi * fm
        notes.append(f"护岸墙状况差且责任方为业主或未知：按 {fm} m 计 ${lo * fm:,.0f}–${hi * fm:,.0f}（假设）")
    if wall.get("owner") == "council_levy":
        notes.append("护岸墙由市政府统一维修、业主经差别税率分摊：无一次性大额风险，但持有成本高于普通住宅，未资本化")
    if wall.get("levy_annual"):
        notes.append(f"护岸墙相关年费 / 税率附加约 ${wall['levy_annual']:,}（持有成本，未资本化）")
    nav = rec.get("nav") or {}
    nav_disc = 0.0
    shallow = (nav.get("depth_low_tide_m") is not None and nav["depth_low_tide_m"] < 1.5) or \
              (nav.get("max_draft_m") is not None and nav["max_draft_m"] <= a["draft_limit_m"])
    if nav.get("bridge_free") is False or shallow:
        nav_disc = sum(a["nav_constraint_discount_pct"]) / 2
        notes.append(f"桥梁或低潮水深限制船型：折价约 {nav_disc}%（假设）")
    fl = rec.get("flood") or {}
    if fl.get("storm_tide") == "in" or fl.get("flood_overlay") == "in":
        notes.append("位于风暴潮或洪水覆盖区：影响保险和融资，未量化")

    fair = None
    if len(comps) >= 2:
        cv = statistics.median(_adj(c, rec, True) for c in comps)
        cv *= 1 - nav_disc / 100
        cv -= (c_lo + c_hi) / 2
        half = min(a["band_pct"] + a["unknown_band_step_pct"] * len(unknown_crit), a["band_cap_pct"])
        fair = _band(cv, half)
    blockers = [checklist.NAME[i] for i in s["issue"] if i != "W01"] + \
               [checklist.NAME[i] + "（未知）" for i in unknown_crit]
    price = _price_ref(rec)
    v, why = _verdict(price, fair, len(comps), blockers)
    return {"model": "B", "fair": fair, "price": price, "n_comps": len(comps), "verdict": v, "why": why,
            "facility": fac, "unknown_critical": unknown_crit, "risks_seen": s["issue"] + unknown_crit,
            "contingency": (c_lo, c_hi), "notes": notes, "coverage": s["coverage"]}


def compare(rec: dict) -> dict:
    """两模型对比：B 是否发现新风险、是否纠正 A 的误判低估。"""
    A, B = model_a(rec), model_b(rec)
    new_risks = sorted(set(B["risks_seen"]) - set(A["risks_seen"]))
    return {"id": rec.get("id"), "A": A, "B": B, "new_risks_in_B": new_risks,
            "verdict_changed": A["verdict"] != B["verdict"],
            "A_false_undervalued_flag": A["verdict"] == "possible_undervalued" and B["verdict"] != "possible_undervalued",
            "below_median_only": A["below_median"] and A["n_comps"] < 2}
