"""JPIS 性价比、价格与升值潜力引擎（JPIS-PRIORITY-002）。

核心三项：价格（是否偏贵）、性价比（同样的钱买到多少土地和地段）、涨幅（5/10/20 年情景与历史抗跌）。
原则：
- 所有“合理价格”都是模型区间，不是估值；没有可比成交时明确标注，置信度下调。
- 每平方米土地价格只用来筛选：地段、规划、地块形状和可用面积未核实前，不据此下结论。
- 预测是情景，不是保证；缺失数据按 0 分计入并降低可信度，不推算高分。
- 重大风险（法律、产权、规划、洪水、山火、结构）单独否决，不被高分抵消。
数学模型的参数在 ASSUMPTIONS 中集中列出，供 DeepSeek 复核与调整。
"""
from __future__ import annotations

import math

from tools.mel_property import costs
from tools.mel_property import scoring as sc

MODEL_VERSION = "v2-2026-12-08"

WEIGHTS_V2 = dict(sc.WEIGHTS)  # 价格 25 / 升值潜力 25 / 土地性价比 20 / 历史抗跌 15 / 流动性 10 / 租金持有 5
DIM_LABEL = {"price_value": "价格", "growth_potential": "升值潜力", "land_value": "土地性价比",
             "history_resilience": "历史抗跌", "liquidity": "流动性", "yield_cost": "租金/持有"}

ASSUMPTIONS = {
    "typical_land_sqm": 650,          # 郊区中位价对应的典型地块面积（假设，未逐区核实）
    "land_elasticity": 0.35,          # 地块面积对价格的弹性（经验假设；DeepSeek 建议 0.45–0.5，待 VG 成交数据校准后再定）
    "fair_band_pct": (10, 15),        # 合理价格区间半宽：有/无可比成交
    "building_residual": (120_000, 300_000),  # 旧独立屋建筑残值区间（假设，未见房屋状况）
    "reno_cost": (30_000, 90_000),    # 外观及厨卫翻新区间（假设，未验房）
    "auction_premium_pct": 5,         # 拍卖成交高于指导价上限的假设
    "long_run_cagr": 4.5,             # 墨尔本独立屋长期名义年化锚（2002–2026 ABS 中位价约 5.6%，取保守值）
    "cagr_bounds": (1.0, 7.0),        # DeepSeek 复核建议（2026-12-08）
    "scenario_spread": (-3.0, 2.0),   # 悲观 = 基准 −3 个百分点；乐观 = 基准 +2 个百分点
    "cpi_pct": 3.0,
    "selling_pct": 3.0,               # 中介佣金 + 营销 + 法律（DeepSeek 复核建议 3%–3.5%）
    "stress_dd_multiplier": 1.5,      # 下行情景 = 历史最大回撤 × 1.5（至少 10%）；DeepSeek 建议 1.0，未采纳：郊区历史只有 10 年，没覆盖 1990 年代衰退
    "mature_median": 1_200_000,       # A 类“优质成熟区”中位价门槛
    "growth_median_max": 1_100_000,   # B 类“增长潜力区”中位价上限
    "undervalued_ratio": 0.92,        # 预计成交价 / 合理价中值 低于此值视为“可能低估”
}

CONF = {"price_value": 0.45, "growth_potential": 0.5, "land_value": 0.5,
        "history_resilience": 0.55, "liquidity": 0.6, "yield_cost": 0.5}


def clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def purchase_estimate(lo: float | None, hi: float | None, method: str = "") -> tuple[float | None, str]:
    """预计购入价：指导价上限；拍卖再加假设溢价。指导价不是成交价。"""
    base = hi or lo
    if base is None:
        return None, "无指导价"
    if "auction" in (method or "").lower():
        p = base * (1 + ASSUMPTIONS["auction_premium_pct"] / 100)
        return round(p, -3), f"拍卖：指导价上限 +{ASSUMPTIONS['auction_premium_pct']}%（假设）"
    return round(base, -3), "私售：按指导价上限"


def expected_price(median: float, land_sqm: float | None) -> float:
    """按郊区中位价和地块面积调整的模型预期价（不是估值）。"""
    a = ASSUMPTIONS
    if not land_sqm:
        return median
    return median * (land_sqm / a["typical_land_sqm"]) ** a["land_elasticity"]


def fair_range(median: float, land_sqm: float | None, n_comps: int = 0, comps: dict | None = None) -> dict:
    """合理价格区间。有中介价格说明里的可比成交（≥2 套）时：可比成交 70% + 郊区模型 30%（可比成交由卖方中介挑选，不全信）。"""
    model = expected_price(median, land_sqm)
    if comps and comps.get("n", 0) >= 2:
        exp = 0.7 * comps["expected"] + 0.3 * model
        half = (ASSUMPTIONS["fair_band_pct"][0] if comps["n"] >= 3 else 12.5) / 100
        return {"expected": round(exp, -3), "low": round(exp * (1 - half), -3), "high": round(exp * (1 + half), -3),
                "basis": f"价格说明中的可比成交 {comps['n']} 套（按土地面积调整后中位 ${comps['expected']:,.0f}，离散 {comps['spread']}%）"
                         f"占 70%，郊区模型占 30%", "comps": comps, "model": round(model, -3)}
    half = ASSUMPTIONS["fair_band_pct"][0 if n_comps >= 3 else 1] / 100
    return {"expected": round(model, -3), "low": round(model * (1 - half), -3), "high": round(model * (1 + half), -3),
            "basis": f"可比成交 {n_comps} 套" if n_comps >= 3 else "无足够可比成交，仅用郊区中位价 + 地块面积模型，非估值",
            "model": round(model, -3)}


