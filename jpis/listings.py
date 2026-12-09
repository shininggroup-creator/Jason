"""房源监控引擎：跨平台合并、事件识别、价格追踪、预算筛选。

规则：
- 同一地址（规范化后）跨平台合并为一个房屋档案（properties），各平台原始记录分别保存在 listings。
- 房源从页面消失只记为 missing，连续 MISSING_DAYS 天后记为 withdrawn_or_unknown，绝不推断为已成交；
  只有平台明确标注 sold 或有成交记录时才记 sold。
- 挂牌指导价与成交价分开存放。
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import date

from tools.mel_property.listings_db import norm_address, parse_guide

from .db import now_utc

ACTIVE = ("for_sale", "under_offer", "under_contract", "auction", "passed_in", "unknown")  # 仍在市场上、需要跟踪的状态
MISSING_DAYS = 14
STATUS_ALIASES = {"for sale": "for_sale", "forsale": "for_sale", "available": "for_sale", "current": "for_sale",
                  "under offer": "under_offer", "underoffer": "under_offer", "under contract": "under_contract", "undercontract": "under_contract",
                  "passed in": "passed_in", "passed-in": "passed_in", "sold": "sold", "withdrawn": "withdrawn", "auction": "auction"}


def property_id(address: str) -> str:
    return "P-" + hashlib.sha1(norm_address(address).encode()).hexdigest()[:12]


def norm_status(s: str | None) -> str:
    """缺少状态时记为 unknown（待核实），不默认在售。"""
    s = (s or "").strip().lower().replace("_", " ")
    if not s:
        return "unknown"
    return STATUS_ALIASES.get(s, s.replace(" ", "_"))


def ensure_property(c: sqlite3.Connection, rec: dict, day: str) -> str:
    pid = property_id(rec["address"])
    row = c.execute("SELECT property_id FROM properties WHERE property_id=?", (pid,)).fetchone()
    if row is None:
        c.execute("""INSERT INTO properties(property_id,address,address_norm,suburb,postcode,prop_type,land_sqm,building_sqm,
                     beds,baths,cars,year_built,first_seen,last_seen) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (pid, rec["address"], norm_address(rec["address"]), rec.get("suburb"), rec.get("postcode"),
                   (rec.get("prop_type") or "house").lower(), rec.get("land_sqm"), rec.get("building_sqm"),
                   rec.get("beds"), rec.get("baths"), rec.get("cars"), rec.get("year_built"), day, day))
    else:
        # 后到的平台补充缺失字段，不覆盖已有值
        c.execute("""UPDATE properties SET last_seen=MAX(last_seen, ?), land_sqm=COALESCE(land_sqm, ?), building_sqm=COALESCE(building_sqm, ?),
                     beds=COALESCE(beds, ?), baths=COALESCE(baths, ?), cars=COALESCE(cars, ?), suburb=COALESCE(suburb, ?)
                     WHERE property_id=?""", (day, rec.get("land_sqm"), rec.get("building_sqm"), rec.get("beds"),
                                             rec.get("baths"), rec.get("cars"), rec.get("suburb"), pid))
    return pid


def _event(c, lid, pid, day, ev, lo, hi, status, detail, source_id):
    c.execute("""INSERT INTO listing_history(listing_id,property_id,observed_at,event,guide_low,guide_high,status,detail,source_id)
                 VALUES(?,?,?,?,?,?,?,?,?)""", (lid, pid, day, ev, lo, hi, status, detail, source_id))


