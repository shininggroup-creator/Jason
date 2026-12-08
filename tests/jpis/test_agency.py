"""中介官网房源发现：全部用虚构的小型 HTML / XML 样例，不联网，不含真实地址。"""
from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from jpis import db, sources  # noqa: E402
from jpis.adapters import agency as A  # noqa: E402
from jpis.adapters import files  # noqa: E402
from jpis.adapters.base import SourceBlocked  # noqa: E402
from jpis.privacy import PrivacyError  # noqa: E402

REF = date(2026, 12, 8)

JC_URL = "https://www.jelliscraig.com.au/property-details-7-imaginary-lane-testvale-north/900001"
JC_HTML = """<html><head><title>7 Imaginary Lane, Testvale North, VIC 3999 - House for Sale</title>
<meta name="description" content="House for Sale at 7 Imaginary Lane, Testvale North, VIC 3999. $900,000 - $990,000. View property photos, floor plans and Testvale North suburb information.">
</head><body>
<div class="a"><div class="b"><div class="c"><p>Auction - Sat, 19 December 11:00AM </p></div>
<div class="d"><h3 class="price">$900,000 - $990,000</h3></div>
<div><div class="x"><div class="y">
<div aria-label="3 Bed" class="z"><span>3 Bed</span><span class="s"></span></div><div aria-label="2 Bath"><span>2 Bath</span></div>
<div aria-label="1 Car"><span>1 Car</span></div><div aria-label="640 m<sup>2</sup> Area"><span>640 m<sup>2</sup></span></div></div>
<div><a href="https://images.listonce.com.au/documents/900001/statementofinformation-abc123.pdf">View price guide</a></div>
<p>Land size: 652 Square Metres approx.</p>
<div aria-label="9 Bed"><span>other listing</span></div>
</body></html>"""

JC_SOLD_HTML = """<html><head><title>9 Pretend Road, Testvale, VIC 3998 - House for Sale</title>
<meta name="description" content="House for Sale at 9 Pretend Road, Testvale, VIC 3998. $1,000,000 - $1,100,000. View property photos.">
</head><body><div><div><p>Private Sale - Sold on Dec 1, 2026</p></div><div class="q"><h3 class="p">$1,150,000</h3></div>
<div aria-label="4 Bed"><span>4 Bed</span></div></div></body></html>"""

BP_URL = "https://www.barryplant.com.au/for-sale/3-fable-court-mocktown-vic-3997-500001/"
BP_DATA = {"props": {"pageProps": {"propertyData": {
    "id": 500001, "address_display_string": "3 Fable Court, Mocktown, VIC 3997", "address_suburb": "Mocktown",
    "address_postcode": "3997", "priceView": "$1.1m - $1.2m", "price": "$1.1m - $1.2m", "status": "current", "underOffer": True,
    "listing_type": "sale", "auction_date": "2026-12-19T11:00:00+11:00", "bedrooms": 4, "bathrooms": 2, "total_parking": 2,
    "area": "701.00", "area_unit": "squareMeter", "category": "House", "listing_creation_date": "2026-11-20T10:00:00+11:00",
    "documents": [{"name": "Due Diligence Checklist", "file": "https://images2.barryplant.com.au/media/Due_Diligence_Checklist.pdf"},
                  {"name": "Property Price Statement", "file": "https://images2.barryplant.com.au/media/FABL3_PPS.pdf"}]}}}}
BP_HTML = ('<html><head><title>3 Fable Court, Mocktown, VIC 3997 - For Sale</title></head><body>'
           f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(BP_DATA)}</script></body></html>')