def land_metrics(price: float, land_sqm: float | None, median: float) -> dict:
    a = ASSUMPTIONS
    if not land_sqm:
        return {"ppsqm": None, "note": "土地面积缺失"}
    ppsqm = price / land_sqm
    sub_ppsqm = median / a["typical_land_sqm"]
    b_lo, b_hi = a["building_residual"]
    lv = (max(price - b_hi, 0), max(price - b_lo, 0))
    return {"ppsqm": round(ppsqm), "suburb_ppsqm": round(sub_ppsqm), "ppsqm_rel": round(ppsqm / sub_ppsqm, 2),
            "land_value_range": (round(lv[0], -3), round(lv[1], -3)),
            "land_share_range": (round(lv[0] / price * 100), round(lv[1] / price * 100)),
            "note": "土地价值 = 购入价 − 建筑残值假设；实际可用面积、形状、规划未核实"}


def base_cagr(suburb_cagr10: float | None) -> tuple[float, str]:
    a = ASSUMPTIONS
    if suburb_cagr10 is None:
        return a["long_run_cagr"], "无郊区历史，用墨尔本长期锚"
    g = 0.5 * suburb_cagr10 + 0.5 * a["long_run_cagr"]
    return round(clamp(g, *a["cagr_bounds"]), 2), "郊区 10 年年化与墨尔本长期锚各半（避免直接外推历史）"


def returns(price: float, cagr_base: float, annual_hold: float, years=(5, 10, 20)) -> dict:
    """现金买入情景：资本增值金额、年化、扣除通胀和持有/出售成本后的净收益。持有成本按实际值不变（名义随 CPI 增长）。"""
    a = ASSUMPTIONS
    up = costs.upfront_costs(price)
    total_cost = up["total_outlay"]
    pess, opt = a["scenario_spread"]
    scen = {"悲观": max(cagr_base + pess, -1.0), "基准": cagr_base, "乐观": cagr_base + opt}
    out = {"price": price, "upfront_extra": up["total_extra"], "total_cost": total_cost, "annual_hold": round(annual_hold),
           "scenarios": {}}
    infl = 1 + a["cpi_pct"] / 100
    for name, g in scen.items():
        rows = {}
        for n in years:
            v = price * (1 + g / 100) ** n
            sale_net = v * (1 - a["selling_pct"] / 100)
            hold_nom = sum(annual_hold * infl ** t for t in range(n))
            net_nom = sale_net - total_cost - hold_nom
            net_real = sale_net / infl ** n - total_cost - annual_hold * n
            rows[n] = {"value": round(v, -3), "gain": round(v - price, -3), "cagr": round(g, 2),
                       "net_nominal": round(net_nom, -3), "net_real": round(net_real, -3)}
        out["scenarios"][name] = rows
    return out


def stress(price: float, total_cost: float, lvr: float = 0.8) -> list[dict]:
    a = ASSUMPTIONS
    res = []
    for d in (10, 20, 30):
        v = price * (1 - d / 100)
        res.append({"drop_pct": d, "value": round(v, -3), "loss_if_sold": round(v * (1 - a["selling_pct"] / 100) - total_cost, -3),
                    "equity_at_lvr": round(v - price * lvr, -3)})
    return res


def reward_risk(base10_net_nominal: float, price: float, total_cost: float, maxdd_pct: float | None) -> dict:
    a = ASSUMPTIONS
    dd = max(abs(maxdd_pct or 0) * a["stress_dd_multiplier"], 10.0)
    downside = price * dd / 100 + (total_cost - price) + price * (1 - dd / 100) * a["selling_pct"] / 100
    return {"downside_pct": round(dd, 1), "downside": round(downside, -3),
            "ratio": round(base10_net_nominal / downside, 2) if downside > 0 else None}


def loan_view(price: float, total_cost: float, annual_hold: float, value10: float, lvr: float = 0.8,
              rate_pct: float = 7.0, rent_wk: float | None = None, term: int = 30) -> dict:
    """自住 + 贷款视角（名义值，简化）：首期现金、月供、与租房相比的每年净成本、10 年后权益与现金回报。"""
    a = ASSUMPTIONS
    loan = price * lvr
    cash_in = total_cost - loan
    r = rate_pct / 100 / 12
    n = term * 12
    pmt = loan * r / (1 - (1 + r) ** -n) if r else loan / n
    bal10 = loan * (1 + r) ** 120 - pmt * ((1 + r) ** 120 - 1) / r if r else loan - pmt * 120
    rb = (rate_pct + 3) / 100 / 12
    pmt_buf = loan * rb / (1 - (1 + rb) ** -n)
    rent = (rent_wk or 0) * 52
    interest_y1 = loan * rate_pct / 100
    net_vs_rent = interest_y1 + annual_hold - rent  # 正数 = 比租同区房子每年多花（利息+持有成本−省下的租金）
    paid10 = cash_in + (pmt * 12 + annual_hold - rent) * 10
    equity10 = value10 * (1 - a["selling_pct"] / 100) - bal10
    return {"lvr": lvr, "rate_pct": rate_pct, "loan": round(loan, -3), "cash_in": round(cash_in, -3),
            "lmi": "无（贷款比例 ≤ 80%）" if lvr <= 0.8 else "需要 LMI，另计",
            "monthly_pi": round(pmt), "monthly_pi_buffer": round(pmt_buf), "interest_y1": round(interest_y1, -2),
            "rent_saved": round(rent, -2), "net_cost_vs_rent_y1": round(net_vs_rent, -2),
            "equity10": round(equity10, -3), "cash_paid10": round(paid10, -3), "gain10": round(equity10 - paid10, -3),
            "note": "名义值；省下的房租按同区独立屋中位周租不变估算；利率按假设，以银行报价为准"}


