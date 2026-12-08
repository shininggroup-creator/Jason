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
            prop_type: str = "house", extra: dict | None = None) -> dict:
    """单套房屋完整分析。listing 需含 lo/hi/sale_method/land_sqm/land_pct；sub 需含 median 等郊区字段。"""
    price, pnote = purchase_estimate(listing.get("lo"), listing.get("hi"), listing.get("sale_method", ""))
    land_sqm = float(listing["land_sqm"]) if listing.get("land_sqm") else None
    tflags = []
    if prop_type == "townhouse":  # 联排：用郊区 unit 中位价与增长；没有时按独立屋折算并标注
        sub = dict(sub)
        if sub.get("unit_median"):
            sub["median"] = sub["unit_median"]
            tflags.append("郊区 unit 中位价含公寓，联排合理价可能偏低（偏保守）")
        else:
            sub["median"] = sub["median"] * 0.75
            tflags.append("无郊区联排中位价，按独立屋 75% 估（假设）")
        if sub.get("unit_cagr10") is not None:
            sub["cagr10"] = sub["unit_cagr10"]
        elif sub.get("cagr10") is not None:
            sub["cagr10"] = sub["cagr10"] - 1.5
            tflags.append("联排增长按独立屋减 1.5 个百分点（假设）")
        tflags.append("联排：须核实是否独立产权、是否有业主委员会费用")
    rng = fair_range(sub["median"], land_sqm, n_comps, comps)
    if price and comps and comps.get("n", 0) >= 2 and comps["low"] > price:
        price, pnote = comps["low"], f"可比成交显示实际成交可能高于指导价：按可比成交区间下沿估（指导价 {_m(price)}）"
    # 价格比 = 预计实际成交价 / 合理价格中值（不用指导价，避免把中介报低价误判为低估）
    listing = dict(listing, ratio=round(price / rng["expected"], 2) if price else None)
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
    return {"address": listing["address"], "suburb": listing["suburb"], "guide_text": listing.get("guide_text"),
            "sale_method": listing.get("sale_method"), "land_sqm": land_sqm, "beds": listing.get("beds"),
            "price_est": price, "price_note": pnote, "ratio": listing["ratio"], "fair": rng, "land": land,
            "neighbour": nb, "reno_cost": ASSUMPTIONS["reno_cost"], "cagr_base": g, "cagr_note": gnote,
            "returns": ret, "stress": st, "reward_risk": rr, "subscores": {k: (round(v, 2) if v is not None else None) for k, v in s.items()},
            "score": r, "mid": round(sum(r["range"]) / 2, 1) if r.get("range") else None, "class": cls, "class_why": cls_why,
            "flags": flags, "suburb_median": sub["median"], "model_version": MODEL_VERSION, "loan": loan,
            "fits_all_in": None if budget is None else ret["total_cost"] <= budget, "prop_type": prop_type,
            "extra": extra or {}}


def suburb_score(sub: dict, median_pct: float) -> dict:
    """区域评分（与单套分开）：价格=中位价相对距离的残差；土地=距离与中位价的折中。"""
    s = {"price_value": sub.get("value_gap"), "growth_potential": None if sub.get("growth") is None else clamp(0.75 * sub["growth"] + 0.25 * (sub.get("infra") or 0)),
         "land_value": None if sub.get("land") is None else clamp(0.5 * sub["land"] + 0.5 * (1 - median_pct)),
         "history_resilience": sub.get("resilience"), "liquidity": sub.get("liquidity"), "yield_cost": sub.get("yield_cost")}
    c = {"price_value": 0.4, "growth_potential": 0.5, "land_value": 0.35, "history_resilience": 0.45, "liquidity": 0.65, "yield_cost": 0.6}
    adj = {"high": 1, "med": 0.85, "low": 0.65}.get(sub.get("conf", "med"), 0.85)
    r = sc.score(s, {k: v * adj for k, v in c.items()}, sub.get("vetoes") or {}, WEIGHTS_V2)
    return {"sub": s, "score": r, "mid": round(sum(r["range"]) / 2, 1)}


def eligible(a: dict, budget: float) -> bool:
    return a["price_est"] is not None and a["price_est"] <= budget * 1.05 and a["score"].get("status") != "否决"


def answer_six(analyses: list[dict], budget: float) -> dict:
    """日报六问。只在预算内（含 5% 议价空间）且未被否决的房源中选；数据不足时注明。"""
    pool = [a for a in analyses if eligible(a, budget)]
    if not pool:
        return {}
    def best(key, rev=True, flt=lambda a: True):
        xs = [a for a in pool if flt(a) and key(a) is not None]
        return sorted(xs, key=key, reverse=rev)[0] if xs else None
    over = [a for a in analyses if a["score"].get("status") != "否决" and a["ratio"] and a["ratio"] > 1.05]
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


