"""抓取公开官方数据（ABS、RBA），整理成季度表。

只访问允许自动访问的官方接口；遇到 403 或人机验证一律停止，不绕过。
用法：python3 -m tools.mel_property.fetch_public [--out data/mel_property/public]
"""
from __future__ import annotations

import argparse
import csv
import io
import sys
from pathlib import Path
from urllib.request import Request, urlopen

ABS = "https://data.api.abs.gov.au/rest/data/ABS,{flow}/{key}?format=csvfilewithlabels{extra}"
SOURCES = {
    # 维州总监（VG）成交数据经 ABS 汇总：大墨尔本成熟独立屋成交中位价（千澳元）与成交量
    "res_dwell": ("RES_DWELL", "3+1.2GMEL.Q", ""),
    # ABS 住宅价格指数（质量分层，2003Q3–2021Q4，已停更）
    "rppi": ("RPPI", "1.2.2GMEL.Q", ""),
    # 墨尔本 CPI，原始序列
    "cpi": ("CPI", "1.10001.10.2.Q", ""),
    # 维州失业率，季调，月度
    "unemp_vic": ("LF", "M13.3.1599.20.2.M", "&startPeriod=1990-01"),
}
RBA_F11 = "https://www.rba.gov.au/statistics/tables/csv/f1.1-data.csv"
UA = {"User-Agent": "jason-research/1.0 (public statistics)"}


def _get(url: str) -> str:
    with urlopen(Request(url, headers=UA), timeout=90) as r:
        body = r.read().decode("utf-8-sig")
    if "<html" in body[:500].lower():
        raise RuntimeError(f"返回网页而非数据（可能有访问限制），已停止：{url}")
    return body


def fetch_abs(name: str) -> list[dict]:
    flow, key, extra = SOURCES[name]
    rows = list(csv.DictReader(io.StringIO(_get(ABS.format(flow=flow, key=key, extra=extra)))))
    return [{"period": r["TIME_PERIOD"], "measure": r.get("MEASURE", ""), "value": float(r["OBS_VALUE"])}
            for r in rows if r.get("OBS_VALUE")]


def fetch_cash_rate() -> dict[str, float]:
    """RBA 现金利率目标，月均值，返回 {YYYY-MM: rate}。"""
    out = {}
    for r in csv.reader(io.StringIO(_get(RBA_F11))):
        if r and r[0][:2].isdigit() and len(r) > 1 and r[1]:
            d, m, y = r[0].split("/")
            out[f"{y}-{m}"] = float(r[1])
    return out


def month_to_quarter(ym: str) -> str:
    y, m = ym.split("-")
    return f"{y}-Q{(int(m) - 1) // 3 + 1}"


def build_quarterly() -> list[dict]:
    rd = fetch_abs("res_dwell")
    med = {r["period"]: r["value"] for r in rd if r["measure"] == "3"}
    cnt = {r["period"]: r["value"] for r in rd if r["measure"] == "1"}
    rppi = {r["period"]: r["value"] for r in fetch_abs("rppi")}
    cpi = {r["period"]: r["value"] for r in fetch_abs("cpi")}
    un: dict[str, list[float]] = {}
    for r in fetch_abs("unemp_vic"):
        un.setdefault(month_to_quarter(r["period"]), []).append(r["value"])
    cr: dict[str, list[float]] = {}
    for ym, v in fetch_cash_rate().items():
        cr.setdefault(month_to_quarter(ym), []).append(v)
    periods = sorted(set(cpi) | set(med))
    periods = [p for p in periods if p >= "1990-Q1"]
    out = []
    for p in periods:
        out.append({
            "quarter": p,
            "gmel_house_median_k": med.get(p, ""),
            "gmel_house_transfers": cnt.get(p, ""),
            "abs_rppi_house_gmel": rppi.get(p, ""),
            "cpi_melbourne": cpi.get(p, ""),
            "unemp_vic_pct": round(sum(un[p]) / len(un[p]), 2) if p in un else "",
            "cash_rate_pct": round(sum(cr[p]) / len(cr[p]), 2) if p in cr else "",
        })
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/mel_property/public")
    a = ap.parse_args(argv)
    rows = build_quarterly()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    f = out / "melbourne_quarterly.csv"
    with f.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"写入 {f}：{len(rows)} 个季度，{rows[0]['quarter']}–{rows[-1]['quarter']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
