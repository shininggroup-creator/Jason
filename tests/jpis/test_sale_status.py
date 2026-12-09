"""LIVE-011：销售状态与推荐名单（虚构数据）。
复现的问题：Under Offer 房源（真实案例 6 Dryad Ct、1 Earle Cl）仍进入正常推荐名单。
"""
import unittest

from jpis import db, daily, listings as L, sources, value as V
from jpis.adapters import agency


def mem():
    c = db.connect(":memory:")
    sources.seed(c)
    return c


def rec(addr, **kw):
    return {"address": addr, "guide_text": "$900,000 - $950,000", "suburb": "Testville", **kw}


def A(addr, status, price=900_000):
    """最小分析结果：只含推荐筛选用到的字段。"""
    return {"address": addr, "property_id": L.property_id(addr), "price_est": price, "score": {"status": "可评"},
            "mid": 60.0, "sale_status": status, "a_list": True, "b_list": False, "prop_type": "house", "prices": {},
            "tags": [], "class": "A", "ratio": 1.0, "url": "u", "confidence_label": "中"}


class TestNormStatus(unittest.TestCase):
    def test_six_states(self):
        self.assertEqual(L.norm_status("For Sale"), "for_sale")
        self.assertEqual(L.norm_status("available"), "for_sale")
        self.assertEqual(L.norm_status("Under Offer"), "under_offer")
        self.assertEqual(L.norm_status("Under Contract"), "under_contract")
        self.assertEqual(L.norm_status("sold"), "sold")
        self.assertEqual(L.norm_status("withdrawn"), "withdrawn")

    def test_missing_status_is_unknown_not_for_sale(self):
        self.assertEqual(L.norm_status(None), "unknown")
        self.assertEqual(L.norm_status(""), "unknown")

    def test_agency_text_keeps_contract_separate(self):
        self.assertEqual(agency._status_from_text("Under Contract"), "under_contract")
        self.assertEqual(agency._status_from_text("Under Offer"), "under_offer")


class TestRecommendationBuckets(unittest.TestCase):
    def test_bucket_of_each_state(self):
        self.assertEqual(V.sale_bucket({"sale_status": "for_sale"}), "available")
        self.assertEqual(V.sale_bucket({"sale_status": "auction"}), "available")
        self.assertEqual(V.sale_bucket({"sale_status": "under_offer"}), "watch")
        self.assertEqual(V.sale_bucket({"sale_status": "under_contract"}), "watch")
        self.assertEqual(V.sale_bucket({"sale_status": "unknown"}), "verify")
        self.assertEqual(V.sale_bucket({"sale_status": "sold"}), "exit")
        self.assertEqual(V.sale_bucket({"sale_status": "withdrawn"}), "exit")

    def test_under_offer_not_in_main_list(self):
        """Dryad / Earle 场景：在预算内、分数高，但 Under Offer，不能进主推荐。"""
        an = [A("6 Dryad Ct", "under_offer"), A("1 Earle Cl", "under_offer"), A("3 Verbena St", "for_sale")]
        main = [a["address"] for a in an if V.eligible(a, 1_250_000)]
        self.assertEqual(main, ["3 Verbena St"])
        self.assertEqual([a["address"] for a in V.watch_list(an, 1_250_000)], ["6 Dryad Ct", "1 Earle Cl"])

    def test_unknown_goes_to_verify_not_main(self):
        an = [A("9 Unknown Rd", "unknown")]
        self.assertFalse(V.eligible(an[0], 1_250_000))
        self.assertEqual(V.watch_list(an, 1_250_000)[0]["sale_bucket"], "verify")

    def test_daily_ranking_excludes_watch(self):
        ids = [r["address"] for r in daily.rank_ids([A("6 Dryad Ct", "under_offer"), A("3 Verbena St", "for_sale")], 1_250_000)]
        self.assertEqual(ids, ["3 Verbena St"])


