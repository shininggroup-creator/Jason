"""房源追踪数据库（SQLite）：去重、价格变化、状态变化、每日对比。

数据库文件默认放 private/mel_property/listings.sqlite（不提交）。只记录合法公开来源获得的信息。
挂牌指导价与成交价分字段存放，绝不混用。
"""
from __future__ import annotations

import hashlib
import re
import sqlite3
from datetime import date
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS listings(
  id TEXT PRIMARY KEY, address TEXT, suburb TEXT, postcode TEXT, prop_type TEXT,
  land_sqm REAL, beds INTEGER, baths INTEGER, cars INTEGER, first_seen TEXT, last_seen TEXT,
  status TEXT, sale_method TEXT, auction_date TEXT, agency TEXT, urls TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS events(
  listing_id TEXT, day TEXT, kind TEXT, guide_low REAL, guide_high REAL, guide_text TEXT,
  sold_price REAL, status TEXT, source TEXT);
CREATE INDEX IF NOT EXISTS ev_l ON events(listing_id, day);
"""
ABBR = {"street": "st", "road": "rd", "avenue": "ave", "court": "ct", "crescent": "cres", "drive": "dr",
        "place": "pl", "grove": "gr", "parade": "pde", "close": "cl", "terrace": "tce", "boulevard": "bvd",
        "highway": "hwy", "lane": "ln", "square": "sq", "circuit": "cct", "way": "way"}


def norm_address(addr: str) -> str:
    a = addr.lower().replace(",", " ")
    a = re.sub(r"\b(vic|victoria)\b", " ", a)
    a = re.sub(r"\b3\d{3}\b", " ", a)
    words = [ABBR.get(w, w) for w in re.findall(r"[a-z0-9/]+", a)]
    return " ".join(words)


def listing_id(addr: str) -> str:
    return hashlib.sha1(norm_address(addr).encode()).hexdigest()[:12]


def parse_guide(text: str) -> tuple[float | None, float | None]:
    """把 “$1,050,000 - $1,150,000” “$1.1m” “Offers over $980k” 解析成区间；解析不了返回 None。"""
    t = text.lower().replace(",", "")
    nums = []
    for m in re.finditer(r"\$?\s*(\d+(?:\.\d+)?)\s*(m|mil|million|k)?", t):
        v, u = float(m.group(1)), m.group(2)
        if u in ("m", "mil", "million"):
            v *= 1_000_000
        elif u == "k":
            v *= 1_000
        if v >= 100_000:
            nums.append(v)
    if not nums:
        return None, None
    return min(nums), max(nums)


class DB:
    def __init__(self, path="private/mel_property/listings.sqlite"):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.c = sqlite3.connect(path)
        self.c.executescript(SCHEMA)

    def upsert(self, rec: dict, day: str | None = None, source: str = "") -> str:
        """写入一条观察；返回事件类型：new / price_change / status_change / relisted / unchanged。"""
        day = day or date.today().isoformat()
        lid = listing_id(rec["address"])
        lo, hi = parse_guide(rec.get("guide_text", ""))
        cur = self.c.execute("SELECT status FROM listings WHERE id=?", (lid,)).fetchone()
        last = self.c.execute("SELECT guide_low,guide_high,status FROM events WHERE listing_id=? ORDER BY day DESC, rowid DESC LIMIT 1", (lid,)).fetchone()
        status = rec.get("status", "for_sale")
        if cur is None:
            kind = "new"
            self.c.execute("INSERT INTO listings VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                lid, rec["address"], rec.get("suburb"), rec.get("postcode"), rec.get("prop_type", "house"),
                rec.get("land_sqm"), rec.get("beds"), rec.get("baths"), rec.get("cars"), day, day, status,
                rec.get("sale_method"), rec.get("auction_date"), rec.get("agency"), rec.get("url", ""), rec.get("notes", "")))
        else:
            if cur[0] in ("sold", "withdrawn") and status == "for_sale":
                kind = "relisted"
            elif last and status != last[2]:
                kind = "status_change"
            elif last and (lo, hi) != (last[0], last[1]) and lo is not None:
                kind = "price_change"
            else:
                kind = "unchanged"
            self.c.execute("UPDATE listings SET last_seen=?, status=?, auction_date=COALESCE(?,auction_date) WHERE id=?",
                           (day, status, rec.get("auction_date"), lid))
        if kind != "unchanged":
            self.c.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?)", (
                lid, day, kind, lo, hi, rec.get("guide_text", ""), rec.get("sold_price"), status, source))
        self.c.commit()
        return kind

    def stale(self, day: str, days: int = 60) -> list[tuple]:
        """长期未成交：首次出现超过 days 天仍在售。"""
        return self.c.execute("SELECT address, first_seen FROM listings WHERE status='for_sale' AND julianday(?)-julianday(first_seen)>=?", (day, days)).fetchall()

    def diff(self, day: str) -> dict[str, list[str]]:
        rows = self.c.execute("SELECT l.address, e.kind FROM events e JOIN listings l ON l.id=e.listing_id WHERE e.day=?", (day,)).fetchall()
        out: dict[str, list[str]] = {}
        for a, k in rows:
            out.setdefault(k, []).append(a)
        return out
