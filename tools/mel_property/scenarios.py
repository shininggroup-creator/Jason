"""5/10/20 年情景与压力测试（通用，不含私人预算）。

情景假设写在 SCENARIOS 里，每次月度复盘时修订并保留旧版本记录；输出只是假设下的推演，不是保证。
"""
from __future__ import annotations

SCENARIOS = {
    # 名义年化增长（%）。依据：ABS 大墨尔本独立屋中位价 2006–2026 年名义 CAGR 约 4.7%、实际约 2.0%；
    # 2016–2026 年名义约 3.6%；ABS RPPI 2006–2021 年约 7.4%。
    "悲观": {"cagr": 1.5, "cpi": 3.0, "note": "高利率维持、失业上升、供应放量、投资者税负继续加重"},
    "基准": {"cagr": 4.5, "cpi": 2.75, "note": "接近 20 年均值；利率在 3.5–4.5% 区间"},
    "乐观": {"cagr": 6.5, "cpi": 2.5, "note": "降息周期、移民回升、墨尔本相对悉尼价差修复"},
}


def path(price: float, years: int, cagr: float) -> float:
    return price * (1 + cagr / 100) ** years


def stress(price: float, loan: float, shock_pct: float, recover_years: float, base_cagr: float = 4.5) -> dict:
    """价格先下跌 shock_pct，之后按 recover_years 回到原值，再按 base_cagr 增长。"""
    trough = price * (1 - shock_pct / 100)
    equity = trough - loan
    return {"shock_pct": shock_pct, "trough_value": round(trough), "equity_at_trough": round(equity),
            "lvr_at_trough_pct": round(loan / trough * 100, 1) if trough else None,
            "negative_equity": equity < 0, "assumed_recover_years": recover_years}


def rate_shock(loan: float, base_rate: float, bumps=(0, 1, 2, 3)) -> list[dict]:
    """利率上升时的年利息（只付利息口径）。"""
    return [{"rate_pct": round(base_rate + b, 2), "annual_interest": round(loan * (base_rate + b) / 100)} for b in bumps]