FL_URL = "https://fletchers.net.au/70001/21-notreal-street-sampleton"
FL_HTML = """<html><head><title>21 Notreal Street, Sampleton VIC 3996 - House Auction</title>
<meta name="description" content="A Lovely Fictional Home: House in Sampleton with 3 bedrooms" /></head><body>
<h3 class="h2 m0">Auction</h3>
<div class="muted" style="color:#000;">12th December 2026 10:00am</div>
<div class="muted" style="margin-top:8px">Reserve - $940,000</div>
<a href="https://assets.boxdice.com.au/fletchers/virtual_files/sales_listing/123/20261204-Property-Price-Statement-v2.pdf" class="button">Property Price Statement</a>
<!-- <a href="https://assets.boxdice.com.au/fletchers/virtual_files/sales_listing/123/old-PPS.pdf"> -->
<p class="buttonbar"><span class="icons"> 3 <i class="fal fa-bed"></i> &nbsp;&nbsp; 1 <i class="fal fa-bath"></i> &nbsp;&nbsp; 2 <i class="fal fa-car"></i>&nbsp;&nbsp; Townhouse </span></p>
<ul class="zebratable"><li class=""> <span class="">Land area approx</span> <span class="">1,011sqm</span> </li></ul>
</body></html>"""

BX_URL = "https://buxton.com.au/property/800001/5-makebelieve-way-faketon-vic-3995/"
_BX_OBJ = {"listing_id": 800001, "price_view": "$$950,000 to $1,040,000", "property_status": "Available", "listing_type": "Sale",
           "sale_type": "Auction", "auction_date": "2026-12-19", "bedrooms": 3, "bathrooms": 1, "parking_total": 2,
           "category": "Unit", "publish_date": "2026-11-01 10:00:00", "address_suburb": "Faketon", "address_postcode": "3995",
           "address_street_number": "5", "address_street_name": "Makebelieve", "address_street_type": "Way",
           "listing_area": [{"area": "0.00", "area_type": "Building", "area_unit": "Square Metre"},
                            {"area": "0.25", "area_type": "Land", "area_unit": "Acres"}],
           "media_attachments": [{"usage": "statementOfInformation",
                                  "url": "https://images.listonce.com.au/documents/800001/statementofinformation-asset-1.pdf"}]}
_BX_CHUNK = '1:["$","div",null,{"listing":' + json.dumps({"x": 1, "data": _BX_OBJ}) + '}]'
BX_HTML = ('<html><head><title>5 Makebelieve Way, Faketon, VIC 3995 - Unit for Sale</title></head><body>'
           f'<script>self.__next_f.push({json.dumps([1, _BX_CHUNK])})</script></body></html>')

ROBOTS_OK = "User-agent: *\nDisallow: /cpresources/\nDisallow: /*x-craft-preview=\nCrawl-delay: 5\n"


def sitemap(*urls):
    return '<?xml version="1.0"?><urlset>' + "".join(f"<url><loc>{u}</loc></url>" for u in urls) + "</urlset>"


class FakeFetch:
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def __call__(self, url):
        self.calls.append(url)
        v = self.pages.get(url)
        if v is None:
            raise A.HTTPStatus(404, url)
        if isinstance(v, Exception):
            raise v
        return v


class TestSlugAndHelpers(unittest.TestCase):
    def test_split_slug_with_targets(self):
        t = A.target_slugs({"Testvale North", "Testvale"})
        self.assertEqual(A.split_slug("7-imaginary-lane-testvale-north", t), ("7 Imaginary Lane", "Testvale North"))
        self.assertEqual(A.split_slug("7-imaginary-lane-elsewhere", t), (None, None))

    def test_split_slug_heuristic(self):
        self.assertEqual(A.split_slug("12-st-fiction-road-st-fiction"), ("12 St Fiction Road", "St Fiction"))
        self.assertEqual(A.split_slug("1-6-dream-court-glen-nowhere"), ("1-6 Dream Court", "Glen Nowhere"))
        self.assertEqual(A.split_slug("no-number-here"), (None, None))

    def test_auction_date(self):
        self.assertEqual(A.parse_auction_date("Sat, 19 December 11:00AM", REF), "2026-12-19")
        self.assertEqual(A.parse_auction_date("Sat 9th Jan. 1:30pm", REF), "2027-01-09")
        self.assertIsNone(A.parse_auction_date("Fri, 19 December", REF))      # 星期不符 → 不猜
        self.assertEqual(A.parse_auction_date("12th December 2026 10:00am", REF), "2026-12-12")

    def test_land_units(self):
        self.assertEqual(A.land_to_sqm("0.25", "Acres"), 1011.7)
        self.assertEqual(A.land_to_sqm("1,011", "sqm"), 1011.0)
        self.assertIsNone(A.land_to_sqm("0.00", "Square Metre"))
        self.assertIsNone(A.land_to_sqm("5", "furlongs"))

    def test_robots(self):
        rules, delay = A.parse_robots(ROBOTS_OK + "\nUser-agent: badbot\nDisallow: /\n")
        self.assertEqual(delay, 5)
        self.assertTrue(A.robots_allowed(rules, "/listingmap.xml"))
        self.assertFalse(A.robots_allowed(rules, "/cpresources/x"))
        self.assertFalse(A.robots_allowed(rules, "/page?x-craft-preview=1"))
        rules2, _ = A.parse_robots("User-agent: *\nDisallow: /\nAllow: /for-sale/\n")
        self.assertTrue(A.robots_allowed(rules2, "/for-sale/abc/"))
        self.assertFalse(A.robots_allowed(rules2, "/sitemap.xml"))


