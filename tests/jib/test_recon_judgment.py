import unittest

from tools.jib.recon import judgment as J


def _case(**kw):
    c = {
        "requirement": {"decision": "是否向该厂下首单", "options": ["下首单 2 个货柜", "先下 1 个试单", "放弃"]},
        "conclusions": [{"id": "C1", "text": "该厂很可能具备持续供货能力（85%）。", "probability": 0.85, "confidence": "中"}],
        "judgment": {
            "bottom_line": "建议先下 1 个试单，验货合格再追加",
            "recommendation": "B",
            "assumptions": [{"text": "海关记录口径前后一致", "basis": "有依据"}],
            "risks": [{"text": "交期延误", "likelihood": "不太可能", "impact": "中", "indicator": "排产表"}],
            "opportunities": [{"text": "独家区域代理", "likelihood": "约莫对半", "value": "高", "indicator": "对方回复"}],
            "changes_if": ["试单验货不合格"],
        },
    }
    c.update(kw)
    return c


def codes(c):
    return [x["code"] for x in J.check(c)]


class T(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(codes(_case()), [])

    def test_bands(self):
        self.assertEqual(J.bands_in("该厂很可能具备"), ["很可能"])
        self.assertEqual(J.bands_in("不太可能违约"), ["不太可能"])
        self.assertEqual(J.bands_in("可能存在问题"), [])          # 裸“可能”不算
        self.assertEqual(J.bands_in("It is very likely"), ["很可能"])

    def test_mismatch_and_mixing(self):
        c = _case(conclusions=[{"id": "C1", "text": "几乎确定会按期交货（60%），高信心。", "probability": 0.6}])
        self.assertIn("J02", codes(c))
        c = _case(conclusions=[{"id": "C1", "text": "我们以高信心认为该厂很可能按期交货。"}])
        self.assertIn("J03", codes(c))

    def test_decision_and_sides(self):
        c = _case()
        c["judgment"].update(bottom_line="该厂情况总体良好", recommendation="", opportunities=[])
        cs = codes(c)
        self.assertIn("J01", cs)
        self.assertIn("J04", cs)

    def test_risk_fields_assumptions_changes(self):
        c = _case()
        c["judgment"].update(risks=[{"text": "质量波动"}], assumptions=[{"text": "老板不会跑路", "basis": "无依据"}], changes_if=[])
        cs = codes(c)
        self.assertIn("J05", cs)
        self.assertIn("J06", cs)
        self.assertIn("J08", cs)


class TACH(unittest.TestCase):
    def test_conclusion_vs_ach_leader(self):
        from tests.jib.test_recon_ach import _case as ach_case
        c = ach_case()
        c.update({k: v for k, v in _case().items() if k in ("requirement", "judgment")})
        c["conclusions"] = [{"id": "C1", "text": "该厂已停业。", "hypothesis": "H2", "confidence": "高"}]
        self.assertIn("J07", codes(c))
        c["conclusions"][0]["why_not_leader"] = "现场走访确认已关门"
        self.assertNotIn("J07", codes(c))


if __name__ == "__main__":
    unittest.main()


class TScope(unittest.TestCase):
    def test_later_check_in_stop_list(self):
        c = _case()
        c["judgment"]["risks"].append({"text": "拿不出 RCM 测试报告，大单无法销售", "likelihood": "约 30%", "impact": "高", "indicator": "索要测试报告"})
        c["judgment"]["changes_if"] = ["拿不出电气安全测试报告"]
        self.assertIn("J09", codes(c))
        c["judgment"]["changes_if"] = [{"signal": "拿不出电气安全测试报告", "scope": "后续"}, "收款账户改为个人"]
        self.assertNotIn("J09", codes(c))

    def test_no_false_alarm(self):
        self.assertNotIn("J09", codes(_case()))
