"""中介官网房源发现（Jellis Craig / Barry Plant / Fletchers / Buxton）：每日采集在售房源，输出 import_listings 可读的 TSV。

规则：
- 只访问四家中介官网（含 www 与不带 www 的同一域名）；价格说明 PDF 只记录链接，不下载。
- 每次运行先读 robots.txt（user-agent *），站点地图或详情页路径被禁止 → 抛出 SourceBlocked，该中介本次不采集。
- 每家中介独立限速（≥2.5 秒；Fletchers ≥5.5 秒，robots 写了更长的 Crawl-delay 则按 robots）。
- 遇到人机验证 / Cloudflare 挑战页 / 429 → 立即停止该中介，不绕过。
- 先用站点地图里的地址 slug 按目标郊区筛选，再抓详情页；JSON 缓存让每日运行只抓新链接，已知链接每 N 天复查一次。
- 解析优先用结构化数据（__NEXT_DATA__、Next.js RSC 数据、meta、title）；拿不到的字段留空（None），不猜。指导价原文保留。
"""
from __future__ import annotations

import csv
import html as htmllib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable

from .base import RateLimiter, SourceBlocked

UA = "Mozilla/5.0 (compatible; JPIS research)"
BUDGET_HIGH = 1_312_500          # 指导价上限超过此数 → 预算外
ACTIVE = ("for_sale", "under_offer", "under_contract")
TERMINAL = ("sold", "leased", "for_lease", "gone")   # 终态：缓存后不再复查

# TSV 列：import_listings 需要的 13 列 + 类型 + 额外信息（额外列进入 raw_json，不影响导入）
COLUMNS = ["address", "suburb", "guide_text", "status", "sale_method", "auction_date", "land_sqm", "beds", "baths", "cars",
           "agency", "url", "platform_key", "prop_type", "postcode", "soi_url", "listed_date", "flags"]

STREET_TYPES = {
    "street", "road", "avenue", "court", "crescent", "grove", "close", "drive", "parade", "place", "terrace", "highway", "lane",
    "way", "boulevard", "boulevarde", "circuit", "square", "rise", "walk", "track", "mews", "esplanade", "glade", "link", "loop",
    "parkway", "promenade", "row", "wynd", "nook", "retreat", "chase", "concourse", "meander", "pathway", "plaza", "circle",
    "alley", "approach", "brace", "bend", "corso", "elbow", "fairway", "junction", "pocket", "strip", "turn",
    "st", "rd", "ave", "ct", "cres", "gr", "cl", "dr", "pde", "pl", "tce", "hwy", "ln", "bvd", "cct", "sq",
}   # 只用于没有目标郊区时的启发式切分；故意不含 hill / glen / park / view 等常见于郊区名的词

# 物业类型原文 → 标准类型；未列出的保留小写原文（筛选时标记为“类型不明”）
TYPE_MAP = {
    "house": "house", "townhouse": "townhouse", "town house": "townhouse",
    "unit": "unit", "apartment": "apartment", "flat": "apartment", "studio": "apartment", "penthouse": "apartment",
    "land": "land", "residential land": "land", "vacant land": "land", "land/development": "land",
}
KEEP_TYPES = {"house", "townhouse"}
DROP_TYPES = {"apartment", "unit", "land"}


class HTTPStatus(Exception):
    """抓取返回非 200（带状态码）。"""

    def __init__(self, code: int, url: str = ""):
        super().__init__(f"HTTP {code} {url}")
        self.code, self.url = code, url


# ------------------------------------------------------------------ 地址 slug 解析

def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (name or "").replace("\xa0", " ").lower()).strip("-")


def _title_words(tokens: list[str]) -> str:
    return " ".join(t.upper() if re.fullmatch(r"\d+[a-z]?", t) else t.capitalize() for t in tokens)


def split_slug(slug: str, suburb_slugs: dict[str, str] | None = None) -> tuple[str | None, str | None]:
    """'32-packham-street-box-hill-north' → ('32 Packham Street', 'Box Hill North')。

    给了目标郊区（slug → 名称）时按最长后缀匹配郊区，准确；否则按街道类型词切分（启发式，切不开返回 (None, None)）。
    '1-6-xxx' 这类编号保留为 '1-6'（可能是 1/6 也可能是 1–6，不猜）。"""
    toks = [t for t in slug.lower().split("-") if t]
    if suburb_slugs:
        for n in range(min(4, len(toks) - 1), 0, -1):
            cand = "-".join(toks[-n:])
            if cand in suburb_slugs:
                street = toks[:-n]
                return _street(street), suburb_slugs[cand]
        return None, None
    first_word = next((i for i, t in enumerate(toks) if not re.fullmatch(r"\d+[a-z]?", t)), None)
    if not first_word:
        return None, None
    for i in range(first_word + 1, len(toks) - 1):   # 街道名至少一个词，郊区至少一个词
        if toks[i] in STREET_TYPES:
            return _street(toks[:i + 1]), _title_words(toks[i + 1:])
    return None, None


def _street(tokens: list[str]) -> str | None:
    if not tokens:
        return None
    nums = []
    while tokens and re.fullmatch(r"\d+[a-z]?", tokens[0]):
        nums.append(tokens.pop(0).upper())
    head = "-".join(nums)
    rest = _title_words(tokens)
    return (head + " " + rest).strip() or None


# ------------------------------------------------------------------ 通用 HTML 工具