class TestParseDetail(unittest.TestCase):
    def test_jellis(self):
        r = A.parse_detail("jellis", JC_HTML, JC_URL, REF)
        self.assertEqual(r["address"], "7 Imaginary Lane, Testvale North")
        self.assertEqual((r["suburb"], r["postcode"]), ("Testvale North", "3999"))
        self.assertEqual(r["guide_text"], "$900,000 - $990,000")
        self.assertEqual((r["status"], r["sale_method"], r["auction_date"]), ("for_sale", "auction", "2026-12-19"))
        self.assertEqual((r["beds"], r["baths"], r["cars"]), (3, 2, 1))
        self.assertEqual(r["land_sqm"], 652.0)               # “Land size” 文字优先
        self.assertEqual(r["prop_type"], "house")
        self.assertEqual(r["platform_key"], "jellis:900001")
        self.assertTrue(r["soi_url"].endswith("/900001/statementofinformation-abc123.pdf"))

    def test_jellis_sold_keeps_guide_separate(self):
        r = A.parse_detail("jellis", JC_SOLD_HTML, "https://www.jelliscraig.com.au/property-details-9-pretend-road-testvale/900002", REF)
        self.assertEqual(r["status"], "sold")
        self.assertEqual(r["guide_text"], "$1,000,000 - $1,100,000")   # 成交价不混入指导价
        self.assertEqual(r["sold_price_text"], "$1,150,000")
        self.assertIsNone(r["land_sqm"])
        self.assertIsNone(r["soi_url"])
        self.assertIsNone(r["auction_date"])

    def test_barryplant(self):
        r = A.parse_detail("barryplant", BP_HTML, BP_URL, REF)
        self.assertEqual(r["address"], "3 Fable Court, Mocktown")
        self.assertEqual(r["guide_text"], "$1.1m - $1.2m")
        self.assertEqual((r["status"], r["sale_method"], r["auction_date"]), ("under_offer", "auction", "2026-12-19"))
        self.assertEqual((r["beds"], r["baths"], r["cars"], r["land_sqm"]), (4, 2, 2, 701.0))
        self.assertEqual(r["soi_url"], "https://images2.barryplant.com.au/media/FABL3_PPS.pdf")   # 忽略尽调清单
        self.assertEqual(r["listed_date"], "2026-11-20")

    def test_fletchers(self):
        r = A.parse_detail("fletchers", FL_HTML, FL_URL, REF)
        self.assertEqual(r["address"], "21 Notreal Street, Sampleton")
        self.assertEqual(r["guide_text"], "Reserve - $940,000")
        self.assertEqual((r["status"], r["sale_method"], r["auction_date"]), ("for_sale", "auction", "2026-12-12"))
        self.assertEqual((r["beds"], r["baths"], r["cars"]), (3, 1, 2))
        self.assertEqual(r["prop_type"], "townhouse")
        self.assertEqual(r["land_sqm"], 1011.0)
        self.assertIn("Property-Price-Statement", r["soi_url"])

    def test_buxton(self):
        r = A.parse_detail("buxton", BX_HTML, BX_URL, REF)
        self.assertEqual(r["address"], "5 Makebelieve Way, Faketon")
        self.assertEqual(r["guide_text"], "$950,000 to $1,040,000")    # RSC 的 $$ 转义已还原
        self.assertEqual((r["status"], r["sale_method"], r["auction_date"]), ("for_sale", "auction", "2026-12-19"))
        self.assertEqual(r["prop_type"], "unit")
        self.assertEqual(r["land_sqm"], 1011.7)
        self.assertTrue(r["soi_url"].endswith("statementofinformation-asset-1.pdf"))

    def test_unknown_fields_are_none(self):
        r = A.parse_detail("jellis", "<html><title>nothing</title></html>", JC_URL, REF)
        for k in ("address", "guide_text", "beds", "land_sqm", "prop_type", "soi_url", "sale_method"):
            self.assertIsNone(r[k], k)


