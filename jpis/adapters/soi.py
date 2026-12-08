"""中介法定价格说明（Statement of Information / Property Price Statement）解析。

维州法律要求中介为在售住宅提供：指导价、郊区中位价、2 公里内近 6 个月最多 3 套可比成交。
这是现阶段唯一合法、免费的真实成交价来源。可比成交由卖方中介挑选，可能偏向支持其报价，置信度按 0.7 计。
用 `pdftotext -layout` 转文本后解析；兼容新版（Property Price Statement）和旧版（Statement of Information）表格。
"""
from __future__ import annotations

import re
import statistics
import subprocess
from datetime import datetime
from pathlib import Path

MONEY = r"\$\s?([\d,]{5,})"
DATE = r"(\d{1,2}/\d{1,2}/\d{4})"
CONFIDENCE = 0.7


def pdf_text(path: Path) -> str:
    return subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True, timeout=60).stdout


def _num(s):
    return float(s.replace(",", "")) if s else None


def _date(s):
    for fmt in ("%d/%m/%Y", "%d-%b-%y", "%d-%b-%Y", "%d %b %Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s.strip(), fmt).date().isoformat()
        except (AttributeError, TypeError, ValueError):
            continue
    return None


ANY_DATE = r"(\d{1,2}/\d{1,2}/\d{2,4}|\d{1,2}-[A-Za-z]{3}-\d{2,4}|\d{1,2} [A-Za-z]{3} \d{4})"
ANY_MONEY = r"\*?\$?\s?(\d{1,3}(?:,\d{3}){1,2}|\d{6,7})(?!\d)"


def _features(line: str) -> dict:
    """'House (Res)  5  2  2  N/A  697' → beds/baths/cars/floor/land。空列会错位：土地面积取最后一个数，室内面积只在 5 列齐全时取。"""
    toks = re.split(r"\s{2,}", line.strip())
    vals = []
    for t in toks[1:]:
        v = t.replace(",", "").replace("m²", "").replace("m2", "").replace("sqm", "").strip()
        try:
            vals.append(float(v))
        except ValueError:
            vals.append(None)
    get = lambda i: vals[i] if i < len(vals) else None
    land = get(4) if len(vals) >= 5 else (vals[-1] if len(vals) == 4 and vals[-1] and vals[-1] > 60 else None)
    return {"building_type": toks[0] if toks else None, "beds": get(0), "baths": get(1), "cars": get(2),
            "floor_sqm": get(3) if len(vals) >= 5 else None, "land_sqm": land}


def _block(blk: str) -> dict | None:
    a = re.search(r"Address\s+(.+?)\s*\n", blk)
    p = re.search(r"Sale price\s+" + MONEY + r"\s+Date of sale\s+" + DATE, blk)
    c = None
    if a and p and "Sale price" not in a.group(1):
        c = {"address": a.group(1).strip(), "price": _num(p.group(1)), "sold_date": _date(p.group(2))}
    else:  # 表头“Address  Sale price  Date of sale”下一至三行是数据，地址可能折行
        lines = blk.splitlines()
        hi = next((i for i, l in enumerate(lines) if "Sale price" in l and "Date of sale" in l), None)
        if hi is None:
            return None
        body = []
        for l in lines[hi + 1:]:
            if re.search(r"Key [Ff]eatures|Building Type", l):
                break
            if l.strip():
                body.append(l)
        txt = "\n".join(body)
        m = re.search(ANY_MONEY, txt)
        d = re.search(ANY_DATE, txt)
        if not m or not d:
            return None
        addr = re.sub(ANY_DATE, " ", re.sub(ANY_MONEY, " ", txt))
        addr = re.sub(r"\s+", " ", addr).strip(" ,*")
        c = {"address": addr, "price": _num(m.group(1)), "sold_date": _date(d.group(1))}
    if not c["address"] or c["address"].upper().startswith("N/A") or not c["price"]:
        return None
    lines = blk.splitlines()
    for i, l in enumerate(lines):
        if "Building Type" in l:
            for l2 in lines[i + 1:i + 5]:
                if re.match(r"^\s*[A-Za-z][A-Za-z ()/]*?\s{2,}(\d|-|N/A)", l2):
                    c.update(_features(l2))
                    break
            break
    return c


def parse(text: str) -> dict:
    out = {"format": "property_price_statement" if "Property Price Statement" in text else "statement_of_information",
           "comparables": []}
    m = re.search(r"Date prepared\s+" + DATE, text)
    out["date_prepared"] = _date(m.group(1)) if m else None
    m = re.search(r"Range between\s+" + MONEY + r"\s*&\s*" + MONEY, text)
    if m:
        out["price_low"], out["price_high"] = _num(m.group(1)), _num(m.group(2))
    else:
        m = re.search(r"Single price\s+" + MONEY, text)
        if m:
            out["price_low"] = out["price_high"] = _num(m.group(1))
    m = re.search(r"Seller's reserve price\s+" + MONEY, text)
    out["reserve"] = _num(m.group(1)) if m else None
    m = re.search(r"Median price\s+" + MONEY + r"\s+Property type\s+(\w+)\s+Suburb\s+([A-Za-z \-']+?)\s{2,}", text + "  ")
    if m:
        out["median"], out["median_type"], out["median_suburb"] = _num(m.group(1)), m.group(2), m.group(3).strip()
    m = re.search(r"Period: from\s+" + DATE + r"\s+to\s+" + DATE, text)
    if m:
        out["median_period"] = (_date(m.group(1)), _date(m.group(2)))
    # 本房屋特征（新版）
    m = re.search(r"Key features of the property.*?\n(?:.*\n){1,3}?\s*([A-Za-z][A-Za-z ()/]+?\s{2,}\d.*)\n", text)
    if m:
        out["subject"] = _features(m.group(1))
    # 新版可比成交块（各中介排版不同，逐块解析）
    for blk in re.split(r"Comparable property \d", text)[1:]:
        c = _block(blk)
        if c:
            out["comparables"].append(c)
    if not out["comparables"]:  # 旧版表格：地址  价格  日期
        for line in text.splitlines():
            m = re.match(r"^\s*(?:\d\)?\s+)?(\d+[A-Za-z]?/?\d*\s+[A-Za-z].+?)\s{2,}" + MONEY + r"\s+" + DATE, line)
            if m and "Median" not in line:
                out["comparables"].append({"address": m.group(1).strip(), "price": _num(m.group(2)), "sold_date": _date(m.group(3))})
    out["comparables"] = out["comparables"][:3]
    return out


def adjusted_prices(comps: list[dict], subject_land: float | None, elasticity: float = 0.35) -> list[float]:
    """按土地面积差调整可比成交价（与 jpis.value 的弹性假设一致）；面积缺失时不调整。"""
    res = []
    for c in comps:
        p = c.get("price")
        if not p:
            continue
        if subject_land and c.get("land_sqm"):
            p = p * (subject_land / c["land_sqm"]) ** elasticity
        res.append(round(p, -3))
    return res


def comps_estimate(adj: list[float]) -> dict | None:
    if not adj:
        return None
    mid = statistics.median(adj)
    half = 0.10 if len(adj) >= 3 else 0.125
    return {"expected": round(mid, -3), "low": round(mid * (1 - half), -3), "high": round(mid * (1 + half), -3), "n": len(adj),
            "spread": round((max(adj) - min(adj)) / mid * 100, 1)}