def classify(sub: dict, ratio: float | None) -> tuple[str, str]:
    """A：优质成熟区中可能被低估；B：增长潜力区中土地性价比高。便宜本身不算机会。"""
    a = ASSUMPTIONS
    med = sub["median"]
    if med >= a["mature_median"]:
        if ratio is not None and ratio < a["undervalued_ratio"]:
            return "A", "成熟区，指导价低于模型预期；低估原因（装修旧/挂牌策略）待核实"
        return "A-观察", "成熟区，但价格未见明显折让"
    if med <= a["growth_median_max"]:
        ev = []
        if sub.get("train") == "Y" and (sub.get("cagr10") or 0) >= 4.0:
            ev.append(f"有火车站且 10 年年化 {sub['cagr10']}%")
        if (sub.get("infra") or 0) >= 0.55:
            ev.append("在建/规划交通项目（NEL、SRL、Metro Tunnel 等，状态待核实）")
        if ev:
            return "B", "；".join(ev)
        return "B-证据不足", "价格较低，但缺少交通/就业/基础设施增长的实据"
    return "中间", "中位价介于两类之间"


def subscores(listing: dict, sub: dict, rng: dict, land: dict, rr: dict | None) -> tuple[dict, dict, list]:
    s, c, flags = {}, dict(CONF), []
    ratio = listing.get("ratio")
    s["price_value"] = None if ratio is None else clamp(0.5 + (1 - ratio) * 2.5)
    if rng["basis"].startswith("无足够"):
        c["price_value"] = 0.35
        flags.append("缺可比成交")
    s["growth_potential"] = None if sub.get("growth") is None else clamp(0.75 * sub["growth"] + 0.25 * (sub.get("infra") or 0))
    if land.get("ppsqm") is None:
        s["land_value"] = None
    else:
        s["land_value"] = clamp(0.5 * listing["land_pct"] + 0.5 * clamp(0.5 + (1 - land["ppsqm_rel"]) * 1.5))
        flags.append("地块形状/可用面积未核实")
    s["history_resilience"] = sub.get("resilience")
    if sub.get("years") and not str(sub["years"]).startswith(("1996", "1997", "1998", "1999", "200")):
        c["history_resilience"] = 0.45
        flags.append("历史仅 10 年")
    s["liquidity"] = sub.get("liquidity")
    s["yield_cost"] = sub.get("yield_cost")
    return s, c, flags


