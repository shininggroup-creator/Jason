"""JPIS-PRIORITY-002 性价比与回报引擎测试（全部为虚构数据）。"""
import unittest

from jpis import value as V

SUB = {"suburb": "Testville", "median": 1_000_000, "cagr10": 5.0, "maxdd": -10.0, "train": "Y", "years": "2016-2026",
       "growth": 0.8, "infra": 0.4, "resilience": 0.6, "liquidity": 0.7, "yield_cost": 0.5}
COMPS = lambda p: {'n': 3, 'expected': p, 'low': p * 0.9, 'high': p * 1.1, 'spread': 5.0, 'median': p}
RICH = dict(SUB, suburb="Richville", median=1_400_000)


def lst(**kw):
    d = {"address": "1 Fake St, Testville", "suburb": "Testville", "guide_text": "$900k", "sale_method": "PT",
         "lo": 900_000, "hi": 900_000, "land_sqm": "650", "land_pct": 0.5, "status": "for_sale"}
    d.update(kw)
    return d


class TestValue(unittest.TestCase):
    def test_weights_sum_and_order(self):
        self.assertEqual(sum(V.WEIGHTS_V2.values()), 100)
        self.assertEqual(V.WEIGHTS_V2["price_value"], 25)
        self.assertEqual(V.WEIGHTS_V2["land_value"], 20)

    def test_purchase_estimate_auction_premium(self):
        p, note = V.purchase_estimate(1_000_000, 1_000_000, "Auction 2026-12-12")
        self.assertEqual(p, 1_050_000)
        self.assertIn("假设", note)
        self.assertEqual(V.purchase_estimate(None, None)[0], None)

    def test_fair_range_wider_without_comps(self):
        a = V.fair_range(1_000_000, 650, 0)
        b = V.fair_range(1_000_000, 650, 5)
        self.assertGreater(a["high"] - a["low"], b["high"] - b["low"])
        self.assertIn("非估值", a["basis"])

    def test_bigger_land_higher_expected(self):
        self.assertGreater(V.expected_price(1e6, 900), V.expected_price(1e6, 500))

    def test_same_growth_different_cost_different_net(self):
        # 同样年化增长，持有成本高的净收益更低
        a = V.returns(1_000_000, 4.0, 5_000)
        b = V.returns(1_000_000, 4.0, 15_000)
        self.assertEqual(a["scenarios"]["基准"][10]["gain"], b["scenarios"]["基准"][10]["gain"])
        self.assertGreater(a["scenarios"]["基准"][10]["net_nominal"], b["scenarios"]["基准"][10]["net_nominal"])
        self.assertLess(a["scenarios"]["基准"][10]["net_real"], a["scenarios"]["基准"][10]["net_nominal"])
        self.assertLess(a["scenarios"]["悲观"][20]["value"], a["scenarios"]["乐观"][20]["value"])

    def test_stress_negative_equity_at_30(self):
        st = V.stress(1_000_000, 1_060_000, lvr=0.8)
        self.assertEqual(st[1]["equity_at_lvr"], 0)
        self.assertLess(st[2]["equity_at_lvr"], 0)
        self.assertLess(st[0]["loss_if_sold"], 0)

    def test_base_cagr_not_pure_extrapolation(self):
        g, _ = V.base_cagr(12.0)
        self.assertLessEqual(g, V.ASSUMPTIONS["cagr_bounds"][1])

    def test_cheap_is_not_opportunity_without_evidence(self):
        sub = dict(SUB, train="N", infra=0.3, cagr10=2.0, median=900_000)
        self.assertEqual(V.classify(sub, 0.8)[0], "B-证据不足")
        self.assertEqual(V.classify(SUB, 0.8)[0], "B")
        self.assertEqual(V.classify(RICH, 0.85)[0], "A")
        self.assertEqual(V.classify(RICH, 1.0)[0], "A-观察")

    def test_veto_not_offset(self):
        a = V.analyze(lst(), SUB, vetoes={"flood": "veto"})
        self.assertEqual(a["score"]["status"], "否决")
        self.assertEqual(V.rank([a]), [])

    def test_missing_data_no_fake_high_score(self):
        full = V.analyze(lst(), SUB)
        miss = V.analyze(lst(land_sqm=None), dict(SUB, growth=None))
        self.assertLess(miss["mid"], full["mid"])
        self.assertIn("growth_potential", miss["score"]["missing"])
        self.assertLess(miss["score"]["confidence"], full["score"]["confidence"])

    def test_no_comps_flagged_and_range_only(self):
        a = V.analyze(lst(), SUB)
        self.assertIn("缺可比成交", a["flags"])
        self.assertIsNone(a["score"]["score"])  # 可信度不足 0.6 只给区间

    def test_no_comps_goes_to_weak_list(self):
        a = V.analyze(lst(), SUB)
        md = V.render([a], 1_250_000, "2026-12-08")
        self.assertIn("潜在捡漏", md)
        self.assertIn("待核实", md)
        self.assertIn("前 0 名", md)

    def test_answer_six_and_render(self):
        xs = [V.analyze(lst(address=f"{i} Fake St, Testville", lo=p, hi=p, land_sqm=str(l), land_pct=i / 5), SUB,
                        neighbour=("Richville", 1_400_000), vetoes={"planning": "verify"}, comps=COMPS(p))
              for i, (p, l) in enumerate([(850_000, 700), (1_000_000, 600), (1_180_000, 800), (1_400_000, 650)], 1)]
        six = V.answer_six(xs, 1_250_000)
        self.assertEqual(len(six), 6)
        self.assertNotIn("4 Fake St, Testville", [a["address"] for k, a in six.items() if a and not k.startswith("降价")])
        md = V.render(xs, 1_250_000, "2026-12-08", V.sensitivity(xs, n=30))
        self.assertIn("今日六问", md)
        self.assertIn("四种价格", md)
        self.assertIn("Richville", md)

    def test_suburb_score_separate(self):
        r = V.suburb_score(dict(SUB, value_gap=0.6, land=0.5), 0.4)
        self.assertEqual(set(r["sub"]), set(V.WEIGHTS_V2))


