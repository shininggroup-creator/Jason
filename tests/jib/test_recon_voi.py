import unittest

from tools.jib.recon import voi

CASE = {
    "hypotheses": {"compliant": 0.6, "noncompliant": 0.4},
    "actions": {"sign": {"compliant": 30000, "noncompliant": -90000}, "pass": {"compliant": 0, "noncompliant": 0}},
    "checks": [
        {"id": "C1", "text": "核验认证证书编号", "cost": 100,
         "results": {"listed": {"compliant": 0.95, "noncompliant": 0.05}, "missing": {"compliant": 0.05, "noncompliant": 0.95}}},
        {"id": "C2", "text": "再看 3 份样品外观", "cost": 200,
         "results": {"good": {"compliant": 0.9, "noncompliant": 0.9}, "bad": {"compliant": 0.1, "noncompliant": 0.1}}},
    ],
}


class VoiTests(unittest.TestCase):
    def test_current_best_and_ranking(self):
        r = voi.plan(CASE)
        self.assertEqual(r["current_action"], "pass")          # 0.6*30000 - 0.4*90000 = -18000 < 0
        self.assertEqual(r["worth_doing"], ["C1"])
        c2 = next(x for x in r["checks"] if x["id"] == "C2")
        self.assertEqual(c2["diagnosticity"], 1.0)
        self.assertFalse(c2["changes_decision"])
        self.assertEqual(c2["evsi"], 0.0)

    def test_evsi_value(self):
        c1 = voi.evaluate_check(CASE, CASE["checks"][0])
        # listed: p=0.59, post compliant=0.966 -> sign EV ~ 25932; missing -> pass 0. EVSI = 0.59*25932 ~ 15300
        self.assertAlmostEqual(c1["evsi"], 0.6 * 0.95 * 30000 - 0.4 * 0.05 * 90000, delta=1)
        self.assertTrue(c1["worth_doing"])

    def test_stop_when_nothing_changes_decision(self):
        low = {"hypotheses": {"ok": 0.95, "bad": 0.05},
               "actions": {"buy": {"ok": 2000, "bad": -500}, "skip": {"ok": 0, "bad": 0}},
               "checks": [{"id": "X1", "cost": 300, "results": {"clean": {"ok": 0.9, "bad": 0.5}, "flag": {"ok": 0.1, "bad": 0.5}}}]}
        r = voi.plan(low)
        self.assertTrue(r["stop"])
        self.assertEqual(r["current_action"], "buy")
        self.assertIn("停止收集", voi.render(r))


if __name__ == "__main__":
    unittest.main()
