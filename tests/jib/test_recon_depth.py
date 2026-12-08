import unittest

from tools.jib.recon import depth as D
from tools.jib.recon import judgment as J


def tri(**kw):
    return {"triage": kw}


class Dispatch(unittest.TestCase):
    def test_low_risk_capped_is_light(self):
        # 第二轮复审后：轻量档要求风险字段明确填写（空列表 = 已查无发现）
        self.assertEqual(D.decide(screened(stake=800, reversible=False, loss_capped=True, evidence="充分"))["level"], "轻量")

    def test_red_flag_blocks_simplification(self):
        d = D.decide(tri(stake=800, loss_capped=True, evidence="充分", red_flags=["收款户名与登记主体不符"]))
        self.assertEqual(d["level"], "专业")

    def test_high_irreversible_insufficient_is_deep(self):
        self.assertEqual(D.decide(tri(stake=60000, reversible=False, loss_capped=False, evidence="不足"))["level"], "深度")

    def test_check_costlier_than_stake_caps_depth(self):
        # 审核 P0-2 后：只有损失可逆或有上限时才因费用降档；不可逆的情形见 ReviewP0
        d = D.decide(tri(stake=25000, reversible=True, evidence="不足", investigation_cost=30000))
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


class ReviewP0(unittest.TestCase):
    """JIB-RECON-CODE-REVIEW-001：只按金额分档、费用高就降档的问题。"""

    def test_p0_1_low_stake_insufficient_evidence_not_light(self):
        self.assertNotEqual(D.decide(tri(stake=500, reversible=True, evidence="不足"))["level"], "轻量")

    def test_p0_1_critical_unknown_not_light(self):
        d = D.decide(tri(stake=500, loss_capped=True, evidence="充分", critical_unknowns=["收货人是否真实存在"]))
        self.assertNotEqual(d["level"], "轻量")

    def test_p0_1_compliance_gap_not_light(self):
        d = D.decide(tri(stake=900, loss_capped=True, evidence="充分", compliance_gaps=["产品未做强制安全认证即上架销售"]))
        self.assertNotEqual(d["level"], "轻量")

    def test_p0_1_gap_resolvable_before_commit_may_stay_light(self):
        gap = {"text": "入场前须提交公众责任险证明", "resolvable_before_commit": True}
        self.assertEqual(D.decide(screened(stake=180, reversible=True, evidence="充分", compliance_gaps=[gap]))["level"], "轻量")

    def test_p0_1_red_flag_irreversible_high_is_deep(self):
        d = D.decide(tri(stake=30000, evidence="部分", red_flags=["收款账户与签约主体不一致"]))
        self.assertEqual(d["level"], "深度")

    def test_p0_2_costly_check_with_fraud_risk_keeps_depth_and_holds(self):
        d = D.decide(tri(stake=25000, evidence="不足", investigation_cost=30000, red_flags=["收款账户为第三方公司"]))
        self.assertEqual(d["level"], "深度")
        self.assertTrue(d["hold_or_decline"])

    def test_p0_2_costly_check_irreversible_holds(self):
        d = D.decide(tri(stake=25000, evidence="不足", investigation_cost=30000))
        self.assertEqual(d["level"], "深度")
        self.assertTrue(d["hold_or_decline"])

    def test_p0_2_costly_check_reversible_may_downgrade(self):
        d = D.decide(tri(stake=25000, reversible=True, evidence="不足", investigation_cost=30000))
        self.assertFalse(d["hold_or_decline"])


def screened(**kw):
    """风险字段都已明确填写（空列表表示已查过、没有发现）。"""
    base = {"red_flags": [], "critical_unknowns": [], "compliance_gaps": []}
    base.update(kw)
    return {"triage": base}


class Review2MissingFields(unittest.TestCase):
    """第二轮复审：风险字段没填时，不能当成“已查无风险”而进入轻量档。"""

    def test_missing_risk_fields_not_light(self):
        d = D.decide(tri(stake=300, reversible=True, evidence="充分"))
        self.assertNotEqual(d["level"], "轻量")
        self.assertTrue(any("未填写" in w for w in d["why"]))

    def test_partially_missing_fields_not_light(self):
        d = D.decide({"triage": {"stake": 300, "reversible": True, "evidence": "充分", "red_flags": [], "critical_unknowns": []}})
        self.assertNotEqual(d["level"], "轻量")

    def test_evidence_not_stated_not_light(self):
        self.assertNotEqual(D.decide(screened(stake=300, reversible=True))["level"], "轻量")

    def test_explicitly_screened_low_risk_is_light(self):
        self.assertEqual(D.decide(screened(stake=300, reversible=True, evidence="充分"))["level"], "轻量")

    def test_missing_fields_do_not_lower_high_risk(self):
        self.assertEqual(D.decide(tri(stake=60000, evidence="不足"))["level"], "深度")
