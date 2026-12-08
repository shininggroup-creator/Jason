"""CSV / Excel / 人工导入与 VG 文件导入。导入必须指定已登记的 source_id，并对每行做质量检查，坏行记录而不中断。"""
from __future__ import annotations

import csv
import re
import sqlite3
from pathlib import Path

from .. import sources
from ..db import now_utc
from .base import write_series

PERIOD_RE = re.compile(r"^\d{4}(-Q[1-4]|-\d{2})?$")
DWELLING = {"house", "townhouse", "unit", "apartment", "all"}


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")


def _rows(path: str | Path) -> list[dict]:
    p = Path(path)
    if p.suffix.lower() in (".xlsx", ".xlsm"):
        import pandas as pd
        return pd.read_excel(p).astype(object).where(lambda d: d.notna(), None).to_dict("records")
    with p.open(newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def import_historical(c: sqlite3.Connection, path: str | Path, source_id: str, default_conf: float = 0.7) -> dict:
    """列：region, dwelling_type, series_type, freq, period, value[, n_sales, confidence, valid_from]"""
    sources.get(c, source_id)
    stats = {"inserted": 0, "revised": 0, "unchanged": 0, "rejected": []}
    for i, r in enumerate(_rows(path), 2):
        try:
            dt = str(r["dwelling_type"]).strip().lower()
            if dt not in DWELLING:
                raise ValueError(f"dwelling_type 非法：{dt}（不得混合房屋类型）")
            st = str(r["series_type"]).strip().lower()
            if st not in ("median", "index", "repeat_sales"):
                raise ValueError(f"series_type 非法：{st}")
            per = str(r["period"]).strip()
            if not PERIOD_RE.match(per):
                raise ValueError(f"period 格式非法：{per}")
            val = float(r["value"])
            if val <= 0:
                raise ValueError("value 必须为正")
            n = r.get("n_sales")
            out = write_series(c, "historical_prices",
                               {"region": str(r["region"]).strip(), "dwelling_type": dt, "series_type": st, "freq": str(r["freq"]).strip().upper()},
                               per, val, source_id=source_id, valid_from=r.get("valid_from") or None,
                               confidence=float(r.get("confidence") or default_conf),
                               extra={"n_sales": int(float(n)) if n not in (None, "") else None})
            stats[out] += 1
        except (KeyError, ValueError, TypeError) as e:
            stats["rejected"].append(f"第 {i} 行：{e}")
    c.commit()
    return stats


def import_sold(c: sqlite3.Connection, path: str | Path, source_id: str, default_conf: float = 0.7) -> dict:
    """列：address, suburb, sold_date, price(可空=未披露), method, prop_type, land_sqm, building_sqm, beds, baths, cars, lat, lon"""
    from ..listings import ensure_property
    sources.get(c, source_id)
    stats = {"inserted": 0, "duplicate": 0, "rejected": []}
    for i, r in enumerate(_rows(path), 2):
        try:
            addr = str(r["address"]).strip()
            if not addr:
                raise ValueError("缺地址")
            price = r.get("price")
            price = float(str(price).replace("$", "").replace(",", "")) if price not in (None, "") else None
            num = lambda k: float(r[k]) if r.get(k) not in (None, "") else None  # noqa: E731
            pid = ensure_property(c, {"address": addr, "suburb": r.get("suburb"), "prop_type": r.get("prop_type") or "house",
                                      "land_sqm": num("land_sqm")}, str(r.get("sold_date") or now_utc()[:10]))
            cur = c.execute("""INSERT OR IGNORE INTO sold_properties(property_id,address,suburb,sold_date,price,price_withheld,method,
                prop_type,land_sqm,building_sqm,beds,baths,cars,lat,lon,source_id,collected_at,valid_from,confidence)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
                pid, addr, r.get("suburb"), r.get("sold_date"), price, 1 if price is None else 0, r.get("method"),
                (r.get("prop_type") or "house").lower(), num("land_sqm"), num("building_sqm"), num("beds"), num("baths"),
                num("cars"), num("lat"), num("lon"), source_id, now_utc(), r.get("sold_date"), default_conf))
            stats["inserted" if cur.rowcount else "duplicate"] += 1
        except (KeyError, ValueError, TypeError) as e:
            stats["rejected"].append(f"第 {i} 行：{e}")
    c.commit()
    return stats


def import_suburbs(c: sqlite3.Connection, path: str | Path, source_id: str) -> int:
    """列：name, postcode, lga, dist_cbd_km, train(Y/N)"""
    sources.get(c, source_id)
    n = 0
    for r in _rows(path):
        c.execute("""INSERT INTO suburbs(suburb_id,name,postcode,lga,dist_cbd_km,train,source_id,collected_at,confidence)
                     VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(suburb_id) DO UPDATE SET postcode=excluded.postcode,
                     lga=excluded.lga, dist_cbd_km=excluded.dist_cbd_km, train=excluded.train, version=version+1,
                     collected_at=excluded.collected_at""",
                  (slug(r["name"]), r["name"].strip(), r.get("postcode"), r.get("lga"),
                   float(r["dist_cbd_km"]) if r.get("dist_cbd_km") not in (None, "") else None,
                   {"Y": 1, "N": 0}.get(str(r.get("train", "")).upper()), source_id, now_utc(), 0.7))
        n += 1
    c.commit()
    return n


def import_vg_file(c: sqlite3.Connection, path: str | Path) -> dict:
    """VG 郊区独立屋年度中位价文件（Jason 手动下载）。"""
    from tools.mel_property.vg_import import parse
    stats = {"inserted": 0, "revised": 0, "unchanged": 0}
    for r in parse(str(path)):
        out = write_series(c, "historical_prices", {"region": r["suburb"], "dwelling_type": "house", "series_type": "median", "freq": "Y"},
                           str(r["year"]), r["median"], source_id="vg_vpsr", confidence=0.85)
        stats[out] += 1
    c.commit()
    return stats


def import_listings(c: sqlite3.Connection, path: str | Path, *, platform: str, source_id: str, day: str,
                    complete: bool = False) -> dict:
    """导入一次房源扫描结果（CSV/TSV/Excel）。列：address, suburb, guide_text, status, sale_method, auction_date,
    land_sqm, beds, baths, cars, agency, url, platform_key。complete=True 表示这是该平台的完整扫描，才会处理“消失”的房源。"""
    from .. import listings as L
    sources.get(c, source_id)
    p = Path(path)
    if p.suffix.lower() == ".tsv":
        with p.open(newline="", encoding="utf-8-sig") as fh:
            rows = list(csv.DictReader(fh, delimiter="\t"))
    else:
        rows = _rows(p)
    stats: dict = {"events": {}, "rejected": [], "rows": 0}
    seen = set()
    for i, r in enumerate(rows, 2):
        try:
            if not (r.get("address") or "").strip():
                raise ValueError("缺地址")
            rec = {k: (v if v not in ("", None) else None) for k, v in r.items()}
            for k in ("land_sqm", "building_sqm"):
                if rec.get(k) is not None:
                    rec[k] = float(rec[k])
            for k in ("beds", "baths", "cars"):
                if rec.get(k) is not None:
                    rec[k] = int(float(rec[k]))
            for ev in L.observe(c, rec, platform=platform, source_id=source_id, day=day):
                stats["events"][ev] = stats["events"].get(ev, 0) + 1
            from tools.mel_property.listings_db import norm_address
            seen.add(str(rec.get("platform_key") or rec.get("url") or norm_address(rec["address"])))
            stats["rows"] += 1
        except (ValueError, TypeError, KeyError) as e:
            stats["rejected"].append(f"第 {i} 行：{e}")
    stats["close"] = L.close_run(c, platform=platform, seen_keys=seen, day=day, source_id=source_id, complete=complete and not stats["rejected"])
    return stats