def _text(fragment: str | None) -> str | None:
    if fragment is None:
        return None
    t = re.sub(r"<[^>]+>", " ", fragment)
    t = htmllib.unescape(t).replace("\xa0", " ")
    t = re.sub(r"\s+", " ", t).strip()
    return t or None


def _meta(page: str, key: str) -> str | None:
    for pat in (rf'<meta[^>]+(?:name|property)="{re.escape(key)}"[^>]*content="([^"]*)"',
                rf'<meta[^>]+content="([^"]*)"[^>]*(?:name|property)="{re.escape(key)}"'):
        m = re.search(pat, page, re.I)
        if m:
            return _text(m.group(1))
    return None


def _title(page: str) -> str | None:
    m = re.search(r"<title[^>]*>(.*?)</title>", page, re.S | re.I)
    return _text(m.group(1)) if m else None


TITLE_RE = re.compile(r"^(?P<street>.+?),\s*(?P<suburb>[^,]+?),?\s+VIC,?\s*(?P<pc>\d{4})\s*[-–]\s*(?P<tail>.+)$", re.I)


def parse_title(title: str | None) -> dict:
    """'32 Packham Street, Box Hill North, VIC 3129 - House for Sale' → 地址、郊区、邮编、类型原文、标题状态。"""
    out: dict = {}
    m = TITLE_RE.match(title or "")
    if not m:
        return out
    out["street"], out["suburb"], out["postcode"] = m.group("street").strip(), m.group("suburb").strip(), m.group("pc")
    tail = m.group("tail").split("|")[0].strip()
    tm = re.match(r"^(?P<type>.*?)\s*\b(?P<what>for sale|for lease|for rent|auction|sold|leased|under offer)\b", tail, re.I)
    if tm:
        out["type_raw"] = tm.group("type").strip() or None
        out["title_status"] = tm.group("what").lower()
    return out


def norm_type(raw: str | None) -> str | None:
    if not raw:
        return None
    r = re.sub(r"\s+", " ", raw.strip().lower())
    return TYPE_MAP.get(r, r)


def _num(s) -> float | None:
    try:
        v = float(str(s).replace(",", ""))
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None


def _int(s) -> int | None:
    v = _num(s)
    return int(v) if v is not None else None


def land_to_sqm(value, unit: str | None) -> float | None:
    v = _num(value)
    if v is None:
        return None
    u = (unit or "").lower().replace(" ", "")
    if u in ("", "sqm", "m2", "m²", "squaremetre", "squaremetres", "squaremeter", "squaremeters", "sq.m", "sqm.", "square"):
        return round(v, 1)
    if u.startswith("acre"):
        return round(v * 4046.856, 1)
    if u.startswith("hectare") or u == "ha":
        return round(v * 10000, 1)
    return None


MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
DAYS = {d: i for i, d in enumerate(["mon", "tue", "wed", "thu", "fri", "sat", "sun"])}


def parse_auction_date(text: str | None, ref: date) -> str | None:
    """'Thu, 17 December 6:30PM' / '12th December 2026 10:00am' / 'Sat 12th Dec.' → 'YYYY-MM-DD'。

    缺年份时取参考日附近（参考日前 60 天以内算今年，否则明年），并用星期几校验；校验不过返回 None。"""
    if not text:
        return None
    t = text.lower()
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?([a-z]{3,9})\.?,?\s*(\d{4})?", t)
    if m and m.group(2)[:3] in MONTHS:
        d, mon, yr = int(m.group(1)), MONTHS[m.group(2)[:3]], m.group(3)
    else:
        m = re.search(r"\b([a-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s*(\d{4})?", t)
        if not (m and m.group(1)[:3] in MONTHS):
            return None
        d, mon, yr = int(m.group(2)), MONTHS[m.group(1)[:3]], m.group(3)
    wd = re.search(r"\b(mon|tue|wed|thu|fri|sat|sun)[a-z]*\b", t)
    years = [int(yr)] if yr else [ref.year - 1, ref.year, ref.year + 1]
    cands = []
    for y in years:
        try:
            dt = date(y, mon, d)
        except ValueError:
            continue
        if not yr and not (ref - timedelta(days=60) <= dt <= ref + timedelta(days=305)):
            continue
        if wd and dt.weekday() != DAYS[wd.group(1)]:
            continue
        cands.append(dt)
    return cands[0].isoformat() if len(cands) == 1 else None


def _sale_method_from_text(t: str | None) -> str | None:
    s = (t or "").lower()
    if "auction" in s:
        return "auction"
    if re.search(r"expressions? of interest|\beoi\b", s):
        return "eoi"
    if "tender" in s:
        return "tender"
    if "set date" in s or "set sale" in s:
        return "set_date"
    if "private sale" in s:
        return "private_sale"
    return None


def _status_from_text(t: str | None) -> str | None:
    s = (t or "").lower()
    if "sold" in s:
        return "sold"
    if "under contract" in s:
        return "under_contract"
    if "under offer" in s:
        return "under_offer"
    if "leased" in s:
        return "leased"
    if "for lease" in s or "for rent" in s:
        return "for_lease"
    if "for sale" in s or "auction" in s:
        return "for_sale"
    return None


DESC_RE = re.compile(r"^(?P<type>.+?) for (?P<what>sale|lease|rent) at (?P<addr>.+?VIC,? \d{4})\.\s*(?P<guide>.*?)\.?\s*View property", re.I)


def _listonce_desc(page: str) -> dict:
    """Jellis / Buxton 的 meta description：'House for Sale at 地址, VIC 3129. $1,100,000 - $1,200,000. View property ...'"""
    m = DESC_RE.match(_meta(page, "description") or "")
    if not m:
        return {}
    return {"type_raw": m.group("type").strip(), "what": m.group("what").lower(), "guide": m.group("guide").strip() or None}


