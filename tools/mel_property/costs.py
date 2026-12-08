"""维州购房与持有成本（估算工具）。

税率来自 SRO Victoria 公开税率表，按代码中注明的生效日期写入；每次用于实际决策前须到 SRO 官网核对。
所有输出都是估算，不构成税务意见。
"""
from __future__ import annotations

# 一般转让印花税（Land transfer duty, general rates），SRO 公布，适用于 2023-07-01 起合同
DUTY_GENERAL = "SRO general rates (contracts from 1 Jul 2023) — 使用前到 sro.vic.gov.au 核对"


def transfer_duty(price: float) -> float:
    """维州一般税率印花税（不含首置、PPR、外国买家附加税）。"""
    p = float(price)
    if p <= 25_000:
        return round(p * 0.014, 2)
    if p <= 130_000:
        return round(350 + (p - 25_000) * 0.024, 2)
    if p <= 960_000:
        return round(2_870 + (p - 130_000) * 0.06, 2)
    if p <= 2_000_000:
        return round(p * 0.055, 2)
    return round(110_000 + (p - 2_000_000) * 0.065, 2)


def transfer_duty_fhb(price: float) -> float:
    """首次置业自住：现行 SRO 规则 ≤$600k 免税；$600k–$750k 按比例减免；>$750k 按一般税率。
    新州政府承诺把免税门槛逐年提高到 $1m（2027-07 起 $700k，每年 +$100k），尚未立法，此处不计入。"""
    p = float(price)
    if p <= 600_000:
        return 0.0
    if p <= 750_000:
        return round(transfer_duty(p) * (p - 600_000) / 150_000, 2)
    return transfer_duty(p)


FOREIGN_PURCHASER_ADDITIONAL_DUTY = 0.08  # 外国买家附加税 8%（SRO）


# 维州土地税一般税率（2024 起土地税年度，含临时 COVID 债务附加部分），仅适用于非自住（投资）物业
LAND_TAX_GENERAL = [
    # (下限, 基础税额, 超出部分税率)
    (0, 0, 0.0),
    (50_000, 500, 0.0),
    (100_000, 975, 0.0),
    (300_000, 1_350, 0.003),
    (600_000, 2_250, 0.006),
    (1_000_000, 4_650, 0.009),
    (1_800_000, 11_850, 0.0165),
    (3_000_000, 31_650, 0.0265),
]
LAND_TAX_NOTE = "SRO 2024+ general rates（待 SRO 官网逐年核实）；自住主要居所（PPR）免征"


def land_tax(site_value: float, principal_residence: bool) -> float:
    if principal_residence:
        return 0.0
    base = (0, 0, 0.0)
    for row in LAND_TAX_GENERAL:
        if site_value >= row[0]:
            base = row
    lo, fixed, rate = base
    return round(fixed + (site_value - lo) * rate, 2)


def upfront_costs(price: float, *, legal=2_200, inspection=700, pest=350, transfer_fee=None,
                  mortgage_reg=None, foreign=False) -> dict:
    """一次性购房成本。过户登记费按 Land Use Victoria 规模估算（未取到官方当年表时标为估算）。"""
    duty = transfer_duty(price)
    extra = round(price * FOREIGN_PURCHASER_ADDITIONAL_DUTY, 2) if foreign else 0.0
    # 估算：Land Use Victoria 过户登记费约为每千元 2.34 澳元加固定部分，设上限（以当年官方表为准）
    tf = transfer_fee if transfer_fee is not None else round(min(123.82 + price / 1000 * 2.34, 3_621), 2)
    mr = mortgage_reg if mortgage_reg is not None else 132.0
    items = {"price": price, "stamp_duty": duty, "foreign_surcharge": extra, "transfer_fee_est": tf,
             "mortgage_reg_est": mr, "legal_conveyancing": legal, "building_inspection": inspection,
             "pest_inspection": pest}
    items["total_extra"] = round(sum(v for k, v in items.items() if k != "price"), 2)
    items["total_outlay"] = round(price + items["total_extra"], 2)
    return items


def max_price_for_all_in(budget: float, **kw) -> float:
    """“预算含印花税和费用”口径下可承受的最高成交价（二分法）。"""
    lo, hi = 0.0, budget
    for _ in range(60):
        mid = (lo + hi) / 2
        if upfront_costs(mid, **kw)["total_outlay"] <= budget:
            lo = mid
        else:
            hi = mid
    return float(int(lo // 100) * 100)  # 向下取整到百元，保证不超预算


def annual_holding(price: float, *, site_value: float, lvr: float, rate_pct: float, rent_wk: float = 0.0,
                   principal_residence: bool = True, council_rates=2_400, insurance=2_000,
                   maintenance_pct=0.6, vacancy_weeks=2.0, mgmt_pct=6.6, io: bool = True) -> dict:
    """年度持有现金流（一个情景）。贷款按只付利息估算（io=True），否则按 30 年本息。"""
    loan = price * lvr
    r = rate_pct / 100
    if io:
        debt = loan * r
    else:
        m = r / 12
        debt = loan * m / (1 - (1 + m) ** -360) * 12 if m else loan / 30
    lt = land_tax(site_value, principal_residence)
    gross_rent = 0.0 if principal_residence else rent_wk * (52 - vacancy_weeks)
    mgmt = gross_rent * mgmt_pct / 100
    maint = price * maintenance_pct / 100
    costs = debt + lt + council_rates + insurance + maint + mgmt
    return {"loan": round(loan), "debt_service": round(debt), "land_tax": lt, "council_rates": council_rates,
            "insurance": insurance, "maintenance": round(maint), "gross_rent": round(gross_rent),
            "mgmt_fee": round(mgmt), "net_cashflow": round(gross_rent - costs),
            "gross_yield_pct": round(rent_wk * 52 / price * 100, 2) if rent_wk else None,
            "net_yield_pct": round((gross_rent - (lt + council_rates + insurance + maint + mgmt)) / price * 100, 2) if rent_wk else None}


def project_value(price: float, years: int, cagr_pct: float, cpi_pct: float = 2.5, selling_pct: float = 2.2) -> dict:
    v = price * (1 + cagr_pct / 100) ** years
    net = v * (1 - selling_pct / 100)
    real = net / (1 + cpi_pct / 100) ** years
    return {"years": years, "cagr_pct": cagr_pct, "value": round(v), "net_after_selling": round(net),
            "real_value_today_dollars": round(real)}
