import unittest

import _helpers  # noqa: F401
from tools.jib import logic_validator as lv


def types(text):
    return sorted(i.type for i in lv.validate_text(text))


class TestLogic(unittest.TestCase):
    def test_causal_without_evidence(self):
        self.assertEqual(types("利率上升导致房价下跌。"), ["causal_without_evidence"])
        self.assertEqual(types("Higher rates lead to lower prices."), ["causal_without_evidence"])

    def test_causal_with_evidence(self):
        self.assertEqual(types("利率上升导致房价下跌[1]。"), [])
        self.assertEqual(types("据央行报告，利率上升导致房价下跌。"), [])
        self.assertEqual(types("Higher rates lead to lower prices (Smith, 2020)."), [])

    def test_evidence_not_borrowed_from_other_paragraph(self):
        self.assertEqual(types("利率上升导致房价下跌。\n\n见报告[1]。"), ["causal_without_evidence"])

    def test_correlation_to_causation(self):
        t = types("冰淇淋销量与溺水人数高度相关，因此冰淇淋导致溺水。")
        self.assertIn("correlation_to_causation", t)

    def test_correlation_then_therefore(self):
        t = types("两者高度相关。因此吸烟是肺病的原因。")
        self.assertIn("correlation_to_causation", t)

    def test_absolute(self):
        self.assertEqual(types("所有投资者都会亏损。"), ["absolute_claim"])
        self.assertEqual(types("This always works."), ["absolute_claim"])
        self.assertEqual(types("并非所有投资者都会亏损。"), [])

    def test_new_number_in_conclusion(self):
        text = "# 分析\n\n留存率为 45%，收入为 3 亿元。\n\n## 结论\n\n留存率 45%，收入可达 5 亿元。\n"
        issues = lv.validate_text(text)
        self.assertEqual([i.type for i in issues], ["new_number_in_conclusion"])
        self.assertIn("5 亿", issues[0].message)

    def test_conclusion_start_phrase(self):
        text = "收入为 3 亿元。\n\n综上，收入增长 12%。\n"
        self.assertEqual(types(text), ["new_number_in_conclusion"])

    def test_no_conclusion(self):
        self.assertEqual(types("收入为 3 亿元。"), [])

    def test_small_ints_and_years_ignored(self):
        text = "正文 2026 年。\n\n## 总结\n\n2026 年有 3 点建议。\n"
        self.assertEqual(types(text), [])


if __name__ == "__main__":
    unittest.main()
