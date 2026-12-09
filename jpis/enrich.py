"""房源补充数据：政府规划/地块/学区（Vicmap + DataVic）和中介价格说明里的可比成交。

- 每个来源失败互不影响；结果按版本写入，政府数据无变化时不重复写。
- 旧的风险条目被新快照取代时标记 resolved（resolved_note 注明原因），不删除历史。
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .adapters import soi as SOI
from .adapters import vicmap
from .db import now_utc


def _latest_geo(c, pid):
    return c.execute("SELECT * FROM property_geo WHERE property_id=? ORDER BY version DESC LIMIT 1", (pid,)).fetchone()


def enrich_property(c: sqlite3.Connection, pid: str, address: str, listed_land: float | None = None,
                    zones=None, fetch=None) -> dict:
    kw = {"fetch": fetch} if fetch else {}
    out = {"property_id": pid, "address": address, "status": "ok"}
    try:
        g = vicmap.geocode(address, **kw)
        if not g:
            out["status"] = "not_found"
            return out
        plan = vicmap.planning(g["lat"], g["lon"], **kw)
        pf = vicmap.parcel_feature(g["property_pfi"], **kw) if g.get("property_pfi") else None
        shp = vicmap.parcel(g["property_pfi"], feature=pf, **kw) if pf else None
        sp = vicmap.spatial(pf["geometry"], g["lat"], g["lon"], pfi=g.get("property_pfi"), **kw) if pf else None
        if shp is not None:
            # 存进地块快照：核查结果变化时写新版本；查询时间不进快照（property_geo.collected_at 已记录）
            shp["spatial"] = None if sp is None else {**sp, "meta": {k: v for k, v in sp["meta"].items() if k != "queried_at"}}
    except Exception as e:  # noqa: BLE001 — 网络或接口错误：记录后继续下一套
        out["status"] = f"failed: {type(e).__name__}: {e}"
        return out
    sch = zones.lookup(g["lat"], g["lon"]) if zones else None
    snap = (json.dumps(shp, sort_keys=True), json.dumps(plan["zones"], sort_keys=True), json.dumps(plan["overlays"], sort_keys=True),
            int(plan["bushfire_prone"]), json.dumps(sch, sort_keys=True, ensure_ascii=False))
    prev = _latest_geo(c, pid)
    now = now_utc()
    if prev is None or (prev["parcel_json"], prev["zones_json"], prev["overlays_json"], prev["bushfire_prone"], prev["schools_json"]) != snap:
        ver = (prev["version"] + 1) if prev else 1
        c.execute("""INSERT INTO property_geo(property_id,lat,lon,property_pfi,ezi_address,parcel_json,zones_json,overlays_json,
                     bushfire_prone,schools_json,source_id,collected_at,valid_from,confidence,version) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (pid, g["lat"], g["lon"], g.get("property_pfi"), g["ezi"], *snap, "vicmap_wfs", now, now[:10], 0.9, ver))
        for z in plan["zones"]:
            c.execute("INSERT INTO planning_overlays(property_id,zone,overlay_code,description,source_id,collected_at,valid_from,confidence,version) "
                      "VALUES(?,?,?,?,?,?,?,?,?)", (pid, z.get("zone_code"), None, z.get("zone_description"), "vicmap_wfs", now, now[:10], 0.9, ver))
        for o in plan["overlays"]:
            c.execute("INSERT INTO planning_overlays(property_id,zone,overlay_code,description,source_id,collected_at,valid_from,confidence,version) "
                      "VALUES(?,?,?,?,?,?,?,?,?)", (pid, None, o.get("zone_code"), o.get("zone_description"), "vicmap_wfs", now, now[:10], 0.9, ver))
        c.execute("UPDATE property_risks SET resolved=1, resolved_note=? WHERE property_id=? AND source_id='vicmap_wfs' AND resolved=0",
                  (f"被 {now[:10]} 的政府数据快照取代", pid))
        for r in vicmap.risks_from(plan, shp, listed_land) + vicmap.spatial_risks(sp):
            c.execute("INSERT INTO property_risks(property_id,risk_type,severity,detail,source_id,collected_at,valid_from,confidence,version) "
                      "VALUES(?,?,?,?,?,?,?,?,?)", (pid, r["risk_type"], r["severity"], r["detail"], "vicmap_wfs", now, now[:10], 0.9, ver))
        c.commit()
        out["changed"] = True
    out.update(geo=g, planning=plan, parcel=shp, schools=sch)
    return out


