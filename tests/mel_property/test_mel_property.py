import unittest

from tools.mel_property import costs, history, listings_db, scoring


class TestCosts(unittest.TestCase):
    def test_duty_brackets(self):
        self.assertEqual(costs.transfer_duty(25_000), 350.0)
        self.assertEqual(costs.transfer_duty(130_000), 2_870.0)
        self.assertAlmostEqual(costs.transfer_duty(960_000), 52_670.0)
        self.assertEqual(costs.transfer_duty(1_000_000), 55_000.0)
        self.assertEqual(costs.transfer_duty(2_500_000), 142_500.0)

    def test_fhb_duty(self):
        self.assertEqual(costs.transfer_duty_fhb(590_000), 0)
        self.assertLess(costs.transfer_duty_fhb(700_000), costs.transfer_duty(700_000))
        self.assertEqual(costs.transfer_duty_fhb(1_000_000), costs.transfer_duty(1_000_000))

    def test_all_in_budget_inverts(self):
        b = 1_000_000
        p = costs.max_price_for_all_in(b)
        self.assertLessEqual(costs.upfront_costs(p)["total_outlay"], b)
        self.assertGreater(costs.upfront_costs(p + 2_000)["total_outlay"], b)

    def test_land_tax_ppr_exempt(self):
        self.assertEqual(costs.land_tax(900_000, True), 0.0)
        self.assertEqual(costs.land_tax(900_000, False), 2_250 + 300_000 * 0.006)


class TestHistory(unittest.TestCase):
    S = {"2000": 100, "2001": 110, "2002": 99, "2003": 105, "2004": 121, "2005": 120}

    def test_drawdown_and_recovery(self):
        d = history.drawdowns(self.S)
        self.assertEqual(d[0]["peak"], "2001")
        self.assertEqual(d[0]["trough"], "2002")
        self.assertEqual(d[0]["recovered"], "2004")
        self.assertEqual(d[0]["depth_pct"], -10.0)

    def test_no_interpolation(self):
        r = history.period_returns(self.S, (3, 30))
        self.assertIsNone(r[30])
        self.assertEqual(r[3]["start"], "2002")

    def test_real_return(self):
        r = history.period_returns({"2000": 100, "2010": 200}, (10,), {"2000": 100, "2010": 200})
        self.assertEqual(r[10]["real_total_pct"], 0.0)


class TestScoring(unittest.TestCase):
    FULL = {k: 1.0 for k in scoring.WEIGHTS}

    def test_veto_not_offset(self):
        r = scoring.score(self.FULL, {k: 1 for k in self.FULL}, {"flood": "veto"})
        self.assertEqual(r["status"], "否决")
        self.assertIsNone(r["score"])

    def test_low_confidence_no_point_score(self):
        r = scoring.score(self.FULL, {k: 0.3 for k in self.FULL})
        self.assertIsNone(r["score"])
        self.assertLess(r["range"][0], 100)

    def test_missing_dimension_flags(self):
        sub = dict(self.FULL, growth_potential=None)
        r = scoring.score(sub, {k: 1 for k in self.FULL})
        self.assertIn("growth_potential", r["missing"])
        self.assertEqual(r["status"], "待核实")

    def test_sensitivity_runs(self):
        items = {"A": {"sub": dict(self.FULL), "conf": {k: 1 for k in self.FULL}},
                 "B": {"sub": {k: 0.5 for k in self.FULL}, "conf": {k: 1 for k in self.FULL}}}
        s = scoring.sensitivity(items, n=50)
        self.assertEqual(s["A"]["median_rank"], 1)


class TestListings(unittest.TestCase):
    def test_norm_and_guide(self):
        self.assertEqual(listings_db.listing_id("12 Smith Street, Box Hill North VIC 3129"),
                         listings_db.listing_id("12 smith st box hill north"))
        self.assertEqual(listings_db.parse_guide("$1,050,000 - $1,150,000"), (1_050_000, 1_150_000))
        self.assertEqual(listings_db.parse_guide("Offers over $980k"), (980_000, 980_000))
        self.assertEqual(listings_db.parse_guide("Contact agent"), (None, None))

    def test_events(self):
        db = listings_db.DB(":memory:")
        a = {"address": "1 Test St, Foo VIC 3000", "guide_text": "$1,000,000 - $1,100,000"}
        self.assertEqual(db.upsert(a, "2026-12-01"), "new")
        self.assertEqual(db.upsert(a, "2026-12-02"), "unchanged")
        self.assertEqual(db.upsert(dict(a, guide_text="$950,000 - $1,045,000"), "2026-12-03"), "price_change")
        self.assertEqual(db.upsert(dict(a, status="sold", sold_price=1_010_000), "2026-12-04"), "status_change")
        self.assertEqual(db.upsert(a, "2026-12-20"), "relisted")


if __name__ == "__main__":
    unittest.main()
