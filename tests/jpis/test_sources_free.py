"""免费公开来源接入测试：Vicmap 规划/地块、学区、中介价格说明解析（全部为虚构数据，不联网）。"""
import unittest

from jpis import geo, value as V
from jpis.adapters import schools, soi, vicmap

SQUARE = {"type": "Polygon", "coordinates": [[[145.0, -37.9], [145.001, -37.9], [145.001, -37.901], [145.0, -37.901], [145.0, -37.9]]]}

SOI_TEXT = """       Property Price Statement
       Date prepared                01/12/2026
       Property offered for sale
                      Address 1 Fake Street, Testville Vic 3999
       Key features of the property
        Building Type      # of bedrooms    # of bathrooms   # of car spaces    Internal floor    Total land size (in
                                                                                space (in m2)     m2)
        Brick              3                1                2                  120               700
            Single price                        or    Range between $1,000,000               &   $1,100,000
         Median price $1,050,000            Property type House                Suburb Testville
          Period: from 01/12/2025          to   30/11/2026            Source Property Data
Comparable property 1

Address             3 Fake St TESTVILLE 3999
Sale price          $1,150,000            Date of sale 14/11/2026

Key features
Building Type       # of bedrooms    # of bathrooms     # of car spaces    Internal floor      Total land size (in
                                                                           space (in m2)       m2)
House (Res)         3                2                  2                  N/A                 700

Comparable property 2

Address             9 Mock Rd TESTVILLE 3999
Sale price          $1,200,000            Date of sale 29/08/2026

Key features
Building Type       # of bedrooms    # of bathrooms     # of car spaces    Internal floor      Total land size (in
                                                                           space (in m2)       m2)
House (Res)         4                2                  2                  N/A                 800
"""

OLD_SOI = """Statement of Information
Address of comparable property                     Price        Date of sale
1) 5 Sample St TESTVILLE 3999                      $980,000     01/10/2026
2) 7 Sample St TESTVILLE 3999                      $1,020,000   15/09/2026
"""

SUB = {"suburb": "Testville", "median": 1_000_000, "cagr10": 5.0, "maxdd": -10.0, "train": "Y", "years": "2016-2026",
       "growth": 0.8, "infra": 0.4, "resilience": 0.6, "liquidity": 0.7, "yield_cost": 0.5}
LST = {"address": "1 Fake St, Testville", "suburb": "Testville", "guide_text": "$1m-$1.1m", "sale_method": "PT",
       "lo": 1_000_000, "hi": 1_100_000, "land_sqm": "700", "land_pct": 0.5}


def fake_fetch(responses):
    def f(url):
        for key, val in responses.items():
            if key in url:
                return val
        return {"features": []}
    return f


class TestGeo(unittest.TestCase):
    def test_contains_and_shape(self):
        self.assertTrue(geo.contains(SQUARE, 145.0005, -37.9005))
        self.assertFalse(geo.contains(SQUARE, 145.002, -37.9005))
        s = geo.shape(SQUARE)
        self.assertTrue(8_000 < s["area_sqm"] < 10_000)  # 约 88m × 111m
        self.assertGreater(s["compactness"], 0.7)


class TestVicmap(unittest.TestCase):
    def test_ezi_prefix(self):
        self.assertEqual(vicmap.ezi_prefix("12 O'Neil St, Test Ville"), "12 O''NEIL STREET TEST VILLE")

    def test_geocode_planning_risks(self):
        f = fake_fetch({
            "typeNames=open-data-platform%3Aaddress": {"features": [{"geometry": {"coordinates": [145.0005, -37.9005]},
                                                                      "properties": {"ezi_address": "1 FAKE STREET TESTVILLE 3999", "property_pfi": "1"}}]},
            "plan_zone": {"features": [{"properties": {"zone_code": "GRZ1", "zone_description": "GENERAL RESIDENTIAL"}}]},
            "plan_overlay": {"features": [{"properties": {"zone_code": "LSIO", "zone_description": "LAND SUBJECT TO INUNDATION"}},
                                          {"properties": {"zone_code": "FO1", "zone_description": "FLOODWAY"}}]},
            "bushfire_prone_area": {"features": [{"properties": {}}]},
            "v_property_mp": {"features": [{"geometry": SQUARE, "properties": {"prop_property_type": "O"}}]},
        })
        g = vicmap.geocode("1 Fake Street, Testville", fetch=f)
        self.assertEqual(g["property_pfi"], "1")
        p = vicmap.planning(g["lat"], g["lon"], fetch=f)
        shp = vicmap.parcel("1", fetch=f)
        r = vicmap.risks_from(p, shp, listed_land=700)
        sev = {(x["risk_type"], x["severity"]) for x in r}
        self.assertIn(("flood", "veto"), sev)
        self.assertIn(("flood", "verify"), sev)
        self.assertIn(("bushfire", "verify"), sev)
        self.assertIn(("land_area", "verify"), sev)  # 政府面积与挂牌面积相差 >15%

    def test_no_address(self):
        self.assertIsNone(vicmap.geocode("999 Nowhere Rd, Nowhere", fetch=fake_fetch({})))


