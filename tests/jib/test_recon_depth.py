import unittest

from tools.jib.recon import depth as D
from tools.jib.recon import judgment as J


def tri(**kw):
    return {"triage": kw}


class Dispatch(unittest.TestCase):
    def test_low_risk_capped_is_light(self):
        self.assertEqual(D.decide(tri(stake=800, reversible=False, loss_capped=True, evidence="充分"))["level"], "轻量")

    def test_red_flag_blocks_simplification(self):
        d = D.decide(tri(stake=800, loss_capped=True, evidence="充分", red_flags=["收款户名与登记主体不符"]))
        self.assertEqual(d["level"], "专业")

    def test_high_irreversible_insufficient_is_deep(self):
        self.assertEqual(D.decide(tri(stake=60000, reversible=False, loss_capped=False, evidence="不足"))["level"], "深度")

    def test_check_costlier_than_stake_caps_depth(self):
        d = D.decide(tri(stake=25000, evidence="不足", investigation_cost=30000))
        self.assertEqual(d["level"], "专业")

    def test_high_but_sufficient_stays_professional(self):
        self.assertEqual(D.decide(tri(stake=60000, evidence="充分"))["level"], "专业")

    def test_unknown_stake(self):
        self.assertEqual(D.decide(tri(evidence="部分"))["level"], "专业")

    def test_future_decisions_listed_separately(self):
        out = D.render(tri(stake=800, loss_capped=True, future_decisions=["明年 2 万澳元大单前查 RCM"]))
        self.assertIn("不作为本次决策的前提", out)


def _light_case(signals):
    return {"requirement": {"options": ["下样品单", "不下"]},
            "judgment": {"bottom_line": "下样品单", "recommendation": "A", "changes_if": signals,
                         "risks": [{"text": "大单前 RCM 测试报告不齐", "indicator": "索要测试报告"}]}}


class LightJudgment(unittest.TestCase):
    def test_light_skips_register_demands(self):
        c = _light_case(["收款账户改为个人"])
        self.assertEqual([x["code"] for x in J.check(c, "轻量")], [])
        self.assertTrue({"J04", "J05", "J06"} & {x["code"] for x in J.check(c, "专业")})

    def test_light_still_catches_scope_creep(self):
        self.assertIn("J09", [x["code"] for x in J.check(_light_case(["拿不出测试报告就暂停"]), "轻量")])

    def test_too_many_stop_signals(self):
        c = _light_case(["收款账户改为个人", "要求改银行转账", "对方失联"])
        self.assertIn("J10", [x["code"] for x in J.check(c, "轻量")])
        self.assertNotIn("J10", [x["code"] for x in J.check(c, "专业")])

    def test_future_scope_signal_not_counted(self):
        c = _light_case(["收款账户改为个人", "要求改银行转账", {"signal": "大单前查 RCM", "scope": "后续"}])
        self.assertNotIn("J10", [x["code"] for x in J.check(c, "轻量")])


if __name__ == "__main__":
    unittest.main()
