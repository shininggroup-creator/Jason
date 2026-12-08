"""价格序列历史统计：区间涨幅、CAGR、实际 CAGR、最大回撤、恢复期、波动率。

序列为 {期间: 值}，期间可以是年（"2015"）或季度（"2015-Q2"），同一序列内必须一致。
不插值：缺失期间直接跳过，并在结果中报告实际覆盖范围。
"""
from __future__ import annotations

import math
import statistics as st


def _ppy(periods: list[str]) -> int:
    return 4 if "-Q" in periods[0] else 1


def _years_between(a: str, b: str) -> float:
    def t(p):
        if "-Q" in p:
            y, q = p.split("-Q")
            return int(y) + (int(q) - 1) / 4
        return float(p)
    return t(b) - t(a)


def _shift(p: str, years: int) -> str:
    if "-Q" in p:
        y, q = p.split("-Q")
        return f"{int(y) - years}-Q{q}"
    return str(int(p) - years)


def period_returns(series: dict[str, float], horizons=(1, 3, 5, 10, 15, 20, 30), deflator: dict[str, float] | None = None) -> dict:
    ps = sorted(series)
    end = ps[-1]
    out = {}
    for h in horizons:
        start = _shift(end, h)
        if start not in series:
            out[h] = None  # 覆盖不足，不插值
            continue
        tot = series[end] / series[start] - 1
        cagr = (1 + tot) ** (1 / h) - 1
        rec = {"start": start, "end": end, "total_pct": round(tot * 100, 1), "cagr_pct": round(cagr * 100, 2)}
        if deflator and start in deflator and end in deflator:
            real = (series[end] / deflator[end]) / (series[start] / deflator[start]) - 1
            rec["real_total_pct"] = round(real * 100, 1)
            rec["real_cagr_pct"] = round(((1 + real) ** (1 / h) - 1) * 100, 2)
        out[h] = rec
    return out


def drawdowns(series: dict[str, float], min_depth_pct: float = 3.0) -> list[dict]:
    """找出所有从前高回落超过 min_depth_pct 的下跌段：峰、谷、跌幅、下跌时长、恢复时长（年）。"""
    ps = sorted(series)
    res, peak_p, peak_v = [], ps[0], series[ps[0]]
    trough_p, trough_v, in_dd = None, None, False
    for p in ps[1:]:
        v = series[p]
        if v >= peak_v:
            if in_dd and (1 - trough_v / peak_v) * 100 >= min_depth_pct:
                res.append(_dd(peak_p, peak_v, trough_p, trough_v, p))
            peak_p, peak_v, in_dd, trough_p, trough_v = p, v, False, None, None
        else:
            if not in_dd or v < trough_v:
                trough_p, trough_v = p, v
            in_dd = True
    if in_dd and (1 - trough_v / peak_v) * 100 >= min_depth_pct:
        res.append(_dd(peak_p, peak_v, trough_p, trough_v, None))
    return res


def _dd(pp, pv, tp, tv, rp):
    return {
        "peak": pp, "trough": tp, "recovered": rp or "未恢复",
        "depth_pct": round((tv / pv - 1) * 100, 1),
        "fall_years": round(_years_between(pp, tp), 2),
        "recover_years": round(_years_between(tp, rp), 2) if rp else None,
    }


def volatility(series: dict[str, float]) -> dict:
    ps = sorted(series)
    r = [math.log(series[b] / series[a]) for a, b in zip(ps, ps[1:])]
    k = _ppy(ps)
    neg = [x for x in r if x < 0]
    return {
        "periods": len(r),
        "ann_vol_pct": round(st.pstdev(r) * math.sqrt(k) * 100, 2) if len(r) > 1 else None,
        "share_negative_periods": round(len(neg) / len(r), 2) if r else None,
        "worst_period_pct": round((math.exp(min(r)) - 1) * 100, 1) if r else None,
    }


def summarize(series: dict[str, float], deflator=None, min_depth_pct=3.0) -> dict:
    ps = sorted(series)
    hi = max(ps, key=lambda p: series[p])
    lo = min(ps, key=lambda p: series[p])
    dds = drawdowns(series, min_depth_pct)
    return {
        "coverage": {"from": ps[0], "to": ps[-1], "years": round(_years_between(ps[0], ps[-1]), 2), "n": len(ps)},
        "returns": period_returns(series, deflator=deflator),
        "high": {"period": hi, "value": series[hi]},
        "low": {"period": lo, "value": series[lo]},
        "max_drawdown_pct": min((d["depth_pct"] for d in dds), default=0.0),
        "drawdowns": dds,
        "volatility": volatility(series),
    }


def rolling4(series: dict[str, float]) -> dict[str, float]:
    """季度中位价噪声大：用 4 季移动平均平滑后再算回撤，避免把季节和构成变化当成下跌。"""
    ps = sorted(series)
    return {ps[i]: sum(series[p] for p in ps[i - 3:i + 1]) / 4 for i in range(3, len(ps))}


def outperformance(sub: dict[str, float], bench: dict[str, float], years: int) -> float | None:
    """区域相对基准的年化超额（百分点）。"""
    a, b = period_returns(sub, (years,)), period_returns(bench, (years,))
    if not a[years] or not b[years]:
        return None
    return round(a[years]["cagr_pct"] - b[years]["cagr_pct"], 2)