# ------------------------------------------------------------------ 各中介详情页解析

def _base(agency: str, url: str) -> dict:
    cfg = AGENCIES[agency]
    m = cfg["url_re"].match(url)
    lid = m.group("id") if m else None
    rec = {k: None for k in COLUMNS}
    rec.update({"agency": cfg["name"], "url": url, "platform_key": f"{agency}:{lid}" if lid else url, "flags": None})
    return rec


def _apply_title(rec: dict, page: str) -> dict:
    t = parse_title(_title(page) or _meta(page, "og:title"))
    if t.get("street"):
        rec["address"] = f"{t['street']}, {t['suburb']}"
        rec["suburb"], rec["postcode"] = t["suburb"], t["postcode"]
    return t


def parse_jellis(html: str, url: str) -> dict:
    rec = _base("jellis", url)
    t = _apply_title(rec, html)
    d = _listonce_desc(html)
    rec["prop_type"] = norm_type(d.get("type_raw") or t.get("type_raw"))
    # 主信息块：<p>方式/状态</p> ... <h3>价格</h3>，然后是 aria-label="3 Bed" 等
    m = re.search(r"<p>\s*([^<]{1,200}?)\s*</p>\s*</div>\s*<div[^>]*>\s*<h3[^>]*>\s*([^<]*?)\s*</h3>", html)
    head, price = [], None
    if m:
        pre = html[max(0, m.start() - 800):m.start()]
        head = [x for x in (_text(p) for p in re.findall(r"<p[^>]*>([^<]{1,200})</p>", pre)) if x]
        head = [x for x in head if re.search(r"sale|offer|auction|sold|lease|interest|eoi|tender|exclusive", x, re.I)][-2:]
        head.append(_text(m.group(1)))
        price = _text(m.group(2))
    headtxt = " | ".join(h for h in head if h)
    status = _status_from_text(headtxt)
    if t.get("title_status") in ("for lease", "for rent") or d.get("what") in ("lease", "rent"):
        status = "leased" if status in ("leased", "sold") else "for_lease"
    rec["status"] = status or _status_from_text(t.get("title_status")) or None
    rec["sale_method"] = _sale_method_from_text(headtxt)
    am = re.search(r"auction\s*[-:–]\s*(.+)", headtxt, re.I)
    if am:
        rec["auction_date"] = parse_auction_date(am.group(1), _ref_date())
    if rec["status"] == "sold":
        rec["guide_text"] = d.get("guide")
        rec["sold_price_text"] = price
    else:
        rec["guide_text"] = price or d.get("guide")
    # 卧室等图标紧跟在价格后；截到第一个链接 / 列表项为止，避免读到页面下方“相关房源”的数字
    blk = re.split(r"<a\s|<li[\s>]|<picture", html[m.end():m.end() + 4000])[0] if m else ""
    for key, col in (("Bed", "beds"), ("Bath", "baths"), ("Car", "cars")):
        mm = re.search(rf'aria-label="(\d+) {key}s?"', blk)
        rec[col] = int(mm.group(1)) if mm else None
    lm = re.search(r"Land size:\s*([\d,.]+)\s*(square metres?|sqm|m2|m²|acres?|hectares?|ha)\b", html, re.I)
    if lm:
        rec["land_sqm"] = land_to_sqm(lm.group(1), lm.group(2).replace("square metres", "sqm").replace("square metre", "sqm"))
    else:
        am2 = re.search(r'aria-label="([\d,.]+) m<sup>2</sup> Area"', blk)
        rec["land_sqm"] = land_to_sqm(am2.group(1), "sqm") if am2 else None
    lid = rec["platform_key"].split(":")[-1]
    sois = re.findall(r"https://images\.listonce\.com\.au/documents/(\d+)/(statementofinformation-[^\"'\s<>\\]+?\.pdf)", html)
    pick = [f"https://images.listonce.com.au/documents/{i}/{f}" for i, f in sois if i == lid] or \
           [f"https://images.listonce.com.au/documents/{i}/{f}" for i, f in sois]
    rec["soi_url"] = pick[0] if pick else None
    return rec


def _find_dict(o, pred):
    if isinstance(o, dict):
        if pred(o):
            return o
        for v in o.values():
            r = _find_dict(v, pred)
            if r is not None:
                return r
    elif isinstance(o, list):
        for v in o:
            r = _find_dict(v, pred)
            if r is not None:
                return r
    return None