def observe(c: sqlite3.Connection, rec: dict, *, platform: str, source_id: str, day: str | None = None) -> list[str]:
    """记录一次观察，返回本次识别出的事件列表。rec 需含 address；platform_key 缺省用 url 或地址。"""
    day = day or date.today().isoformat()
    pid = ensure_property(c, rec, day)
    key = str(rec.get("platform_key") or rec.get("url") or norm_address(rec["address"]))
    lid = f"{platform}:{hashlib.sha1(key.encode()).hexdigest()[:12]}"
    lo, hi = parse_guide(rec.get("guide_text") or "")
    status = norm_status(rec.get("status"))
    old = c.execute("SELECT * FROM listings WHERE listing_id=?", (lid,)).fetchone()
    events: list[str] = []
    if old is None:
        prev = c.execute("""SELECT status, missing_since FROM listings WHERE property_id=? ORDER BY last_seen DESC LIMIT 1""", (pid,)).fetchone()
        prior_sold = c.execute("SELECT 1 FROM sold_properties WHERE property_id=? AND sold_date < ?", (pid, day)).fetchone()
        if prev is not None and (prev["status"] in ("sold", "withdrawn", "withdrawn_or_unknown") or prev["missing_since"]):
            events.append("relisted")
        elif prev is not None and prev["status"] in ACTIVE:
            events.append("cross_platform_merge")   # 同一房屋在另一平台出现，合并档案
        elif prior_sold:
            events.append("relisted")
        else:
            events.append("new")
        c.execute("""INSERT INTO listings(listing_id,property_id,platform,platform_key,url,status,sale_method,auction_date,guide_text,
                     guide_low,guide_high,agency,listed_date,first_seen,last_seen,raw_json,source_id,collected_at,valid_from,confidence)
                     VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (lid, pid, platform, key, rec.get("url"), status, rec.get("sale_method"), rec.get("auction_date"),
                   rec.get("guide_text"), lo, hi, rec.get("agency"), rec.get("listed") or rec.get("listed_date"), day, day, json.dumps(rec, ensure_ascii=False),
                   source_id, now_utc(), day, rec.get("confidence", 0.7)))
    else:
        if old["missing_since"] or old["status"] in ("withdrawn", "withdrawn_or_unknown", "sold"):
            if status in ACTIVE:
                events.append("relisted")
        if lo is not None and old["guide_low"] is not None:
            mid_new, mid_old = (lo + hi) / 2, (old["guide_low"] + old["guide_high"]) / 2
            if mid_new < mid_old - 1:
                events.append("price_drop")
            elif mid_new > mid_old + 1:
                events.append("price_rise")
        if status != old["status"] and "relisted" not in events:
            events.append({"sold": "sold", "passed_in": "passed_in", "under_offer": "under_offer",
                           "withdrawn": "withdrawn"}.get(status, "status_change"))
        if rec.get("auction_date") and rec.get("auction_date") != old["auction_date"]:
            events.append("auction_scheduled")
        c.execute("""UPDATE listings SET status=?, last_seen=?, missing_since=NULL, guide_text=COALESCE(?, guide_text),
                     guide_low=COALESCE(?, guide_low), guide_high=COALESCE(?, guide_high), auction_date=COALESCE(?, auction_date),
                     url=COALESCE(?, url), raw_json=?, collected_at=?, version=version+1 WHERE listing_id=?""",
                  (status, day, rec.get("guide_text"), lo, hi, rec.get("auction_date"), rec.get("url"),
                   json.dumps(rec, ensure_ascii=False), now_utc(), lid))
    for ev in events:
        _event(c, lid, pid, day, ev, lo, hi, status, None, source_id)
    if status == "sold" and rec.get("sold_price"):
        c.execute("""INSERT OR IGNORE INTO sold_properties(property_id,address,suburb,sold_date,price,method,prop_type,land_sqm,
                     source_id,collected_at,valid_from,confidence) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (pid, rec["address"], rec.get("suburb"), rec.get("sold_date") or day, float(rec["sold_price"]),
                   rec.get("sale_method"), (rec.get("prop_type") or "house").lower(), rec.get("land_sqm"), source_id, now_utc(), day, 0.8))
    c.commit()
    return events


