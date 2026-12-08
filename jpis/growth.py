"""历史增长分析引擎：从数据库取序列，按序列类型分别计算，附样本量与可信度检查。
复用 tools/mel_property/history（不插值、缺失期间报告覆盖不足）。"""
from __future__ import annotations

import sqlite3

from tools.mel_property import history as h

from .adapters.base import latest_series

HORIZONS = (1, 3, 5, 10, 15, 20, 30)
SERIES_NOTE = {
    "median": "中位价：受成交构成影响，不等于同一房产升值",
    "index": "质量调整指数：最接近同质房产价格变化",
    "repeat_sales": "重复成交：同一房产前后成交，样本可能偏向常交易房屋",
}


def get_series(c: sqlite3.Connection, region: str, dwelling_type: str, series_type: str, freq: str) -> dict[str, float]:
    return latest_series(c, "historical_prices", {"region": region, "dwelling_type": dwelling_type,
                                                  "series_type": series_type, "freq": freq})


def cpi(c: sqlite3.Connection, freq: str = "Q") -> dict[str, float]:
    q = latest_series(c, "economic_indicators", {"indicator": "cpi", "region": "Melbourne", "freq": "Q"})
    if freq == "Q":
        return q
    yearly: dict[str, list[float]] = {}
    for p, v in q.items():
        yearly.setdefault(p[:4], []).append(v)
    return {y: sum(v) / len(v) for y, v in yearly.items() if len(v) == 4}


def sample_quality(c: sqlite3.Connection, region: str, dwelling_type: str, series_type: str, freq: str) -> dict:
    rows = c.execute("""SELECT period, n_sales, confidence FROM historical_prices WHERE region=? AND dwelling_type=?
                        AND series_type=? AND freq=?""", (region, dwelling_type, series_type, freq)).fetchall()
    ns = [r["n_sales"] for r in rows if r["n_sales"] is not None]
    thin = [r["period"] for r in rows if r["n_sales"] is not None and r["n_sales"] < (20 if freq != "Q" else 10)]
    conf = [r["confidence"] for r in rows if r["confidence"] is not None]
    level = "高" if series_type == "index" else ("中" if not thin and (not ns or min(ns) >= 20) else "低")
    return {"periods": len({r["period"] for r in rows}), "min_sales": min(ns) if ns else None,
            "thin_periods": sorted(set(thin)), "avg_confidence": round(sum(conf) / len(conf), 2) if conf else None, "level": level}


def analyze(c: sqlite3.Connection, region: str, dwelling_type: str = "house", series_type: str = "median",
            freq: str = "Q", benchmark: str | None = "Greater Melbourne", exclude_after: str | None = None) -> dict:
    s = get_series(c, region, dwelling_type, series_type, freq)
    if exclude_after:
        s = {k: v for k, v in s.items() if k <= exclude_after}
    if len(s) < 2:
        return {"region": region, "error": "数据不足，无法计算", "periods": len(s)}
    defl = cpi(c, freq)
    out = h.summarize(s, deflator=defl or None)
    out.update({"region": region, "dwelling_type": dwelling_type, "series_type": series_type, "freq": freq,
                "series_note": SERIES_NOTE[series_type], "quality": sample_quality(c, region, dwelling_type, series_type, freq)})
    if out["coverage"]["years"] < 30:
        out["coverage"]["note"] = f"实际覆盖 {out['coverage']['years']} 年，不足 30 年的区间不计算"
    if benchmark and benchmark != region:
        b = get_series(c, benchmark, dwelling_type, series_type, freq)
        if b:
            out["excess_cagr_pp"] = {y: h.outperformance(s, b, y) for y in HORIZONS}
    smoothed = h.rolling4(s) if freq == "Q" and series_type == "median" else None
    if smoothed:
        out["drawdowns_smoothed"] = h.drawdowns(smoothed, 2.0)
    return out


CYCLES = {  # 经济周期窗口（期间按季度）
    "GFC 2008-09": ("2008-Q1", "2009-Q2"),
    "2010-12 调整": ("2010-Q2", "2012-Q4"),
    "2017-19 调整": ("2017-Q4", "2019-Q3"),
    "COVID 2020": ("2020-Q1", "2020-Q4"),
    "2022 加息": ("2022-Q1", "2023-Q2"),
    "2026 加息": ("2025-Q4", "2026-Q4"),
}


def cycle_performance(series: dict[str, float]) -> dict[str, float | None]:
    """各周期窗口内的涨跌幅（窗口两端都有数据才计算）。"""
    out = {}
    for name, (a, b) in CYCLES.items():
        ks = [k for k in sorted(series) if a <= k <= b]
        out[name] = round((series[ks[-1]] / series[ks[0]] - 1) * 100, 1) if len(ks) >= 2 and ks[0] == a else None
    return out