def parse_barryplant(html: str, url: str) -> dict:
    rec = _base("barryplant", url)
    t = _apply_title(rec, html)
    pd = None
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if m:
        try:
            pd = _find_dict(json.loads(m.group(1)), lambda o: "address_display_string" in o and "bedrooms" in o)
        except ValueError:
            pd = None
    page = html.replace("\\/", "/")
    if pd:
        disp = (pd.get("address_display_string") or "").replace("\xa0", " ")
        am = re.match(r"^(.*?),\s*VIC\b", disp, re.I)
        if am:
            rec["address"] = am.group(1).strip()
        rec["suburb"] = pd.get("address_suburb") or rec["suburb"]
        rec["postcode"] = pd.get("address_postcode") or rec["postcode"]
        rec["guide_text"] = (pd.get("priceView") or pd.get("price") or "").strip() or None
        st = (pd.get("status") or "").lower()
        lt = (pd.get("listing_type") or "").lower()
        if lt and lt != "sale":
            rec["status"] = "leased" if st in ("leased", "sold") else "for_lease"
        elif st == "current":
            rec["status"] = "under_offer" if pd.get("underOffer") else "for_sale"
        elif st:
            rec["status"] = {"sold": "sold", "withdrawn": "withdrawn", "offmarket": "withdrawn"}.get(st, st)
        if pd.get("auction_date"):
            rec["sale_method"] = "auction"
            rec["auction_date"] = str(pd["auction_date"])[:10]
        elif pd.get("setSale_date") or pd.get("salebySetDate"):
            rec["sale_method"] = "set_date"
        rec["beds"], rec["baths"] = _int(pd.get("bedrooms")), _int(pd.get("bathrooms"))
        rec["cars"] = _int(pd.get("total_parking")) if pd.get("total_parking") is not None else _int(pd.get("parking"))
        rec["land_sqm"] = land_to_sqm(pd.get("area"), pd.get("area_unit"))
        rec["prop_type"] = norm_type(pd.get("category"))
        rec["listed_date"] = (pd.get("listing_creation_date") or pd.get("created") or "")[:10] or None
        for doc in pd.get("documents") or []:
            name, f = str(doc.get("name") or ""), str(doc.get("file") or "")
            if re.search(r"price statement|statement of information", name, re.I) and f.lower().endswith(".pdf") \
                    and "due_diligence" not in f.lower():
                rec["soi_url"] = f
                break
    else:
        rec["prop_type"] = norm_type(t.get("type_raw"))
        rec["status"] = _status_from_text(t.get("title_status"))
    if not rec["soi_url"]:
        for name, f in re.findall(r'"name"\s*:\s*"([^"]*)"\s*,\s*"file"\s*:\s*"(https?://[^"]+?\.pdf)"', page):
            if re.search(r"price statement|statement of information", name, re.I) and "due_diligence" not in f.lower():
                rec["soi_url"] = f
                break
    if not rec["prop_type"]:
        dm = re.search(r"\d+ bedroom (\w[\w ]*?) for (?:sale|lease|rent)", _meta(html, "description") or "", re.I)
        rec["prop_type"] = norm_type(dm.group(1)) if dm else None
    return rec


def parse_fletchers(html: str, url: str) -> dict:
    rec = _base("fletchers", url)
    t = _apply_title(rec, html)
    body = re.sub(r"<!--.*?-->", "", html, flags=re.S)
    m = re.search(r'<h3 class="h2 m0">\s*(.*?)\s*</h3>(.*?)(?:<a |<hr|</div>\s*</div>)', body, re.S)
    head = _text(m.group(1)) if m else None
    muted = [x for x in (_text(v) for v in re.findall(r'<div class="muted"[^>]*>(.*?)</div>', m.group(2), re.S))] if m else []
    muted = [x for x in muted if x]
    date_txt = None
    guide = []
    for x in muted:
        if "$" not in x and re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", x, re.I) \
                and re.search(r"\d", x):
            date_txt = date_txt or x
        else:
            guide.append(x)
    rec["guide_text"] = " ; ".join(guide) or None
    rec["status"] = _status_from_text(head) or _status_from_text(t.get("title_status"))
    method = _sale_method_from_text(head) or _sale_method_from_text(t.get("title_status"))
    if not method:
        method = _sale_method_from_text(_meta(html, "description"))
    rec["sale_method"] = method
    if method == "auction" and date_txt:
        rec["auction_date"] = parse_auction_date(date_txt, _ref_date())
    im = re.search(r'<span class="icons">(.*?)</span>', body, re.S)
    if im:
        icons = im.group(1)
        for key, col in (("bed", "beds"), ("bath", "baths"), ("car", "cars")):
            mm = re.search(rf"(\d+)\s*(?:&nbsp;|\s)*<i class=\"[^\"]*fa-{key}\b", icons)
            rec[col] = int(mm.group(1)) if mm else None
        tail = _text(re.split(r"</i>", icons)[-1])
        rec["prop_type"] = norm_type(tail) if tail and not re.search(r"\d", tail) else None
    if not rec["prop_type"]:
        rec["prop_type"] = norm_type(t.get("type_raw"))
    lm = re.search(r"Land area[^<]*</span>\s*<span[^>]*>\s*([\d,.]+)\s*(sqm|m2|m²|sq ?m|acres?|hectares?|ha)\b", body, re.I)
    rec["land_sqm"] = land_to_sqm(lm.group(1), lm.group(2).replace(" ", "")) if lm else None
    for f in re.findall(r"https://assets\.boxdice\.com\.au/fletchers/virtual_files/sales_listing/\d+/[^\"'\s<>]+?\.pdf", body):
        name = f.rsplit("/", 1)[-1]
        if re.search(r"property-price-statement|(?:^|[-_ ])pps(?:[-_ .]|$)", name, re.I):
            rec["soi_url"] = f
            break
    return rec


def _rsc_payload(html: str) -> str:
    parts = []
    for m in re.finditer(r"self\.__next_f\.push\((\[.*?\])\)</script>", html, re.S):
        try:
            a = json.loads(m.group(1))
        except ValueError:
            continue
        if len(a) > 1 and isinstance(a[1], str):
            parts.append(a[1])
    return "".join(parts)