class TestStatusFlowsFromDatabase(unittest.TestCase):
    def test_active_properties_carry_status_and_relist_recovers(self):
        c = mem()
        L.observe(c, rec("6 Dryad Ct", url="d", status="under offer"), platform="p", source_id="agency_pages", day="2026-12-08")
        p = {x["address"]: x for x in L.active_properties(c)}["6 Dryad Ct"]
        self.assertEqual(p["status"], "under_offer")
        # 交易失败、重新挂牌：回到 for_sale 后应能重新进入推荐
        L.observe(c, rec("6 Dryad Ct", url="d", status="for sale"), platform="p", source_id="agency_pages", day="2026-12-20")
        p = {x["address"]: x for x in L.active_properties(c)}["6 Dryad Ct"]
        self.assertEqual(p["status"], "for_sale")

    def test_sold_and_withdrawn_leave_active_but_keep_history(self):
        c = mem()
        L.observe(c, rec("2 B St", url="b"), platform="p", source_id="agency_pages", day="2026-12-01")
        L.observe(c, rec("2 B St", url="b", status="sold", sold_price=950_000), platform="p", source_id="agency_pages", day="2026-12-09")
        self.assertNotIn("2 B St", [x["address"] for x in L.active_properties(c)])
        self.assertEqual(c.execute("SELECT COUNT(*) FROM listing_history").fetchone()[0], 2)

    def test_unknown_status_stays_tracked(self):
        c = mem()
        L.observe(c, rec("9 Unknown Rd", url="x"), platform="p", source_id="agency_pages", day="2026-12-08")
        p = {x["address"]: x for x in L.active_properties(c)}["9 Unknown Rd"]
        self.assertEqual(p["status"], "unknown")


if __name__ == "__main__":
    unittest.main()


class Live012Wrapup(unittest.TestCase):
    """LIVE-012 收尾：旧缓存缺状态不得默认在售；状态口径调整移出的房源不得被日报当作市场下架。"""

    def test_missing_status_is_verify_not_available(self):
        a = A("x", "for_sale")
        del a["sale_status"]
        self.assertEqual(V.sale_bucket(a), "verify")
        self.assertFalse(V.eligible(a, 1_250_000))
        self.assertEqual([w["address"] for w in V.watch_list([a], 1_250_000)], ["x"])

    def test_diff_moves_status_changes_to_watch_not_gone(self):
        from jpis import diff
        prev = [{"property_id": "p1", "address": "1 A St", "prop_type": "house"},
                {"property_id": "p2", "address": "2 B St", "prop_type": "house"}]
        cur = [{"property_id": "p1", "address": "1 A St", "prop_type": "house"}]
        cmp_ = diff.compare_rankings(prev, cur, watch={"p2": "under_offer"})
        h = cmp_["house"]
        self.assertEqual(h["gone"], [])
        self.assertEqual(h["to_watch"], ["2 B St"])
        txt = "\n".join(diff.render(cmp_, [], [], "2026-12-09"))
        self.assertIn("转入观察名单", txt)
        self.assertNotIn("消失（可能已售或撤盘）1", txt)

    def test_diff_without_watch_keeps_old_behaviour(self):
        from jpis import diff
        prev = [{"property_id": "p2", "address": "2 B St", "prop_type": "house"}]
        h = diff.compare_rankings(prev, [])["house"]
        self.assertEqual(h["gone"], ["2 B St"])
        self.assertEqual(h["to_watch"], [])


class ReviewFix(unittest.TestCase):
    """独立复审发现：六问“降价后值得考虑”从全部结果里挑，没过销售状态。"""

    def _x(self, addr, status, ratio):
        a = A(addr, status)
        a.update(ratio=ratio, subscores={"growth_potential": 1, "land_value": 1}, reward_risk={"ratio": 1}, loan=None)
        return a

    def test_drop_pick_excludes_under_offer_and_unknown(self):
        xs = [self._x("ok", "for_sale", 1.0), self._x("uo", "under_offer", 1.3), self._x("unk", "unknown", 1.4)]
        xs[1]["mid"] = 90.0; xs[2]["mid"] = 95.0
        six = V.answer_six(xs, 1_250_000)
        self.assertIsNone(six["降价后值得考虑（现价偏贵但质量高）"])

    def test_drop_pick_keeps_available(self):
        xs = [self._x("ok", "for_sale", 1.0), self._x("dear", "for_sale", 1.3)]
        self.assertEqual(V.answer_six(xs, 1_250_000)["降价后值得考虑（现价偏贵但质量高）"]["address"], "dear")