class TestSchools(unittest.TestCase):
    def test_lookup(self):
        gj = {"features": [{"properties": {"School_Name": "Testville PS"}, "geometry": SQUARE}]}
        z = schools.SchoolZones(layers={"primary": gj})
        self.assertEqual(z.lookup(-37.9005, 145.0005)["primary"], ["Testville PS"])
        self.assertEqual(z.lookup(-38.0, 145.0)["primary"], [])


class TestSOI(unittest.TestCase):
    def test_parse_new_format(self):
        d = soi.parse(SOI_TEXT)
        self.assertEqual(d["price_low"], 1_000_000)
        self.assertEqual(d["median"], 1_050_000)
        self.assertEqual(len(d["comparables"]), 2)
        self.assertEqual(d["comparables"][1]["land_sqm"], 800)
        self.assertEqual(d["subject"]["land_sqm"], 700)
        self.assertEqual(d["date_prepared"], "2026-12-01")

    def test_parse_old_format(self):
        d = soi.parse(OLD_SOI)
        self.assertEqual([c["price"] for c in d["comparables"]], [980_000, 1_020_000])

    def test_adjust_and_estimate(self):
        d = soi.parse(SOI_TEXT)
        adj = soi.adjusted_prices(d["comparables"], 700)
        self.assertEqual(adj[0], 1_150_000)
        self.assertLess(adj[1], 1_200_000)  # 可比地块更大 → 下调
        est = soi.comps_estimate(adj)
        self.assertEqual(est["n"], 2)
        self.assertIsNone(soi.comps_estimate([]))


class TestValueWithComps(unittest.TestCase):
    def test_underquote_not_undervalued(self):
        """可比成交高于指导价：预计成交价上调，不把报低价当低估。"""
        comps = {"expected": 1_300_000, "low": 1_170_000, "high": 1_430_000, "n": 3, "spread": 5.0}
        a = V.analyze(LST, SUB, comps=comps)
        b = V.analyze(LST, SUB)
        self.assertEqual(a["price_est"], 1_170_000)
        self.assertNotIn("缺可比成交", a["flags"])
        self.assertIn("可比成交", a["fair"]["basis"])
        self.assertGreater(a["score"]["confidence"], b["score"]["confidence"])

    def test_townhouse_no_unit_median_valuation(self):
        sub = dict(SUB, unit_median=600_000, unit_cagr10=3.0)
        a = V.analyze(dict(LST, land_sqm="250"), sub, prop_type="townhouse")
        self.assertIsNone(a["fair"]["expected"])  # 不用 unit 中位价代替
        self.assertIsNone(a["ratio"])
        self.assertIsNone(a["prices"]["suggested_max"])
        self.assertIn("price_value", a["score"]["missing"])
        self.assertTrue(any("无同类成交" in f for f in a["flags"]))
        comps = {"expected": 800_000, "low": 720_000, "high": 880_000, "n": 3, "spread": 4.0}
        b = V.analyze(dict(LST, land_sqm="250", lo=780_000, hi=820_000), sub, prop_type="townhouse", comps=comps)
        self.assertEqual(b["fair"]["expected"], 800_000)
        self.assertGreater(b["score"]["confidence"], a["score"]["confidence"])

    def test_four_prices_separate(self):
        comps = {"expected": 1_150_000, "low": 1_035_000, "high": 1_265_000, "n": 3, "spread": 5.0}
        a = V.analyze(LST, SUB, comps=comps)
        p = a["prices"]
        self.assertEqual(p["guide_high"], 1_100_000)
        self.assertEqual(p["expected_sale"], 1_100_000)
        self.assertIsNotNone(p["fair_mid"])
        self.assertLess(p["suggested_max"], p["fair_mid"])
        self.assertIn("status", a["cross_check"])


if __name__ == "__main__":
    unittest.main()