def _rsc_object(payload: str, key: str, value) -> dict | None:
    """在 Next.js RSC 文本里找到包含 key=value 的最小 JSON 对象。"""
    dec = json.JSONDecoder()
    for mt in re.finditer(rf'"{re.escape(key)}"\s*:\s*{re.escape(json.dumps(value))}(?![\w.])', payload):
        i = mt.start()
        j = i
        for _ in range(60):
            j = payload.rfind("{", 0, j)
            if j < 0:
                break
            try:
                o, _end = dec.raw_decode(payload, j)
            except ValueError:
                continue
            if isinstance(o, dict) and o.get(key) == value:
                return o
    return None


def _rsc_str(v):
    return v[1:] if isinstance(v, str) and v.startswith("$$") else v


def parse_buxton(html: str, url: str) -> dict:
    rec = _base("buxton", url)
    t = _apply_title(rec, html)
    d = _listonce_desc(html)
    lid = rec["platform_key"].split(":")[-1]
    o = _rsc_object(_rsc_payload(html), "listing_id", int(lid)) if lid.isdigit() else None
    if o:
        if not rec["address"] and o.get("address_street_name"):
            sub = (o.get("address_sub_number") or "").strip()
            num = f"{sub}/{o.get('address_street_number')}" if sub else str(o.get("address_street_number") or "")
            name, stype = str(o["address_street_name"]).strip(), str(o.get("address_street_type") or "").strip()
            if stype and not name.lower().endswith(stype.lower()):
                name = f"{name} {stype}"
            rec["address"] = f"{num} {name}, {o.get('address_suburb')}"
            rec["suburb"], rec["postcode"] = o.get("address_suburb"), o.get("address_postcode")
        pv = _rsc_str(o.get("price_view"))
        rec["guide_text"] = (pv or "").strip() or d.get("guide")
        lt = (o.get("listing_type") or "").lower()
        ps = (o.get("property_status") or "").lower().replace("_", " ")
        if lt and lt != "sale":
            rec["status"] = "leased" if ps in ("leased", "sold") else "for_lease"
        else:
            rec["status"] = {"available": "for_sale", "current": "for_sale", "under offer": "under_offer",
                             "underoffer": "under_offer", "under contract": "under_contract", "sold": "sold", "withdrawn": "withdrawn",
                             "off market": "withdrawn"}.get(ps, ps or None)
        stype = (o.get("sale_type") or "").lower()
        if o.get("auction_date") or "auction" in stype:
            rec["sale_method"] = "auction"
        elif "tender" in stype:
            rec["sale_method"] = "tender"
        elif "expression" in stype or stype == "eoi":
            rec["sale_method"] = "eoi"
        elif stype in ("sale", "private sale", "private treaty"):
            rec["sale_method"] = "private_sale"
        if o.get("auction_date"):
            rec["auction_date"] = str(o["auction_date"])[:10]
        rec["beds"], rec["baths"] = _int(o.get("bedrooms")), _int(o.get("bathrooms"))
        rec["cars"] = _int(o.get("parking_total"))
        for a in o.get("listing_area") or []:
            if (a.get("area_type") or "").lower() == "land":
                rec["land_sqm"] = land_to_sqm(a.get("area"), a.get("area_unit"))
        rec["prop_type"] = norm_type(o.get("category"))
        rec["listed_date"] = (o.get("publish_date") or "")[:10] or None
        for a in o.get("media_attachments") or []:
            if (a.get("usage") or "").lower() == "statementofinformation" and str(a.get("url", "")).lower().endswith(".pdf"):
                rec["soi_url"] = a["url"]
                break
    else:
        rec["guide_text"] = d.get("guide")
        rec["prop_type"] = norm_type(d.get("type_raw") or t.get("type_raw"))
        what = d.get("what")
        rec["status"] = "for_lease" if what in ("lease", "rent") else _status_from_text(t.get("title_status"))
    if not rec["soi_url"]:
        page = html.replace("\\/", "/")
        sois = re.findall(r"https://images\.listonce\.com\.au/documents/(\d+)/(statementofinformation-[^\"'\s<>\\]+?\.pdf)", page)
        pick = [f"https://images.listonce.com.au/documents/{i}/{f}" for i, f in sois if i == lid] or \
               [f"https://images.listonce.com.au/documents/{i}/{f}" for i, f in sois]
        rec["soi_url"] = pick[0] if pick else None
    return rec


# ------------------------------------------------------------------ 中介配置

