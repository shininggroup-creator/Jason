"""LIVE-013：地块空间风险。Stephen St 实际案例：地址点在 R1Z，地块后侧边界与 IN1Z 相接，原查询只用地址点，漏报。
样本数据为 Vicmap 真实几何（2026-12-09 抓取，来源 Vicmap opendata WFS，CC BY 4.0，已裁剪到地块周边约 100 米）。"""
import json
import unittest
from pathlib import Path

from jpis import geo
from jpis.adapters import vicmap

FX = json.loads((Path(__file__).parent / "fixtures" / "stephen_spatial.json").read_text())


def fake_fetch(url):
    import urllib.parse
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
    layer = q["typeNames"].split(":")[1]
    return {"features": FX["bbox_layers"].get(layer, [])}


def square(lon0, lat0, m):
    """以 (lon0, lat0) 为西南角、边长约 m 米的正方形。"""
    import math
    dy = m / 111_195.0
    dx = m / (111_195.0 * math.cos(math.radians(lat0)))
    return {"type": "Polygon", "coordinates": [[[lon0, lat0], [lon0 + dx, lat0], [lon0 + dx, lat0 + dy], [lon0, lat0 + dy], [lon0, lat0]]]}


class TestRelation(unittest.TestCase):
    def setUp(self):
        self.p = square(145.0, -38.0, 20)              # 20×20 米地块
        self.lon_c, self.lat_c = 145.0 + 10 / 87_600, -38.0 + 10 / 111_195

    def test_point_in_whole(self):
        r = geo.relation(self.p, square(144.999, -38.001, 400), self.lon_c, self.lat_c)
        self.assertEqual(r["relation"], "point_in")
        self.assertGreater(r["overlap_pct"], 99)

    def test_partial_overlap_point_outside(self):
        f = square(145.0 + 14 / 87_600, -38.001, 300)  # 只盖住东侧约 6 米
        r = geo.relation(self.p, f, self.lon_c, self.lat_c)
        self.assertEqual(r["relation"], "overlap")
        self.assertTrue(20 < r["overlap_pct"] < 40)

    def test_touch(self):
        f = square(145.0 + 20 / 87_600, -38.0, 20)     # 东边界相接
        r = geo.relation(self.p, f, self.lon_c, self.lat_c)
        self.assertEqual(r["relation"], "touch")

    def test_near(self):
        f = square(145.0 + 35 / 87_600, -38.0, 20)     # 东侧 15 米外
        r = geo.relation(self.p, f, self.lon_c, self.lat_c)
        self.assertEqual(r["relation"], "near")
        self.assertTrue(13 < r["distance_m"] < 17)


    def test_narrow_strip_crossing_is_overlap(self):
        """复审发现：大地块被 2 米宽窄条横穿，网格采不到点，原来误判为 near。"""
        import math
        big = square(145.0, -38.0, 250)
        k = 111_195.0 * math.cos(math.radians(-38.0))
        x0, x1 = 145.0 - 10 / k, 145.0 + 260 / k
        y0 = -38.0 + 101 / 111_195.0
        y1 = y0 + 2 / 111_195.0
        strip = {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}
        r = geo.relation(big, strip, 145.0 + 5 / k, -38.0 + 5 / 111_195.0)
        self.assertEqual(r["relation"], "overlap")

    def test_tiny_misalignment_stays_touch(self):
        """边界数字化误差（相邻面伸进地块 0.15 米）仍判为相接，不当成重叠。"""
        f = square(145.0 + 19.85 / 87_600, -38.0, 20)
        r = geo.relation(self.p, f, self.lon_c, self.lat_c)
        self.assertEqual(r["relation"], "touch")


class TestStephen(unittest.TestCase):
    def test_bbox_axis_order_lat_first(self):
        seen = []
        def fetch(url):
            import urllib.parse
            seen.append(dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))["CQL_FILTER"])
            return fake_fetch(url)
        g = FX["geocode"]
        vicmap.spatial(FX["parcel"]["geometry"], g["lat"], g["lon"], fetch=fetch)
        a = [float(x) for x in seen[0][len("BBOX(geom,"):-1].split(",")]
        self.assertTrue(-39 < a[0] < -37 and 144 < a[1] < 146)   # 纬度在前


    def test_point_query_misses_industrial(self):
        """复现：原来只用地址点，查不到工业区。"""
        g = FX["geocode"]
        pt_zones = [f["properties"]["zone_code"] for f in FX["bbox_layers"]["plan_zone"]
                    if geo.contains(f["geometry"], g["lon"], g["lat"])]
        self.assertEqual(pt_zones, ["R1Z"])

    def test_spatial_finds_industrial_touch(self):
        g = FX["geocode"]
        sp = vicmap.spatial(FX["parcel"]["geometry"], g["lat"], g["lon"], pfi=g["property_pfi"], fetch=fake_fetch)
        ind = [r for r in sp["relations"] if r["code"].startswith("IN")]
        self.assertEqual([r["code"] for r in ind], ["IN1Z"])
        self.assertIn(ind[0]["relation"], ("touch", "near"))
        self.assertEqual(sp["meta"]["pfi"], g["property_pfi"])
        self.assertEqual(sp["meta"]["crs"], "EPSG:4326")
        own = [r for r in sp["relations"] if r["layer"] == "plan_zone" and r["relation"] == "point_in"]
        self.assertEqual([r["code"] for r in own], ["R1Z"])

    def test_risk_entries_are_review_only(self):
        g = FX["geocode"]
        sp = vicmap.spatial(FX["parcel"]["geometry"], g["lat"], g["lon"], pfi=g["property_pfi"], fetch=fake_fetch)
        rs = vicmap.spatial_risks(sp)
        ind = [r for r in rs if "IN1Z" in r["detail"]]
        self.assertEqual(len(ind), 1)
        self.assertEqual(ind[0]["severity"], "info")           # 只提示、人工复核，不进否决或扣分
        self.assertIn("人工复核", ind[0]["detail"])
        self.assertIn("不等于", ind[0]["detail"])              # 不把邻接等同于噪音、污染或贬值

    def test_no_parcel_means_unverified(self):
        rs = vicmap.spatial_risks(None)
        self.assertEqual(len(rs), 1)
        self.assertIn("待核实", rs[0]["detail"])


if __name__ == "__main__":
    unittest.main()