class TestEnrichDB(unittest.TestCase):
    def setUp(self):
        from jpis import db, sources
        self.c = db.connect(":memory:")
        sources.seed(self.c)
        self.c.execute("INSERT INTO properties(property_id,address,address_norm,first_seen,last_seen) VALUES('p1','1 Fake St, Testville','1 fake st testville','2026-12-01','2026-12-01')")

    def test_enrich_versioned_and_vetoes(self):
        from jpis import enrich
        resp = {
            "typeNames=open-data-platform%3Aaddress": {"features": [{"geometry": {"coordinates": [145.0005, -37.9005]},
                                                                      "properties": {"ezi_address": "1 FAKE STREET TESTVILLE 3999", "property_pfi": "1"}}]},
            "plan_zone": {"features": [{"properties": {"zone_code": "NRZ1", "zone_description": "NRZ"}}]},
            "plan_overlay": {"features": [{"properties": {"zone_code": "LSIO", "zone_description": "INUNDATION"}}]},
            "v_property_mp": {"features": [{"geometry": SQUARE, "properties": {}}]},
        }
        self.assertIn("planning", enrich.vetoes_for(self.c, "p1"))
        r = enrich.enrich_property(self.c, "p1", "1 Fake St, Testville", 9000, fetch=fake_fetch(resp))
        self.assertTrue(r.get("changed"))
        r2 = enrich.enrich_property(self.c, "p1", "1 Fake St, Testville", 9000, fetch=fake_fetch(resp))
        self.assertFalse(r2.get("changed"))  # 无变化不重复写
        v = enrich.vetoes_for(self.c, "p1")
        self.assertEqual(v["flood"], "verify")
        self.assertNotIn("bushfire", v)  # 已核查且无山火风险
        self.assertEqual(v["title"], "verify")
        self.assertEqual(enrich.geo_extra(self.c, "p1")["overlays"], ["LSIO"])

    def test_enrich_failure_isolated(self):
        from jpis import enrich
        def boom(url):
            raise OSError("network down")
        r = enrich.enrich_property(self.c, "p1", "1 Fake St, Testville", fetch=boom)
        self.assertTrue(r["status"].startswith("failed"))

    def test_import_soi_and_comps(self):
        from jpis import enrich
        d = enrich.import_soi(self.c, "p1", None, "https://example.com/soi.pdf", 700, text=SOI_TEXT)
        self.assertEqual(d["estimate"]["n"], 2)
        enrich.import_soi(self.c, "p1", None, None, 700, text=SOI_TEXT)  # 重复导入不重复写
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM comparable_sales").fetchone()[0], 2)
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM sold_properties").fetchone()[0], 2)


class TestQuality(unittest.TestCase):
    def setUp(self):
        from jpis import db, sources, quality
        self.c = db.connect(":memory:"); sources.seed(self.c); quality.ensure(self.c)
        for pid in ("p1", "p2"):
            self.c.execute("INSERT INTO properties(property_id,address,address_norm,first_seen,last_seen) VALUES(?,?,?,?,?)",
                           (pid, pid, pid, "2026-12-01", "2026-12-01"))

    def test_dedup_across_formats(self):
        from jpis import quality as Q
        for i, (addr, pid) in enumerate([("22 Fake St TESTVILLE 3999", "p1"), ("22 FAKE STREET TESTVILLE VIC 3999", "p2"),
                                         ("22 Fake St, Testville", "p1")]):
            self.c.execute("INSERT INTO sold_properties(address,sold_date,price,source_id,collected_at) VALUES(?,?,?,?,?)",
                           (addr, "2026-11-14", 1_206_000, "agency_soi", "x"))
            sid = self.c.execute("SELECT MAX(id) FROM sold_properties").fetchone()[0]
            self.c.execute("INSERT INTO comparable_sales(subject_property_id,sold_id,adjusted_price,created_at) VALUES(?,?,?,?)",
                           (pid, sid, 1_206_000, "x"))
        r = Q.dedup_sales(self.c)
        self.assertEqual(r["unique_sales"], 1)
        self.assertEqual(r["merged_duplicates"], 2)
        self.assertEqual(r["links"], 2)  # p1 的重复链接被删除
        self.assertEqual(r["cited_by_multiple"], 1)

    def test_cross_validate(self):
        from jpis import quality as Q
        c = {"expected": 1_000_000, "n": 3}
        self.assertTrue(Q.cross_validate(c, 1_050_000)["independent"])
        self.assertFalse(Q.cross_validate(c, 800_000)["independent"])
        self.assertFalse(Q.cross_validate(None, 800_000)["independent"])

    def test_title_checks(self):
        from jpis import quality as Q
        r = Q.title_checks("townhouse", {"plan_number": "PS123456", "common_property": True}, None, None, None, "Owners Corporation fees $1,200")
        st = {x["item"]: x["status"] for x in r}
        self.assertEqual(st["产权类型"], "风险")
        self.assertEqual(st["业主委员会费用"], "风险")
        h = Q.title_checks("house", {"plan_number": "LP12345"}, {"area_sqm": 700, "width_m": 15, "depth_m": 46, "compactness": 0.6}, 700)
        self.assertEqual({x["item"]: x["status"] for x in h}["实际可用面积"], "已核")

    def test_documents_and_tags(self):
        from jpis import quality as Q
        import tempfile, os
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as f:
            f.write(b"%PDF-1.4 fake")
        self.assertTrue(Q.save_document(self.c, "p1", "soi", "https://example.com/a.pdf", f.name, "2026-12-01"))
        self.assertFalse(Q.save_document(self.c, "p1", "soi", "https://example.com/a.pdf", f.name, "2026-12-01"))  # 同一文件不重复
        os.unlink(f.name)
        a = {"ratio": 0.95, "cagr_base": 4.8, "class": "B", "land": {}, "neighbour": {}}
        tags = Q.opportunity_tags(a, price_drop_pct=5)
        self.assertEqual(len(tags), 3)