AGENCIES: dict[str, dict] = {
    "jellis": {
        "name": "Jellis Craig",
        "sitemap": "https://www.jelliscraig.com.au/listingmap.xml",
        "url_re": re.compile(r"^https://www\.jelliscraig\.com\.au/property-details-(?P<slug>[a-z0-9-]+)/(?P<id>\d+)/?$"),
        "detail_path": "/property-details-1-example-street-suburb/1",
        "hosts": {"www.jelliscraig.com.au", "jelliscraig.com.au"},
        "delay": 2.5,
        "soi": r"images\.listonce\.com\.au/documents/<id>/statementofinformation-*.pdf",
        "parse": parse_jellis,
    },
    "barryplant": {
        "name": "Barry Plant",
        "sitemap": "https://www.barryplant.com.au/sitemap-active-listings.xml",
        "url_re": re.compile(r"^https://www\.barryplant\.com\.au/for-sale/(?P<slug>[a-z0-9-]+?)-vic-(?P<postcode>\d{4})-(?P<id>\d+)/?$"),
        "detail_path": "/for-sale/1-example-street-suburb-vic-3000-1/",
        "hosts": {"www.barryplant.com.au", "barryplant.com.au"},
        "delay": 2.5,
        "soi": r'__NEXT_DATA__ documents: "name":"Property Price Statement","file":"https://images2.barryplant.com.au/media/*.pdf"',
        "parse": parse_barryplant,
    },
    "fletchers": {
        "name": "Fletchers",
        "sitemap": "https://fletchers.net.au/cns/sitemap/forsale",
        "url_re": re.compile(r"^https://(?:www\.)?fletchers\.net\.au/(?P<id>\d+)/(?P<slug>[a-z0-9-]+)/?$"),
        "detail_path": "/1/1-example-street-suburb",
        "hosts": {"www.fletchers.net.au", "fletchers.net.au"},
        "delay": 5.5,
        "soi": r"assets.boxdice.com.au/fletchers/virtual_files/sales_listing/<n>/*Property-Price-Statement*|*PPS*.pdf",
        "parse": parse_fletchers,
    },
    "buxton": {
        "name": "Buxton",
        "sitemap": "https://buxton.com.au/sitemap-listings.xml",
        "url_re": re.compile(r"^https://(?:www\.)?buxton\.com\.au/property/(?P<id>\d+)/(?P<slug>[a-z0-9-]+?)-vic-(?P<postcode>\d{4})/?$"),
        "detail_path": "/property/1/1-example-street-suburb-vic-3000/",
        "hosts": {"www.buxton.com.au", "buxton.com.au"},
        "delay": 2.5,
        "soi": r"media_attachments usage=statementOfInformation (images.listonce.com.au/documents/<id>/statementofinformation-*.pdf)",
        "parse": parse_buxton,
    },
}
ALLOWED_HOSTS = set().union(*(a["hosts"] for a in AGENCIES.values()))
_REF_DATE: list[date] = []


def _ref_date() -> date:
    return _REF_DATE[-1] if _REF_DATE else date.today()


def parse_detail(agency: str, html: str, url: str, ref: date | None = None) -> dict:
    """解析详情页 → TSV 字段 + prop_type + soi_url。拿不到的字段为 None。"""
    _REF_DATE.append(ref or date.today())
    try:
        rec = AGENCIES[agency]["parse"](html, url)
    finally:
        _REF_DATE.pop()
    if rec.get("guide_text"):
        rec["guide_text"] = re.sub(r"\s+", " ", rec["guide_text"]).strip()
    return rec


# ------------------------------------------------------------------ 抓取、robots、站点地图