def analyze(listing: dict, sub: dict, neighbour: tuple[str, float] | None = None, vetoes: dict | None = None,
            n_comps: int = 0, finance: dict | None = None, budget: float | None = None, comps: dict | None = None,
            prop_type: str = "house", extra: dict | None = None, citations: list | None = None,
            checks: list | None = None, price_drop_pct: float | None = None) -> dict:
    """单套房屋完整分析。listing 需含 lo/hi/sale_method/land_sqm/land_pct；sub 需含 median 等郊区字段。"""
    price, pnote = purchase_estimate(listing.get("lo"), listing.get("hi"), listing.get("sale_method", ""))
    land_sqm = float(listing["land_sqm"]) if listing.get("land_sqm") else None
    tflags = []
    if prop_type == "house":
        rng = fair_range(sub["median"], land_sqm, n_comps, comps)
    else:  # 联排 / 公寓：不用 unit 中位价代替估值；只有独立成交（≥2 笔）才估值，否则价格维度缺失、可信度下降
        sub = dict(sub)
        if sub.get("unit_cagr10") is not None:
            sub["cagr10"] = sub["unit_cagr10"]
            tflags.append("增长参考郊区 unit 10 年数据（含公寓）")
        elif sub.get("cagr10") is not None:
            sub["cagr10"] = sub["cagr10"] - 1.5
            tflags.append("增长按独立屋减 1.5 个百分点（假设）")
        if comps and comps.get("n", 0) >= 2:
            half = 0.10 if comps["n"] >= 3 else 0.125
            rng = {"expected": comps["expected"], "low": round(comps["expected"] * (1 - half), -3),
                   "high": round(comps["expected"] * (1 + half), -3), "comps": comps, "model": None,
                   "basis": f"同类可比成交 {comps['n']} 笔（中介挑选，未独立核对）"}
        else:
            rng = {"expected": None, "low": None, "high": None, "model": None,
                   "basis": f"{'联排' if prop_type == 'townhouse' else '公寓'}缺同类成交数据，不估值（不使用 unit 中位价代替）"}
            tflags.append("无同类成交：价格维度缺失，可信度下降")
        tflags.append("须核实独立产权 / 共有土地 / 业主委员会费用")
    if price and comps and comps.get("n", 0) >= 2 and comps["low"] > price:
        price, pnote = comps["low"], f"可比成交显示实际成交可能高于指导价：按可比成交区间下沿估（指导价 {_m(price)}）"
    # 价格比 = 预计实际成交价 / 合理价格中值（不用指导价，避免把中介报低价误判为低估）
    listing = dict(listing, ratio=round(price / rng["expected"], 2) if price and rng.get("expected") else None)
    land = land_metrics(price, land_sqm, sub["median"]) if price else {"ppsqm": None}
    g, gnote = base_cagr(sub.get("cagr10"))
    hold = costs.annual_holding(price, site_value=land.get("land_value_range", (price * 0.7,))[0], lvr=0, rate_pct=0,
                                principal_residence=True)
    annual_hold = hold["council_rates"] + hold["insurance"] + hold["maintenance"]
    ret = returns(price, g, annual_hold)
    st = stress(price, ret["total_cost"])
    rr = reward_risk(ret["scenarios"]["基准"][10]["net_nominal"], price, ret["total_cost"], sub.get("maxdd"))
    s, c, flags = subscores(listing, sub, rng, land, rr)
    flags = tflags + flags
    if prop_type == "apartment":
        s["land_value"] = None  # 公寓没有可单独评估的土地
    elif prop_type == "townhouse":
        c["land_value"] = 0.3
    if comps and comps.get("n", 0) >= 2:
        flags = [f for f in flags if f != "缺可比成交"]
        c["price_value"] = 0.55 if comps["n"] >= 3 else 0.45
    if extra and extra.get("parcel"):
        flags = [f for f in flags if f != "地块形状/可用面积未核实"]
        c["land_value"] = 0.65
    loan = None
    if finance and finance.get("lvr"):
        loan = loan_view(price, ret["total_cost"], annual_hold, ret["scenarios"]["基准"][10]["value"], finance["lvr"],
                         finance.get("rate_pct", 7.0), sub.get("rent"))
    r = sc.score(s, c, vetoes or {}, WEIGHTS_V2)
    cls, cls_why = classify(sub, listing["ratio"])
    nb = None
    if neighbour:
        nb = {"suburb": neighbour[0], "median": neighbour[1], "gap": round(neighbour[1] - sub["median"], -3),
              "gap_pct": round((neighbour[1] / sub["median"] - 1) * 100, 1)}
    from . import quality as Q
    cross = Q.cross_validate(comps if comps and comps.get("n", 0) >= 2 else None, rng.get("model"), citations)
    # 安全边际：可比成交经独立核对 3%；有可比成交但未核对 6%；只有模型 10%；无法估值则不给建议价
    margin = 0.03 if cross.get("independent") and comps and comps.get("n", 0) >= 3 else (0.06 if comps and comps.get("n", 0) >= 2 else 0.10)
    prices = {"guide": listing.get("guide_text"), "guide_low": listing.get("lo"), "guide_high": listing.get("hi"),
              "expected_sale": price, "expected_sale_note": pnote,
              "fair_low": rng.get("low"), "fair_mid": rng.get("expected"), "fair_high": rng.get("high"), "fair_basis": rng["basis"],
              "suggested_max": round(rng["expected"] * (1 - margin), -3) if rng.get("expected") else None, "margin_pct": margin * 100,
              "comps_value": comps["expected"] if comps and comps.get("n", 0) >= 2 else None}
    out = {"prices": prices, "cross_check": cross, "checks": checks or []}
    out.update({"address": listing["address"], "suburb": listing["suburb"], "guide_text": listing.get("guide_text"),
            "sale_method": listing.get("sale_method"), "land_sqm": land_sqm, "beds": listing.get("beds"),
            "price_est": price, "price_note": pnote, "ratio": listing["ratio"], "fair": rng, "land": land,
            "neighbour": nb, "reno_cost": ASSUMPTIONS["reno_cost"], "cagr_base": g, "cagr_note": gnote,
            "returns": ret, "stress": st, "reward_risk": rr, "subscores": {k: (round(v, 2) if v is not None else None) for k, v in s.items()},
            "score": r, "mid": round(sum(r["range"]) / 2, 1) if r.get("range") else None, "class": cls, "class_why": cls_why,
            "flags": flags, "suburb_median": sub["median"], "model_version": MODEL_VERSION, "loan": loan,
            "fits_all_in": None if budget is None else ret["total_cost"] <= budget, "prop_type": prop_type,
            "extra": extra or {}})
    if "status" in listing:  # 旁路脚本直接用数据库行调用时也带上销售状态
        out["sale_status"] = listing.get("status") or "unknown"
    out["tags"] = Q.opportunity_tags(out, price_drop_pct)
    return out


