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


class ReviewP1(unittest.TestCase):
    """JIB-RECON-CODE-REVIEW-001：J09 结构化校验、J10 字符串信号范围。"""

    def _c(self, risks, signals):
        c = _case()
        c["judgment"].update(risks=risks, changes_if=signals)
        return c

    def test_p1_1_structured_link_to_future_item_without_text_overlap(self):
        r = [{"id": "R9", "text": "认证文件不齐", "scope": "后续", "likelihood": "约 30%", "impact": "高", "indicator": "索要"}]
        c = self._c(r, [{"signal": "供应商迟迟不回邮件", "links": ["R9"]}])
        self.assertIn("J09", [x["code"] for x in J.check(c, "轻量")])

    def test_p1_1_explicit_this_decision_scope_beats_text_similarity(self):
        r = [{"id": "R9", "text": "大单前测试报告不齐", "scope": "后续", "likelihood": "约 30%", "impact": "高", "indicator": "索要测试报告"}]
        c = self._c(r, [{"signal": "样品到货后测试报告与型号不符", "scope": "本次"}])
        self.assertNotIn("J09", [x["code"] for x in J.check(c, "轻量")])

    def test_p1_1_decision_id_mismatch_is_future(self):
        c = self._c([{"id": "R9", "text": "认证", "decision": "D2", "likelihood": "低", "impact": "高", "indicator": "x"}],
                    [{"signal": "没拿到认证", "links": ["R9"]}])
        c["judgment"]["decision_id"] = "D1"
        self.assertIn("J09", [x["code"] for x in J.check(c, "轻量")])

    def test_p1_1_future_wording_in_string_signal(self):
        c = self._c([], ["明年大单前拿不到 RCM 证书"])
        self.assertIn("J09", [x["code"] for x in J.check(c, "轻量")])

    def test_p1_2_string_future_signals_not_counted_in_j10(self):
        c = self._c([], ["收款账户改为个人", "要求改银行转账", "明年大单前查 RCM", "以后签长约前查市政许可"])
        self.assertNotIn("J10", [x["code"] for x in J.check(c, "轻量")])

    def test_p1_2_linked_future_dict_not_counted_in_j10(self):
        r = [{"id": "R9", "text": "认证", "scope": "后续"}]
        c = self._c(r, ["收款账户改为个人", "要求改银行转账", {"signal": "没拿到认证", "links": ["R9"]}])
        self.assertNotIn("J10", [x["code"] for x in J.check(c, "轻量")])


class Review2Conflict(unittest.TestCase):
    """第二轮复审：结构化范围标记互相矛盾时必须报告，不得静默选一方。"""

    def _c(self, risks, signals, decision_id="D1"):
        c = _case()
        c["judgment"].update(risks=risks, changes_if=signals, decision_id=decision_id)
        return c

    def codes(self, c):
        return [x["code"] for x in J.check(c, "轻量")]

    def test_scope_this_vs_decision_mismatch(self):
        cs = self.codes(self._c([], [{"signal": "收款账户改为个人", "scope": "本次", "decision": "D2"}]))
        self.assertIn("J11", cs)
        self.assertNotIn("J09", cs)

    def test_scope_this_vs_future_link(self):
        r = [{"id": "R9", "text": "认证", "scope": "后续"}]
        self.assertIn("J11", self.codes(self._c(r, [{"signal": "没拿到认证", "scope": "本次", "links": ["R9"]}])))

    def test_scope_future_vs_decision_match(self):
        self.assertIn("J11", self.codes(self._c([], [{"signal": "对方失联", "scope": "后续", "decision": "D1"}])))

    def test_links_disagree(self):
        r = [{"id": "R1", "text": "账户", "scope": "本次"}, {"id": "R2", "text": "认证", "scope": "后续"}]
        self.assertIn("J11", self.codes(self._c(r, [{"signal": "x", "links": ["R1", "R2"]}])))

    def test_consistent_marks_no_conflict(self):
        r = [{"id": "R9", "text": "认证", "scope": "后续"}]
        cs = self.codes(self._c(r, [{"signal": "没拿到认证", "scope": "后续", "decision": "D2", "links": ["R9"]}]))
        self.assertNotIn("J11", cs)
        self.assertNotIn("J09", cs)

    def test_conflicting_signal_counted_conservatively_in_j10(self):
        sig = [{"signal": "a", "scope": "本次", "decision": "D2"}, "收款账户改为个人", "要求改银行转账"]
        self.assertIn("J10", self.codes(self._c([], sig)))