if __name__ == "__main__":
    unittest.main()


class TestDailyIntegration(unittest.TestCase):
    def test_daily_uses_value_section(self):
        import tempfile
        from pathlib import Path
        from jpis import config, db, report, sources
        with tempfile.TemporaryDirectory() as d:
            cfg = config.Config(private_dir=Path(d), budget_price=1_250_000)
            c = db.connect(":memory:"); sources.seed(c)
            cfg.reports_dir.mkdir(parents=True)
            xs = [V.analyze(lst(), SUB)]
            (cfg.reports_dir / "value-2026-12-08.md").write_text(V.render(xs, 1_250_000, "2026-12-08"), encoding="utf-8")
            md = report.daily(c, cfg, "2026-12-08")
            self.assertIn("今日六问", md)
            self.assertIn("## 四、", md)


class TestLoanView(unittest.TestCase):
    def test_loan_80(self):
        o = V.loan_view(1_000_000, 1_060_000, 10_000, 1_500_000, 0.8, 7.0, 600)
        self.assertEqual(o["loan"], 800_000)
        self.assertEqual(o["cash_in"], 260_000)
        self.assertTrue(5_000 < o["monthly_pi"] < 5_500)  # 80 万 30 年 7% 约 $5,322
        self.assertGreater(o["monthly_pi_buffer"], o["monthly_pi"])
        self.assertIn("无", o["lmi"])
        self.assertIn("LMI", V.loan_view(1e6, 1.06e6, 1e4, 1.5e6, 0.9)["lmi"])

    def test_analyze_with_finance_and_budget(self):
        a = V.analyze(lst(lo=1_200_000, hi=1_200_000), dict(SUB, rent=600), finance={"lvr": 0.8, "rate_pct": 7.0}, budget=1_250_000,
                      comps=COMPS(1_200_000))
        self.assertFalse(a["fits_all_in"])
        self.assertIsNotNone(a["loan"])
        md = V.render([a], 1_250_000, "2026-12-08")
        self.assertIn("贷款视角", md)
        self.assertIn("建议放弃价", md)