def suburb_score(sub: dict, median_pct: float) -> dict:
    """区域评分（与单套分开）：价格=中位价相对距离的残差；土地=距离与中位价的折中。"""
    s = {"price_value": sub.get("value_gap"), "growth_potential": None if sub.get("growth") is None else clamp(0.75 * sub["growth"] + 0.25 * (sub.get("infra") or 0)),
         "land_value": None if sub.get("land") is None else clamp(0.5 * sub["land"] + 0.5 * (1 - median_pct)),
         "history_resilience": sub.get("resilience"), "liquidity": sub.get("liquidity"), "yield_cost": sub.get("yield_cost")}
    c = {"price_value": 0.4, "growth_potential": 0.5, "land_value": 0.35, "history_resilience": 0.45, "liquidity": 0.65, "yield_cost": 0.6}
    adj = {"high": 1, "med": 0.85, "low": 0.65}.get(sub.get("conf", "med"), 0.85)
    r = sc.score(s, {k: v * adj for k, v in c.items()}, sub.get("vetoes") or {}, WEIGHTS_V2)
    return {"sub": s, "score": r, "mid": round(sum(r["range"]) / 2, 1)}


def finalize_prices(a: dict) -> dict:
    """RANKING-006：补“建议放弃价格”和“估值可信度”；不满足 A 榜门槛的，买入价标“待核实”。"""
    from . import quality as Q
    ok, miss = Q.a_list_ok(a)
    a["a_list"], a["a_missing"], a["b_list"] = ok, miss, (not ok) and Q.b_list_ok(a)
    p = a["prices"]
    p["walk_away"] = p.get("fair_mid")  # 超过合理市场价值中值即放弃
    a["confidence_label"] = Q.confidence_label(a)
    if not ok:
        p["buy_note"] = "待核实"
    return a


def _buy(a):
    return "待核实" if a["prices"].get("buy_note") or not has_evidence(a) else _m(a["prices"].get("suggested_max"))


def _walk(a):
    w = a["prices"].get("walk_away", a["prices"].get("fair_mid"))
    return "待核实" if a["prices"].get("buy_note") or not has_evidence(a) or w is None else _m(w)


def has_evidence(a: dict) -> bool:
    """进入推荐（A 榜）的门槛。有 finalize_prices 结果时用 A 榜标准，否则至少 2 笔可比成交。"""
    if "a_list" in a:
        return a["a_list"]
    return ((a.get("fair") or {}).get("comps") or {}).get("n", 0) >= 2


AVAILABLE = ("for_sale", "auction", "passed_in")
WATCH = ("under_offer", "under_contract")
EXIT = ("sold", "withdrawn", "withdrawn_or_unknown", "leased", "for_lease")


def sale_bucket(a: dict) -> str:
    """销售状态分组：available 可直接购买 / watch 观察（已有买家）/ exit 退出（保留历史）/ verify 待核实。
    没有 sale_status 字段（旧缓存、旁路脚本）或字段为空/未知，一律待核实，不默认在售。"""
    if "sale_status" not in a:
        return "verify"
    s = a.get("sale_status") or "unknown"
    return "available" if s in AVAILABLE else "watch" if s in WATCH else "exit" if s in EXIT else "verify"


def _in_budget(a: dict, budget: float) -> bool:
    return a["price_est"] is not None and a["price_est"] <= budget * 1.05 and a["score"].get("status") != "否决"


def eligible(a: dict, budget: float) -> bool:
    """进入主推荐名单：在预算内、未否决，并且当前可直接购买。"""
    return _in_budget(a, budget) and sale_bucket(a) == "available"


def watch_list(analyses: list[dict], budget: float) -> list[dict]:
    """在预算内、未否决，但已有买家（Under Offer / Under Contract）或状态待核实的房源：只观察，不作购买推荐。"""
    return [{**a, "sale_bucket": sale_bucket(a)} for a in analyses if _in_budget(a, budget) and sale_bucket(a) in ("watch", "verify")]


def answer_six(analyses: list[dict], budget: float) -> dict:
    """日报六问。只在预算内（含 5% 议价空间）且未被否决的房源中选；数据不足时注明。"""
    pool = [a for a in analyses if eligible(a, budget)]
    if not pool:
        return {}
    def best(key, rev=True, flt=lambda a: True):
        xs = [a for a in pool if flt(a) and key(a) is not None]
        return sorted(xs, key=key, reverse=rev)[0] if xs else None
    over = [a for a in analyses if a["score"].get("status") != "否决" and sale_bucket(a) == "available" and a["ratio"] and a["ratio"] > 1.05]
    drop = sorted(over, key=lambda a: -(a["mid"] or 0))[:1]
    return {
        "最划算（综合分最高）": best(lambda a: a["mid"]),
        "最可能被低估（预计成交价/合理价最低）": best(lambda a: -a["ratio"] if a["ratio"] else None),
        "长期升值潜力最大（升值潜力分）": best(lambda a: a["subscores"]["growth_potential"]),
        "土地价值最好（土地性价比分）": best(lambda a: a["subscores"]["land_value"]),
        "收益/下行风险比最好": best(lambda a: a["reward_risk"]["ratio"]),
        "降价后值得考虑（现价偏贵但质量高）": drop[0] if drop else None,
    } | ({"自住 + 贷款 10 年净得最高（基准情景）": best(lambda a: a["loan"]["gain10"])} if any(a.get("loan") for a in pool) else {})