class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        host = urllib.parse.urlparse(newurl).hostname
        if host not in ALLOWED_HOSTS:
            raise SourceBlocked(f"重定向到非白名单域名：{host}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


CHALLENGE_RE = re.compile(r"cf-challenge|challenge-platform|Just a moment\.\.\.|captcha|Attention Required! \| Cloudflare", re.I)


def http_fetcher(delay: float, timeout: int = 40, sleep=time.sleep) -> Callable[[str], str]:
    """真实抓取函数：域名白名单 + 限速 + 挑战页检测（检测到就停，不绕过）。"""
    rl = RateLimiter(delay, sleep=sleep)
    opener = urllib.request.build_opener(_SafeRedirect)

    def fetch(url: str) -> str:
        host = urllib.parse.urlparse(url).hostname
        if host not in ALLOWED_HOSTS:
            raise SourceBlocked(f"非白名单域名：{host}")
        rl.wait()
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-AU,en;q=0.8"})
        try:
            with opener.open(req, timeout=timeout) as r:
                data = r.read()
                charset = r.headers.get_content_charset() or "utf-8"
        except urllib.error.HTTPError as e:
            if e.code == 429:
                raise SourceBlocked(f"HTTP 429 限流：{url}") from e
            body = e.read(4000).decode("utf-8", "replace") if e.fp else ""
            if e.code in (403, 503) and CHALLENGE_RE.search(body):
                raise SourceBlocked(f"人机验证 / 挑战页（HTTP {e.code}）：{url}") from e
            raise HTTPStatus(e.code, url) from e
        text = data.decode(charset, "replace")
        if CHALLENGE_RE.search(text[:5000]) and "<loc>" not in text[:5000]:
            raise SourceBlocked(f"人机验证 / 挑战页：{url}")
        return text

    return fetch


def parse_robots(text: str, agent: str = "*") -> tuple[list[tuple[str, str]], float | None]:
    """解析 robots.txt 中 user-agent * 组：返回 [(allow|disallow, 路径模式)] 和 Crawl-delay。"""
    groups: list[tuple[list[str], list[tuple[str, str]], list[float]]] = []
    cur = None
    last_was_agent = False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        k, v = (x.strip() for x in line.split(":", 1))
        k = k.lower()
        if k == "user-agent":
            if cur is None or not last_was_agent:
                cur = ([], [], [])
                groups.append(cur)
            cur[0].append(v.lower())
            last_was_agent = True
            continue
        last_was_agent = False
        if cur is None:
            continue
        if k in ("allow", "disallow"):
            if v:
                cur[1].append((k, v))
        elif k == "crawl-delay":
            try:
                cur[2].append(float(v))
            except ValueError:
                pass
    rules, delays = [], []
    for agents, rs, ds in groups:
        if agent in agents:
            rules += rs
            delays += ds
    return rules, (max(delays) if delays else None)


def _rule_re(pattern: str) -> re.Pattern:
    end = pattern.endswith("$")
    p = re.escape(pattern.rstrip("$") if end else pattern).replace(r"\*", ".*")
    return re.compile("^" + p + ("$" if end else ""))


def robots_allowed(rules: list[tuple[str, str]], path: str) -> bool:
    """Google 语义：最长匹配规则胜出，长度相同 allow 优先；无匹配 = 允许。"""
    best = None
    for kind, pat in rules:
        if _rule_re(pat).match(path):
            key = (len(pat), kind == "allow")
            if best is None or key > best[0]:
                best = (key, kind)
    return best is None or best[1] == "allow"


def check_robots(agency: str, fetch: Callable[[str], str]) -> float:
    """每次运行检查一次：站点地图路径与详情页路径都必须允许，否则抛 SourceBlocked。返回应使用的抓取间隔（秒）。"""
    cfg = AGENCIES[agency]
    sm = urllib.parse.urlparse(cfg["sitemap"])
    delay = cfg["delay"]
    try:
        text = fetch(f"{sm.scheme}://{sm.netloc}/robots.txt")
    except HTTPStatus as e:
        if e.code in (404, 410):
            return delay          # 没有 robots.txt = 不限制
        raise SourceBlocked(f"{cfg['name']} robots.txt 读取失败（HTTP {e.code}），不采集") from e
    except SourceBlocked:
        raise
    except Exception as e:  # noqa: BLE001
        raise SourceBlocked(f"{cfg['name']} robots.txt 读取失败（{type(e).__name__}），不采集") from e
    rules, crawl_delay = parse_robots(text)
    for path in (sm.path or "/", cfg["detail_path"]):
        if not robots_allowed(rules, path):
            raise SourceBlocked(f"{cfg['name']} robots.txt 禁止访问 {path}")
    return max(delay, crawl_delay or 0)


def target_slugs(suburbs) -> dict[str, str] | None:
    if not suburbs:
        return None
    return {_slugify(s): s for s in suburbs}


def list_listing_urls(agency: str, fetch: Callable[[str], str], suburbs=None) -> list[tuple[str, str | None, str | None, str | None]]:
    """读站点地图 → [(详情页 url, slug 推出的地址, 郊区, 邮编)]。给了 suburbs 时用郊区名精确切分 slug。"""
    cfg = AGENCIES[agency]
    xml = fetch(cfg["sitemap"])
    slugs = target_slugs(suburbs)
    out, seen = [], set()
    for loc in re.findall(r"<loc>\s*(.*?)\s*</loc>", xml, re.S):
        url = htmllib.unescape(loc).strip()
        m = cfg["url_re"].match(url)
        if not m or url in seen:
            continue
        seen.add(url)
        street, suburb = split_slug(m.group("slug"), slugs)
        if slugs and suburb is None:
            street, suburb = split_slug(m.group("slug"))
        pc = m.groupdict().get("postcode")
        addr = f"{street}, {suburb}" if street and suburb else None
        out.append((url, addr, suburb, pc))
    return out


# ------------------------------------------------------------------ 缓存与主流程

def _load_cache(path) -> dict:
    if not path or not Path(path).exists():
        return {}
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_cache(path, cache: dict) -> None:
    if not path:
        return
    from ..privacy import ensure_private_path
    p = ensure_private_path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(cache, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    os.replace(tmp, p)


def discover(agencies=None, suburbs: set[str] | None = None, fetch: Callable[[str], str] | None = None, *,
             max_pages: int = 300, cache_path=None, recheck_days: int = 3, today: date | None = None,
             log: Callable[[str], None] = print, sleep=time.sleep) -> dict:
    """发现在售房源。返回 {"records": [...], "stats": {中介: {...}}}。

    - 先按目标郊区筛选站点地图条目，再抓详情页；
    - 每家中介本次最多抓 max_pages 个详情页（新链接优先，其次最久未复查的）；
    - 缓存中 recheck_days 天内抓过的直接复用；已售 / 出租等终态不再复查；
    - 单页失败记录后跳过；遇到 robots 禁止、限流、人机验证 → 该中介停止，其余中介继续。
    fetch 为 None 时为每家中介建立真实抓取函数（含限速）；测试时传入假的 fetch。"""
    today = today or date.today()
    agencies = list(agencies or AGENCIES)
    target = {s.lower() for s in suburbs} if suburbs else None
    cache = _load_cache(cache_path)
    records, stats = [], {}
    for ag in agencies:
        cfg = AGENCIES[ag]
        st = {"sitemap": 0, "in_suburbs": 0, "fetched": 0, "cached": 0, "failed": 0, "gone": 0, "records": 0,
              "inactive": 0, "deferred": 0, "blocked": None, "errors": []}
        stats[ag] = st
        f = fetch
        try:
            if f is None:
                f = http_fetcher(cfg["delay"], sleep=sleep)
                delay = check_robots(ag, f)
                if delay > cfg["delay"]:
                    f = http_fetcher(delay, sleep=sleep)
            else:
                check_robots(ag, f)
            entries = list_listing_urls(ag, f, suburbs)
        except SourceBlocked as e:
            st["blocked"] = str(e)
            log(f"[{ag}] 停止：{e}")
            continue
        except Exception as e:  # noqa: BLE001
            st["blocked"] = f"站点地图失败：{type(e).__name__}: {e}"
            log(f"[{ag}] 站点地图失败：{e}")
            continue
        st["sitemap"] = len(entries)
        if target is not None:
            entries = [e for e in entries if e[2] and e[2].lower() in target]
        st["in_suburbs"] = len(entries)
        new, stale = [], []
        for e in entries:
            c = cache.get(e[0])
            if c is None:
                new.append(e)
            elif c.get("status") in TERMINAL:
                continue
            else:
                age = (today - date.fromisoformat(c.get("fetched", "1970-01-01"))).days
                if age >= recheck_days:
                    stale.append((c.get("fetched", ""), e))
        stale.sort(key=lambda x: x[0])
        queue = new + [e for _, e in stale]
        st["deferred"] = max(0, len(queue) - max_pages)
        for i, (url, addr, suburb, pc) in enumerate(queue[:max_pages]):
            try:
                page = f(url)
                rec = parse_detail(ag, page, url, today)
            except SourceBlocked as e:
                st["blocked"] = str(e)
                log(f"[{ag}] 停止：{e}")
                break
            except HTTPStatus as e:
                if e.code in (404, 410):
                    old = cache.get(url, {})
                    cache[url] = {**old, "status": "gone", "fetched": today.isoformat()}
                    st["gone"] += 1
                else:
                    st["failed"] += 1
                    st["errors"].append(f"{url}: HTTP {e.code}")
                    log(f"[{ag}] 失败 {url}: HTTP {e.code}")
                continue
            except Exception as e:  # noqa: BLE001 — 单页失败隔离
                st["failed"] += 1
                st["errors"].append(f"{url}: {type(e).__name__}: {e}")
                log(f"[{ag}] 失败 {url}: {type(e).__name__}: {e}")
                continue
            if not rec.get("address"):
                rec["address"], rec["suburb"], rec["postcode"] = addr, rec.get("suburb") or suburb, rec.get("postcode") or pc
            old = cache.get(url, {})
            seen_active = bool(old.get("seen_active")) or rec.get("status") in ACTIVE
            cache[url] = {"record": rec, "fetched": today.isoformat(), "status": rec.get("status"), "seen_active": seen_active}
            st["fetched"] += 1
            if cache_path and (i + 1) % 20 == 0:
                _save_cache(cache_path, cache)
        for url, addr, suburb, pc in entries:
            c = cache.get(url)
            if not c or not c.get("record"):
                continue
            rec = dict(c["record"])
            if c.get("fetched") != today.isoformat():
                st["cached"] += 1
            s = c.get("status")
            if s in ACTIVE or (s == "sold" and c.get("seen_active")):
                records.append(rec)
                st["records"] += 1
            else:
                st["inactive"] += 1
        _save_cache(cache_path, cache)
        log(f"[{ag}] 站点地图 {st['sitemap']}，目标郊区 {st['in_suburbs']}，抓取 {st['fetched']}，缓存 {st['cached']}，"
            f"失败 {st['failed']}，推迟 {st['deferred']}，输出 {st['records']}")
    return {"records": records, "stats": stats}


# ------------------------------------------------------------------ 筛选与输出

def budget_filter(records: list[dict], max_high: float = BUDGET_HIGH) -> tuple[list[dict], list[dict]]:
    """保留独立屋 / 联排（类型不明的保留并标记）；去掉公寓、单元、空地；指导价上限 ≤ max_high 或无价格（标记）的保留。
    返回 (保留, 去掉)；去掉的记录带 drop_reason。"""
    from tools.mel_property.listings_db import parse_guide
    keep, drop = [], []
    for r in records:
        r = dict(r)
        flags = [x for x in (r.get("flags") or "").split(",") if x]
        pt = r.get("prop_type")
        if pt in DROP_TYPES:
            drop.append({**r, "drop_reason": f"type:{pt}"})
            continue
        if pt not in KEEP_TYPES:
            flags.append("type_unknown" if pt is None else f"type_other:{pt}")
        lo, hi = parse_guide(r.get("guide_text") or "")
        if hi is not None and hi > max_high:
            drop.append({**r, "drop_reason": f"guide_high:{hi:.0f}"})
            continue
        if hi is None:
            flags.append("price_unknown")
        r["flags"] = ",".join(dict.fromkeys(flags)) or None
        keep.append(r)
    return keep, drop


def write_tsv(records: list[dict], path) -> Path:
    """写 TSV（import_listings 可直接导入）。路径在仓库内且未被 gitignore 覆盖 → 拒绝写入。"""
    from ..privacy import ensure_private_path
    p = ensure_private_path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n")
        w.writerow(COLUMNS)
        for r in records:
            w.writerow(["" if r.get(k) is None else re.sub(r"[\t\r\n]+", " ", str(r.get(k))) for k in COLUMNS])
    return p


def load_target_suburbs(path) -> set[str] | None:
    """读 private/mel_property/suburbs.json（[{"suburb": ...}, ...]）；不存在返回 None（不筛选）。"""
    p = Path(path)
    if not p.exists():
        return None
    data = json.loads(p.read_text(encoding="utf-8"))
    names = {str(d.get("suburb")).strip() for d in data if isinstance(d, dict) and d.get("suburb")}
    return names or None


def coverage(records: list[dict]) -> dict:
    """字段覆盖率（按中介）：价格、土地、卧室、类型、价格说明。"""
    out: dict = {}
    for r in records:
        a = out.setdefault(r.get("agency") or "?", {"n": 0, "guide": 0, "land": 0, "beds": 0, "type": 0, "soi": 0,
                                                     "method": 0, "auction_date": 0})
        a["n"] += 1
        for k, col in (("guide", "guide_text"), ("land", "land_sqm"), ("beds", "beds"), ("type", "prop_type"),
                       ("soi", "soi_url"), ("method", "sale_method"), ("auction_date", "auction_date")):
            a[k] += r.get(col) is not None
    return out


def today_str() -> str:
    return datetime.now().date().isoformat()