def import_soi(c: sqlite3.Connection, pid: str, pdf: Path, url: str | None = None, subject_land: float | None = None,
               text: str | None = None) -> dict:
    d = SOI.parse(text if text is not None else SOI.pdf_text(pdf))
    now = now_utc()
    land = subject_land or (d.get("subject") or {}).get("land_sqm")
    adj = SOI.adjusted_prices(d["comparables"], land)
    k = 0
    for comp in d["comparables"]:
        if not comp.get("price") or not comp.get("sold_date"):
            continue
        sub = comp["address"].split(" ")
        c.execute("""INSERT OR IGNORE INTO sold_properties(address,suburb,sold_date,price,method,prop_type,land_sqm,beds,baths,cars,
                     source_id,collected_at,valid_from,confidence,version) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)""",
                  (comp["address"], None, comp["sold_date"], comp["price"], None, comp.get("building_type"), comp.get("land_sqm"),
                   comp.get("beds"), comp.get("baths"), comp.get("cars"), "agency_soi", now, comp["sold_date"], SOI.CONFIDENCE))
        sid = c.execute("SELECT id FROM sold_properties WHERE address=? AND sold_date=? AND price=?",
                        (comp["address"], comp["sold_date"], comp["price"])).fetchone()["id"]
        if not c.execute("SELECT 1 FROM comparable_sales WHERE subject_property_id=? AND sold_id=?", (pid, sid)).fetchone():
            c.execute("INSERT INTO comparable_sales(subject_property_id,sold_id,similarity,adjustments_json,adjusted_price,created_at,model_version) "
                      "VALUES(?,?,?,?,?,?,?)", (pid, sid, None, json.dumps({"land_sqm": [land, comp.get("land_sqm")], "elasticity": 0.35,
                                                                            "source_url": url, "soi_date": d.get("date_prepared")}),
                                                adj[k] if k < len(adj) else None, now, "soi-v1"))
        k += 1
    c.commit()
    d["adjusted"] = adj
    d["estimate"] = SOI.comps_estimate(adj)
    return d


def comps_for(c: sqlite3.Connection, pid: str, max_age_days: int = 270) -> dict | None:
    rows = c.execute("""SELECT cs.adjusted_price, s.sold_date FROM comparable_sales cs JOIN sold_properties s ON s.id=cs.sold_id
                        WHERE cs.subject_property_id=? AND cs.adjusted_price IS NOT NULL
                        AND julianday('now') - julianday(s.sold_date) <= ?""", (pid, max_age_days)).fetchall()
    return SOI.comps_estimate([r["adjusted_price"] for r in rows])


def geo_extra(c: sqlite3.Connection, pid: str) -> dict:
    g = _latest_geo(c, pid)
    if not g:
        return {}
    return {"parcel": json.loads(g["parcel_json"]) if g["parcel_json"] != "null" else None,
            "zones": [z.get("zone_code") for z in json.loads(g["zones_json"])],
            "overlays": [o.get("zone_code") for o in json.loads(g["overlays_json"])],
            "bushfire_prone": bool(g["bushfire_prone"]),
            "schools": json.loads(g["schools_json"]) if g["schools_json"] not in (None, "null") else None}


def vetoes_for(c: sqlite3.Connection, pid: str) -> dict:
    """由已核查的风险生成否决/待核实字典；产权、结构始终待核实（需律师和验房）。未核查过规划的房源，规划/洪水/山火也待核实。"""
    v = {"title": "verify", "structure": "verify"}
    checked = _latest_geo(c, pid) is not None
    if not checked:
        v.update(planning="verify", flood="verify", bushfire="verify")
    for r in c.execute("SELECT risk_type, severity FROM property_risks WHERE property_id=? AND resolved=0", (pid,)):
        if r["severity"] in ("veto", "verify") and r["risk_type"] not in ("zone", "lot_shape"):
            key = {"land_area": "title", "noise": "planning"}.get(r["risk_type"], r["risk_type"])
            if v.get(key) != "veto":
                v[key] = r["severity"]
    return v