class TestDiscover(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.cache = self.tmp / "cache.json"
        other = "https://www.jelliscraig.com.au/property-details-1-far-away-street-otherplace/900009"
        broken = "https://www.jelliscraig.com.au/property-details-2-broken-lane-testvale-north/900003"
        self.pages = {
            "https://www.jelliscraig.com.au/robots.txt": ROBOTS_OK,
            A.AGENCIES["jellis"]["sitemap"]: sitemap(JC_URL, other, broken, "https://www.jelliscraig.com.au/about"),
            JC_URL: JC_HTML,
            other: JC_HTML,
            broken: RuntimeError("boom"),
        }
        self.other = other

    def run_discover(self, fetch, day=REF, **kw):
        return A.discover(["jellis"], {"Testvale North"}, fetch, cache_path=self.cache, today=day, log=lambda m: None, **kw)

    def test_filters_before_fetch_and_isolates_failures(self):
        f = FakeFetch(self.pages)
        res = self.run_discover(f)
        self.assertNotIn(self.other, f.calls)                # 非目标郊区不抓详情页
        st = res["stats"]["jellis"]
        self.assertEqual((st["sitemap"], st["in_suburbs"], st["fetched"], st["failed"], st["records"]), (3, 2, 1, 1, 1))
        self.assertEqual(res["records"][0]["address"], "7 Imaginary Lane, Testvale North")

    def test_cache_skips_recent_and_rechecks_old(self):
        self.run_discover(FakeFetch(self.pages))
        f2 = FakeFetch(self.pages)
        res = self.run_discover(f2, day=date(2026, 12, 9))
        self.assertNotIn(JC_URL, f2.calls)                   # 1 天前抓过 → 用缓存
        self.assertEqual(res["stats"]["jellis"]["cached"], 1)
        self.assertEqual(len(res["records"]), 1)
        f3 = FakeFetch(self.pages)
        self.run_discover(f3, day=date(2026, 12, 12))
        self.assertIn(JC_URL, f3.calls)                      # 超过 3 天 → 复查

    def test_max_pages_and_terminal_status(self):
        pages = dict(self.pages)
        pages[JC_URL] = JC_SOLD_HTML
        f = FakeFetch(pages)
        res = self.run_discover(f, max_pages=1)
        self.assertEqual(res["stats"]["jellis"]["deferred"], 1)
        self.assertEqual(res["records"], [])                 # 从未见过在售的已售房源不输出
        f2 = FakeFetch(pages)
        self.run_discover(f2, day=date(2026, 12, 20))
        self.assertNotIn(JC_URL, f2.calls)                   # 已售 = 终态，不再复查

    def test_robots_disallow_blocks_agency(self):
        pages = dict(self.pages)
        pages["https://www.jelliscraig.com.au/robots.txt"] = "User-agent: *\nDisallow: /property-details\n"
        f = FakeFetch(pages)
        res = self.run_discover(f)
        self.assertIn("robots", res["stats"]["jellis"]["blocked"])
        self.assertEqual(f.calls, ["https://www.jelliscraig.com.au/robots.txt"])
        with self.assertRaises(SourceBlocked):
            A.check_robots("jellis", FakeFetch(pages))

    def test_missing_robots_allows_and_challenge_stops(self):
        pages = dict(self.pages)
        del pages["https://www.jelliscraig.com.au/robots.txt"]
        pages[JC_URL] = SourceBlocked("人机验证")
        res = self.run_discover(FakeFetch(pages))
        self.assertIn("人机验证", res["stats"]["jellis"]["blocked"])
        self.assertEqual(res["records"], [])

    def test_check_robots_returns_crawl_delay(self):
        self.assertEqual(A.check_robots("fletchers", FakeFetch({"https://fletchers.net.au/robots.txt": ROBOTS_OK})), 5.5)
        slow = "User-agent: *\nCrawl-delay: 9\n"
        self.assertEqual(A.check_robots("buxton", FakeFetch({"https://buxton.com.au/robots.txt": slow})), 9)

    def test_list_listing_urls(self):
        xml = sitemap(BP_URL, "https://www.barryplant.com.au/rental-properties/3-fable-court-mocktown-vic-3997-500002/")
        out = A.list_listing_urls("barryplant", FakeFetch({A.AGENCIES["barryplant"]["sitemap"]: xml}), {"Mocktown"})
        self.assertEqual(out, [(BP_URL, "3 Fable Court, Mocktown", "Mocktown", "3997")])


class TestFilterAndOutput(unittest.TestCase):
    def test_budget_filter(self):
        recs = [{"address": "a", "prop_type": "house", "guide_text": "$1.1m - $1.2m"},
                {"address": "b", "prop_type": "apartment", "guide_text": "$600k"},
                {"address": "c", "prop_type": "land", "guide_text": "$500,000"},
                {"address": "d", "prop_type": "townhouse", "guide_text": "$1,300,000 - $1,400,000"},
                {"address": "e", "prop_type": None, "guide_text": "Contact Agent"},
                {"address": "f", "prop_type": "house", "guide_text": "$1,250,000 - $1,312,500"}]
        keep, drop = A.budget_filter(recs)
        self.assertEqual([r["address"] for r in keep], ["a", "e", "f"])
        self.assertEqual(keep[1]["flags"], "type_unknown,price_unknown")
        self.assertEqual({r["address"]: r["drop_reason"].split(":")[0] for r in drop}, {"b": "type", "c": "type", "d": "guide_high"})

    def test_write_tsv_refuses_repo_path(self):
        with self.assertRaises(PrivacyError):
            A.write_tsv([], ROOT / "jpis" / "should_not_exist.tsv")
        self.assertFalse((ROOT / "jpis" / "should_not_exist.tsv").exists())

    def test_tsv_roundtrip_into_import_listings(self):
        recs = [A.parse_detail("jellis", JC_HTML, JC_URL, REF), A.parse_detail("barryplant", BP_HTML, BP_URL, REF)]
        p = A.write_tsv(recs, Path(tempfile.mkdtemp()) / "d.tsv")
        header = p.read_text(encoding="utf-8").splitlines()[0].split("\t")
        for col in ("address", "suburb", "guide_text", "status", "sale_method", "auction_date", "land_sqm", "beds", "baths",
                    "cars", "agency", "url", "platform_key", "prop_type", "soi_url"):
            self.assertIn(col, header)
        c = db.connect(":memory:")
        sources.seed(c)
        s = files.import_listings(c, p, platform="agency", source_id="agency_pages", day="2026-12-08", complete=False)
        self.assertEqual((s["rows"], s["rejected"]), (2, []))
        row = c.execute("SELECT guide_low, guide_high, sale_method, auction_date FROM listings WHERE platform_key='jellis:900001'").fetchone()
        self.assertEqual(tuple(row), (900000, 990000, "auction", "2026-12-19"))

    def test_load_target_suburbs(self):
        d = Path(tempfile.mkdtemp())
        self.assertIsNone(A.load_target_suburbs(d / "missing.json"))
        (d / "s.json").write_text(json.dumps([{"suburb": "Testvale"}, {"suburb": "Mocktown"}, {"x": 1}]), encoding="utf-8")
        self.assertEqual(A.load_target_suburbs(d / "s.json"), {"Testvale", "Mocktown"})

    def test_allowed_hosts_only(self):
        f = A.http_fetcher(0)
        for bad in ("https://www.realestate.com.au/x", "https://www.domain.com.au/x", "https://web.archive.org/x"):
            with self.assertRaises(SourceBlocked):
                f(bad)


if __name__ == "__main__":
    unittest.main()