def rank(analyses: list[dict]) -> list[dict]:
    return sorted([a for a in analyses if a["score"].get("status") != "否决"], key=lambda a: -(a["mid"] or 0))


def sensitivity(analyses: list[dict], n: int = 500, top: int = 40) -> dict:
    analyses = rank(analyses)[:top]
    items = {a["address"]: {"sub": a["subscores"], "conf": CONF} for a in analyses}
    return sc.sensitivity(items, n=n, weights=WEIGHTS_V2)


def _m(v):
    return "—" if v is None else f"${v/1e6:.2f}m" if abs(v) >= 1e6 else f"${v/1e3:.0f}k"


VERIFY_LABEL = {"title": "产权", "structure": "房屋结构", "bushfire": "山火易发区", "flood": "洪水", "planning": "规划"}
TYPE_LABEL = {"house": "独立屋（House）", "townhouse": "联排（Townhouse）", "apartment": "公寓（Apartment）"}


def _rng(a, k1, k2):
    p = a["prices"]
    return "无法估值" if p.get(k1) is None else f"{_m(p[k1])}–{_m(p[k2])}"


def render(analyses: list[dict], budget: float, day: str, sens: dict | None = None, top_n: int = 10,
           coverage: list[str] | None = None, evid: dict | None = None) -> str:
    L = [f"## 性价比、价格与升值排名（{day}，模型 {MODEL_VERSION}）", "",
         "权重：价格 25 / 升值潜力 25 / 土地性价比 20 / 历史抗跌 15 / 流动性 10 / 租金持有 5。重大风险单独否决。预测都是情景，不是保证。", "",
         "**四种价格分开记录**：① 挂牌指导价（中介报的价）② 预计成交价（指导价上限，拍卖加 5%；可比成交更高时取可比成交区间下沿）"
         "③ 合理市场估值（可比成交 70% + 郊区模型 30%；联排、公寓只用同类成交，没有就不估值）④ 建议买入上限（合理估值中值减安全边际："
         "可比成交经独立核对 3%，未核对 6%，只有模型 10%）。", "",
         "净收益按现金买入计，已扣税费、持有成本、3% 出售成本和 3% 通胀；未计省下的房租和贷款利息。", ""]
    if coverage:
        L += ["### 搜索覆盖与数据状态", *coverage, ""]
    six = answer_six([a for a in analyses if a["prop_type"] in ("house", "townhouse") and has_evidence(a)], budget)
    L += ["### 今日六问（独立屋和联排）"]
    if not six:
        L.append("今天预算内没有可评的房源。")
    for q, a in six.items():
        if a is None:
            L.append(f"- **{q}**：数据不足，无法判断。")
            continue
        extra = f"；降到 {_m(a['prices']['suggested_max'])}（建议买入上限）以下再重点考虑" if q.startswith("降价") and a["prices"].get("suggested_max") else ""
        L.append(f"- **{q}**：{a['address']}（指导价 {a['guide_text']}，预计成交 {_m(a['prices']['expected_sale'])}，"
                 f"建议买入上限 {_m(a['prices']['suggested_max'])}，分数区间 {a['score']['range'][0]}–{a['score']['range'][1]}{extra}）")
    n_c = sum(1 for a in analyses if a["fair"].get("comps"))
    n_v = sum(1 for a in analyses if (a.get("cross_check") or {}).get("independent"))
    n_g = sum(1 for a in analyses if (a.get("extra") or {}).get("zones"))
    n_b = sum(1 for a in analyses if (a.get("extra") or {}).get("bushfire_prone"))
    L += ["", f"> 六问只是模型筛选结果，不是购买建议。{n_c}/{len(analyses)} 套有中介可比成交，其中 {n_v} 套与独立模型一致；"
              f"{n_g}/{len(analyses)} 套已查政府规划叠加层，{n_b} 套位于山火易发区。其余未发现洪水、山火相关规划限制，**这不代表没有灾害风险**"
              "（须查 Melbourne Water 洪水高程、保险报价）。产权（Section 32）和房屋结构都还没查。", ""]
    ranked = [a for a in rank(analyses) if eligible(a, budget)]
    for t in ("house", "townhouse", "apartment"):
        xs = [a for a in ranked if a["prop_type"] == t and has_evidence(a)][:top_n]
        L += [f"### {TYPE_LABEL[t]} 前 {len(xs)} 名（至少 2 笔可比成交）", ""]
        if not xs:
            L += ["今天没有符合条件的房源（或本类型尚未采集）。", ""]
            continue
        L += ["| # | 地址 | 指导价 | 预计成交价 | 合理市场价值 | 高性价比买入价 | 建议放弃价 | 5/10/20 年基准增值 | 可信度 | 有效成交 | 土地 m² | 跌 20% 亏损 | 机会 |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for i, a in enumerate(xs, 1):
            sc_ = a["returns"]["scenarios"]["基准"]
            ev = a.get("evidence_meta") or {}
            L.append(f"| {i} | {a['address']} | {a['guide_text']} | {_m(a['prices']['expected_sale'])} | {_rng(a, 'fair_low', 'fair_high')} | "
                     f"{_buy(a)} | {_walk(a)} | {_m(sc_[5]['gain'])} / {_m(sc_[10]['gain'])} / {_m(sc_[20]['gain'])} | "
                     f"{a.get('confidence_label', '—')} | {ev.get('valid_n', (a['fair'].get('comps') or {}).get('n', 0))} | {int(a['land_sqm'] or 0) or '—'} | "
                     f"{_m(a['stress'][1]['loss_if_sold'])} | {'；'.join(a.get('tags') or []) or '—'} |")
            if t == "townhouse":
                chk = {x["item"]: x for x in (a.get("checks") or [])}
                L.append(f"|  | ↳ 产权：{chk.get('产权类型', {}).get('status', '待核')}；业主委员会费用：{chk.get('业主委员会费用', {}).get('status', '待核')}；"
                         f"土地：{chk.get('实际可用面积', {}).get('status', '待核')} |" + " |" * 11)
        L.append("")
    top = [a for a in ranked if a["prop_type"] in ("house", "townhouse") and has_evidence(a)][:top_n]
    blist = [a for a in ranked if a["prop_type"] in ("house", "townhouse") and not has_evidence(a)
             and a.get("b_list", True)][:top_n]
    L += [f"### 潜在捡漏机会（B 榜）前 {len(blist)} 名：不给购买建议，须优先补充调查", ""]
    if blist:
        L += ["| # | 地址 | 类型 | 指导价 | 模型估值 | 土地 m² | 10 年基准增值 | 价格说明状态 | 待核实事项 |", "|---|---|---|---|---|---|---|---|---|"]
        for i, a in enumerate(blist, 1):
            ev = a.get("evidence_meta") or {}
            L.append(f"| {i} | {a['address']} | {TYPE_LABEL[a['prop_type']][:3]} | {a['guide_text']} | {_m(a['fair'].get('model'))} | "
                     f"{int(a['land_sqm'] or 0)} | {_m(a['returns']['scenarios']['基准'][10]['gain'])} | {ev.get('soi_status', '—')} | "
                     f"{'；'.join(a.get('a_missing') or ['可比成交不足'])} |")
    else:
        L.append("今天没有符合条件的房源。")
    L.append("")
    wl = watch_list(analyses, budget)
    if wl:
        lab = {"under_offer": "Under Offer", "under_contract": "Under Contract"}
        L += [f"### 观察名单（{len(wl)} 套）：已有买家或状态待核实，不作为当前可直接购买的推荐", ""]
        L += [f"- {a['address']}：{lab.get(a.get('sale_status'), '状态待核实')}；预计成交 {_m(a['price_est'])}。" + ("交易失败重新上市后会自动回到推荐名单。" if a.get('sale_status') in lab else "核实为在售后回到推荐名单。")
              for a in wl[:10]]
        L.append("")
    # 最值得优先调查的 3 套：A 榜前 2 + B 榜第 1（B 榜只为调查，不是买入建议）
    pri = top[:2] + blist[:1] if blist else top[:3]
    L += ["### 最值得优先调查的 3 套"]
    for i, a in enumerate(pri, 1):
        tag = "A 榜（有成交证据）" if has_evidence(a) else "B 榜（潜在捡漏，原因未查明前不能认定）"
        L.append(f"{i}. **{a['address']}**（{tag}）：指导价 {a['guide_text']}，预计成交 {_m(a['prices']['expected_sale'])}，"
                 f"合理市场价值 {_rng(a, 'fair_low', 'fair_high')}，高性价比买入价 {_buy(a)}，建议放弃价 {_walk(a)}，可信度 {a.get('confidence_label', '—')}。")
    L.append("")
    if any("evidence_meta" in a for a in analyses):
        from collections import Counter
        cnt = Counter((a.get("evidence_meta") or {}).get("soi_status", "—") for a in analyses)
        L += ["### 价格说明状态（进入估值的房源）", "；".join(f"{k} {v} 套" for k, v in cnt.most_common()) + "。PDF 解析失败不等于没有成交记录。", ""]
    if top and top[0].get("loan"):
        lv = top[0]["loan"]
        L += [f"### 自住 + {int(lv['lvr'] * 100)}% 贷款视角（利率 {lv['rate_pct']}%，30 年本息）", "",
              "| # | 地址 | 首期现金 | 月供 | 银行评估月供（+3 个百分点） | 比租房每年多花 | 10 年净得 | 跌 20% 后权益 |", "|---|---|---|---|---|---|---|---|"]
        for i, a in enumerate(top, 1):
            o = a["loan"]
            L.append(f"| {i} | {a['address']} | {_m(o['cash_in'])} | ${o['monthly_pi']:,} | ${o['monthly_pi_buffer']:,} | "
                     f"{_m(o['net_cost_vs_rent_y1'])} | {_m(o['gain10'])} | {_m(a['stress'][1]['equity_at_lvr'])} |")
        L += ["", "> 贷款 80% 时房价跌 20%，首付就全部亏完。", ""]
    L += ["### 重点房源：证据核实"]
    for i, a in enumerate(top, 1):
        p = a["prices"]
        cv = a.get("cross_check") or {}
        L.append(f"{i}. **{a['address']}**（{TYPE_LABEL[a['prop_type']]}；{a['class']}：{a['class_why']}）")
        L.append(f"   - 四种价格：指导价 {a['guide_text']}；预计成交 {_m(p['expected_sale'])}（{p['expected_sale_note']}）；"
                 f"合理估值 {_rng(a, 'fair_low', 'fair_high')}（{p['fair_basis']}）；建议买入上限 {_m(p['suggested_max'])}（安全边际 {p['margin_pct']:.0f}%）。")
        L.append(f"   - 独立核对：{cv.get('status', '—')}" + (f"（中介可比 {_m(cv.get('agent_comps'))} vs 独立模型 {_m(cv.get('model'))}，偏差 {cv.get('deviation_pct')}%；"
                 f"被多家中介引用的成交 {cv.get('multi_agency_cited', 0)} 笔）" if cv.get("model") else "") + "。")
        sco = a["subscores"]
        strong = sorted(((k, v) for k, v in sco.items() if v is not None), key=lambda kv: -kv[1])[:2]
        weak = sorted(((k, v) for k, v in sco.items() if v is not None), key=lambda kv: kv[1])[:1]
        nb = a["neighbour"]
        nbt = f"比相邻较贵区 {nb['suburb']} 中位价低 {_m(nb['gap'])}（{nb['gap_pct']}%）" if nb and nb["gap"] > 0 else "无更贵的相邻参照区"
        L.append(f"   - 优势：{'、'.join(DIM_LABEL[k] for k, _ in strong)}较强；{nbt}。")
        L.append(f"   - 关键风险：{DIM_LABEL[weak[0][0]] if weak else '—'}偏弱；待核实：{'、'.join(VERIFY_LABEL.get(v, v) for v in (a['score'].get('verify') or [])) or '无'}；翻新预留 {_m(a['reno_cost'][0])}–{_m(a['reno_cost'][1])}（未验房）。")
        ex = a.get("extra") or {}
        bits = []
        if ex.get("parcel"):
            pc = ex["parcel"]
            bits.append(f"政府地块 {pc['area_sqm']} m²，约 {pc['width_m']}×{pc['depth_m']} 米")
        if ex.get("zones"):
            bits.append("分区 " + "、".join(ex["zones"]))
            bits.append("规划叠加层：" + ("、".join(ex["overlays"]) if ex.get("overlays") else "无"))
            bits.append("**位于政府划定的山火易发区（BPA）**，须查 BAL 等级和保险" if ex.get("bushfire_prone")
                        else "未发现洪水、山火相关规划限制（不代表没有灾害风险）")
        if ex.get("schools"):
            bits.append(f"学区：小学 {'、'.join(ex['schools'].get('primary') or ['—'])}；初中 {'、'.join(ex['schools'].get('year7') or ['—'])}")
        if bits:
            L.append("   - 政府数据：" + "；".join(bits) + "。")
        if a.get("checks"):
            L.append("   - 产权/面积/建筑：" + "；".join(f"{x['item']}【{x['status']}】{x['detail']}" for x in a["checks"]) + "。")
        if evid and a["address"] in evid:
            e = evid[a["address"]]
            L.append(f"   - 证据充分度：**{e['level']}**（" + "；".join(f"{k}：{s2}" for k, s2, _ in e["items"]) + "）。")
        sc5 = a["returns"]["scenarios"]
        L.append(f"   - 情景（基准年化 {a['cagr_base']}%）：10 年 {_m(sc5['基准'][10]['value'])}（悲观 {_m(sc5['悲观'][10]['value'])}，乐观 {_m(sc5['乐观'][10]['value'])}）。")
        L.append(f"   - 其他提示：{'、'.join(a['flags']) or '—'}。")
        if sens and a["address"] in sens:
            s_ = sens[a["address"]]
            L.append(f"   - 权重敏感性：名次中位 {s_['median_rank']}，80% 区间 {s_['p10']}–{s_['p90']}。")
    tags = {}
    for a in ranked:
        for t in a.get("tags") or []:
            tags.setdefault(t.split("（")[0] if "降价" not in t else "降价后性价比明显提高", []).append(a["address"])
    L += ["", "### 投资机会（按类型）"]
    for t in ("真实成交价值明显高于建议买入价", "同样价格买到更好的地段和土地", "降价后性价比明显提高", "长期涨幅好且当前价格合理", "增长潜力未被价格充分反映"):
        L.append(f"- **{t}**：" + ("、".join(tags.get(t, [])[:6]) or "今天没有"))
    L.append("")
    for cls, title in (("A", "A 类：优质成熟区中可能被低估"), ("B", "B 类：增长潜力区中土地性价比高")):
        xs = [a for a in ranked if a["class"] == cls]
        L += ["", f"### {title}（{len(xs)} 套）"]
        L += [f"- {a['address']}（{TYPE_LABEL[a['prop_type']]}）：分数区间 {a['score']['range'][0]}–{a['score']['range'][1]}，预计成交价/合理估值 {a['ratio']}；{a['class_why']}" for a in xs[:5]] or ["- 今天没有符合条件的房源。"]
    L.append("")
    L.append("> 机会标签是筛选结果，需要逐条核实证据（见上方证据核实），不能只凭评分判断。")
    return "\n".join(L)