def close_run(c: sqlite3.Connection, *, platform: str, seen_keys: set[str] | None, day: str, source_id: str,
              complete: bool) -> dict:
    """一次平台扫描结束后处理“未出现”的房源。complete=False（扫描不完整、分页缺失、来源失败）时不做任何推断。"""
    if not complete or seen_keys is None:
        return {"missing": 0, "withdrawn_or_unknown": 0, "skipped": True}
    seen_ids = {f"{platform}:{hashlib.sha1(k.encode()).hexdigest()[:12]}" for k in seen_keys}
    out = {"missing": 0, "withdrawn_or_unknown": 0, "skipped": False}
    for r in c.execute("SELECT * FROM listings WHERE platform=? AND status IN (%s)" % ",".join("?" * len(ACTIVE)), (platform, *ACTIVE)).fetchall():
        if r["listing_id"] in seen_ids:
            continue
        if not r["missing_since"]:
            c.execute("UPDATE listings SET missing_since=? WHERE listing_id=?", (day, r["listing_id"]))
            _event(c, r["listing_id"], r["property_id"], day, "missing", None, None, r["status"], "本次扫描未出现；不等于已成交", source_id)
            out["missing"] += 1
        elif (date.fromisoformat(day) - date.fromisoformat(r["missing_since"])).days >= MISSING_DAYS:
            c.execute("UPDATE listings SET status='withdrawn_or_unknown' WHERE listing_id=?", (r["listing_id"],))
            _event(c, r["listing_id"], r["property_id"], day, "withdrawn_or_unknown", None, None, "withdrawn_or_unknown",
                   f"连续 {MISSING_DAYS} 天未出现，状态未知（可能撤盘或私下成交，需核实）", source_id)
            out["withdrawn_or_unknown"] += 1
    c.commit()
    return out


def stale(c: sqlite3.Connection, day: str, days: int) -> list[sqlite3.Row]:
    """长期未成交：房屋档案下最早的活跃挂牌超过 days 天。"""
    return c.execute("""SELECT p.property_id, p.address, MIN(COALESCE(l.listed_date, l.first_seen)) AS first_seen FROM listings l
        JOIN properties p ON p.property_id=l.property_id WHERE l.status IN (%s) AND l.missing_since IS NULL
        GROUP BY p.property_id HAVING julianday(?) - julianday(MIN(COALESCE(l.listed_date, l.first_seen))) >= ?""" % ",".join("?" * len(ACTIVE)),
                     (*ACTIVE, day, days)).fetchall()


def budget_band(lo: float | None, hi: float | None, cfg, mode: str | None = None) -> str:
    """返回 in / stretch / over / unknown。mode：price（纯房价）或 all_in（含印花税及费用）；
    未指定时用配置的口径，口径未确认则按纯房价。预算未配置时返回 unknown，不做假设。"""
    mode = mode or cfg.budget_mode or "price"
    if mode == "either":  # 两种口径都可以，看性价比：筛选用较宽的纯房价口径，含税费口径另列
        mode = "price"
    cap = cfg.budget_price if mode == "price" else None
    if mode == "all_in" and cfg.budget_all_in:
        from tools.mel_property.costs import max_price_for_all_in
        cap = max_price_for_all_in(cfg.budget_all_in)
    if cap is None or lo is None:
        return "unknown"
    if hi <= cap:
        return "in"
    if lo <= cap * (1 + cfg.stretch_pct / 100):
        return "stretch"
    return "over"


def active_properties(c: sqlite3.Connection) -> list[dict]:
    """每个房屋档案一行，合并各平台的最新指导价（取各平台中最低的区间下限、对应上限）。"""
    rows = c.execute("""SELECT p.*, l.platform, l.url, l.status, l.guide_text, l.guide_low, l.guide_high, l.auction_date,
        l.sale_method, l.agency, COALESCE(l.listed_date, l.first_seen) AS listed FROM properties p JOIN listings l ON l.property_id=p.property_id
        WHERE l.status IN (%s) AND l.missing_since IS NULL ORDER BY p.property_id, l.guide_low""" % ",".join("?" * len(ACTIVE)), ACTIVE).fetchall()
    merged: dict[str, dict] = {}
    for r in rows:
        d = merged.setdefault(r["property_id"], {**dict(r), "platforms": [], "urls": []})
        d["platforms"].append(r["platform"])
        if r["url"]:
            d["urls"].append(r["url"])
        d["listed"] = min(d["listed"], r["listed"])
    return list(merged.values())


def events_on(c: sqlite3.Connection, day: str) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for r in c.execute("""SELECT h.*, p.address FROM listing_history h JOIN properties p ON p.property_id=h.property_id
                          WHERE h.observed_at=? ORDER BY h.id""", (day,)).fetchall():
        out.setdefault(r["event"], []).append(dict(r))
    return out