def sensitivity(analyses: list[dict], n: int = 500) -> dict:
    items = {a["address"]: {"sub": a["subscores"], "conf": CONF} for a in analyses}
    return sc.sensitivity(items, n=n, weights=WEIGHTS_V2)


def _m(v):
    return "—" if v is None else f"${v/1e6:.2f}m" if abs(v) >= 1e6 else f"${v/1e3:.0f}k"


def render(analyses: list[dict], budget: float, day: str, sens: dict | None = None, top_n: int = 10) -> str:
    L = [f"## 性价比、价格与升值排名（{day}，模型 {MODEL_VERSION}）", "",
         "权重：价格 25 / 升值潜力 25 / 土地性价比 20 / 历史抗跌 15 / 流动性 10 / 租金持有 5。重大风险单独否决。"
         "所有“合理价格”都是模型区间，不是估值；所有预测都是情景，不是保证。",
         "",
         "净收益按现金买入计：已扣印花税和杂费、市政费、保险、维修、3% 出售成本和 3% 通胀；"
         "**未计**租金收入或自住省下的租金（约每年 $3–4 万），也未计贷款利息。“预计价/合理价”低于 0.8 时，"
         "往往说明有模型没看到的原因（房屋老旧、坡地、地役权、大地块弹性高估），要先查清原因。", ""]
    six = answer_six(analyses, budget)
    L += ["### 今日六问"]
    if not six:
        L.append("今天预算内没有可评的房源。")
    for q, a in six.items():
        if a is None:
            L.append(f"- **{q}**：数据不足，无法判断。")
            continue
        extra = ""
        if q.startswith("降价"):
            extra = f"；降到 {_m(a['fair']['high'])} 以下（模型区间上沿）再重点考虑"
        L.append(f"- **{q}**：{a['address']}（指导价 {a['guide_text']}，分数区间 {a['score']['range'][0]}–{a['score']['range'][1]}{extra}）")
    n_c = sum(1 for a in analyses if a["fair"].get("comps"))
    n_g = sum(1 for a in analyses if (a.get("extra") or {}).get("zones"))
    L += ["", f"> 六问只是模型筛选结果，不是购买建议。数据覆盖：{n_c}/{len(analyses)} 套有中介价格说明里的可比成交，"
              f"{n_g}/{len(analyses)} 套已查政府规划、洪水、山火叠加层；产权（Section 32）和房屋结构都还没查。", ""]
    top = [a for a in rank(analyses) if eligible(a, budget)][:top_n]
    L += [f"### 前 {len(top)} 名候选", "",
          "| # | 地址 | 类别 | 预算口径 | 预计购入价 | 总成本 | 模型合理区间 | 预计价/合理价 | 土地 m² | $/m² 土地（郊区参考） | 10 年基准增值 | 10 年扣通胀净收益 | 跌 20% 亏损 | 收益/风险 | 分数区间 |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for i, a in enumerate(top, 1):
        r10 = a["returns"]["scenarios"]["基准"][10]
        fit = "—" if a.get("fits_all_in") is None else ("两种都符合" if a["fits_all_in"] else "仅纯房价")
        L.append(f"| {i} | {a['address']} | {a['class']} | {fit} | {_m(a['price_est'])} | {_m(a['returns']['total_cost'])} | "
                 f"{_m(a['fair']['low'])}–{_m(a['fair']['high'])} | {a['ratio']} | {int(a['land_sqm'] or 0)} | "
                 f"${a['land'].get('ppsqm', 0):,}（${a['land'].get('suburb_ppsqm', 0):,}） | {_m(r10['gain'])} | {_m(r10['net_real'])} | "
                 f"{_m(a['stress'][1]['loss_if_sold'])} | {a['reward_risk']['ratio']} | {a['score']['range'][0]}–{a['score']['range'][1]} |")
    if top and top[0].get("loan"):
        lv = top[0]["loan"]
        L += ["", f"### 自住 + {int(lv['lvr'] * 100)}% 贷款视角（利率 {lv['rate_pct']}%，30 年本息）", "",
              "| # | 地址 | 首期现金（首付+税费） | 月供 | 加 3 个百分点后月供（银行评估） | 第一年利息 | 省下的房租/年 | 比租房每年多花 | 10 年后权益 | 10 年累计投入 | 10 年净得 | 跌 20% 后权益 |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for i, a in enumerate(top, 1):
            o = a["loan"]
            L.append(f"| {i} | {a['address']} | {_m(o['cash_in'])} | ${o['monthly_pi']:,} | ${o['monthly_pi_buffer']:,} | {_m(o['interest_y1'])} | "
                     f"{_m(o['rent_saved']) if o['rent_saved'] else '—'} | {_m(o['net_cost_vs_rent_y1'])} | {_m(o['equity10'])} | {_m(o['cash_paid10'])} | "
                     f"{_m(o['gain10'])} | {_m(a['stress'][1]['equity_at_lvr'])} |")
        L += ["", f"> {lv['note']}。“10 年净得”按基准情景，等于 10 年后卖房还贷剩下的钱减去 10 年里自己掏的钱（首期现金 + 月供 + 持有成本 − 省下的房租）。"
              "贷款 80% 时房价跌 20%，首付就全部亏完。"]
    L += ["", "### 每套要点"]
    for i, a in enumerate(top, 1):
        sco = a["subscores"]
        strong = sorted(((k, v) for k, v in sco.items() if v is not None), key=lambda kv: -kv[1])[:2]
        weak = sorted(((k, v) for k, v in sco.items() if v is not None), key=lambda kv: kv[1])[:1]
        nb = a["neighbour"]
        nbt = f"比相邻较贵区 {nb['suburb']} 中位价低 {_m(nb['gap'])}（{nb['gap_pct']}%）" if nb and nb["gap"] > 0 else "无更贵的相邻参照区"
        sc5 = a["returns"]["scenarios"]
        L.append(f"{i}. **{a['address']}**（{a['class']}：{a['class_why']}）")
        L.append(f"   - 优势：{'、'.join(DIM_LABEL[k] for k, _ in strong)}较强；{nbt}；土地价值约占购入价 {a['land'].get('land_share_range', ('—', '—'))[0]}–{a['land'].get('land_share_range', ('—', '—'))[1]}%（假设）。")
        L.append(f"   - 合理价格区间：{_m(a['fair']['low'])}–{_m(a['fair']['high'])}（{a['fair']['basis']}）；预计购入价 {_m(a['price_est'])}（{a['price_note']}）。")
        L.append(f"   - 情景（基准年化 {a['cagr_base']}%）：5 年 {_m(sc5['基准'][5]['value'])}，10 年 {_m(sc5['基准'][10]['value'])}，20 年 {_m(sc5['基准'][20]['value'])}；"
                 f"悲观 10 年 {_m(sc5['悲观'][10]['value'])}，乐观 10 年 {_m(sc5['乐观'][10]['value'])}。")
        L.append(f"   - 关键风险：{DIM_LABEL[weak[0][0]] if weak else '—'}偏弱；{'、'.join(a['flags'])}；待核实：{'、'.join(a['score'].get('verify') or []) or '无'}；翻新预留 {_m(a['reno_cost'][0])}–{_m(a['reno_cost'][1])}（未验房）。")
        ex = a.get("extra") or {}
        bits = []
        if ex.get("zones"):
            bits.append("分区 " + "、".join(ex["zones"]))
        if ex.get("parcel"):
            p = ex["parcel"]
            bits.append(f"政府地块 {p['area_sqm']} m²，约 {p['width_m']}×{p['depth_m']} 米")
        if ex.get("schools"):
            sch = ex["schools"]
            bits.append(f"学区：小学 {'、'.join(sch.get('primary') or ['—'])}；初中 {'、'.join(sch.get('year7') or ['—'])}")
        if ex.get("overlays") is not None:
            bits.append("规划叠加层：" + ("、".join(ex["overlays"]) if ex["overlays"] else "无"))
        if bits:
            L.append("   - 政府数据：" + "；".join(bits) + "。")
        if a["fair"].get("comps"):
            L.append(f"   - 可比成交：{a['fair']['basis']}。")
        if sens and a["address"] in sens:
            s = sens[a["address"]]
            L.append(f"   - 权重敏感性：名次中位 {s['median_rank']}，80% 区间 {s['p10']}–{s['p90']}。")
    for cls, title in (("A", "A 类：优质成熟区中可能被低估"), ("B", "B 类：增长潜力区中土地性价比高")):
        xs = [a for a in rank(analyses) if a["class"] == cls and eligible(a, budget)]
        L += ["", f"### {title}（{len(xs)} 套）"]
        L += [f"- {a['address']}：分数区间 {a['score']['range'][0]}–{a['score']['range'][1]}，预计价/合理价 {a['ratio']}；{a['class_why']}" for a in xs[:5]] or ["- 今天没有符合条件的房源。"]
    return "\n".join(L)
