import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

import _helpers  # noqa: F401
from tools.jib import unit_validator as uv


def types(text):
    return sorted(i.type for i in uv.validate_text(text))


class TestCurrency(unittest.TestCase):
    def test_detect(self):
        self.assertEqual(set(uv.currencies_in("A$5 和 US$3 以及 100 元")), {"AUD", "USD", "CNY"})
        self.assertEqual(set(uv.currencies_in("美元元素")), {"USD"})

    def test_mixed_no_fx(self):
        self.assertEqual(types("在澳洲投资 500 万澳元，在中国投资 3000 万人民币。"), ["mixed_currency_no_fx"])

    def test_mixed_with_fx_and_date(self):
        self.assertEqual(types("投资 500 万澳元、3000 万人民币（按 2026-12-01 汇率 1 AUD = 4.7 CNY 折算）。"), [])

    def test_fx_without_timepoint(self):
        self.assertEqual(types("投资 500 万澳元，按 1 AUD = 4.7 CNY 折算约 2350 万人民币。"), ["fx_without_timepoint"])

    def test_bare_dollar(self):
        self.assertEqual(types("门票价格 $25。"), ["ambiguous_dollar"])
        self.assertEqual(types("门票价格 A$25。"), [])
        self.assertEqual(types("金额单位：澳元\n\n门票价格 $25。"), [])
        self.assertEqual(types("All figures in AUD.\n\nTicket $25."), [])

    def test_yen(self):
        self.assertEqual(types("售价 ¥199。"), ["ambiguous_yen"])
        self.assertEqual(types("售价 ¥199（人民币）。"), [])


class TestMagnitude(unittest.TestCase):
    def test_jump(self):
        issues = uv.validate_text("公司收入 3 亿元。\n\n后来公司收入 30 万元。")
        self.assertEqual([i.type for i in issues], ["magnitude_jump"])
        self.assertEqual(issues[0].line, 1)

    def test_no_jump(self):
        self.assertEqual(types("公司收入 3 亿元。\n\n后来公司收入 2.5 亿元。"), [])

    def test_ratio_param(self):
        text = "公司收入 3 亿元。\n\n后来公司收入 3000 万元。"
        self.assertEqual(uv.check_magnitude(text, 1000), [])
        self.assertEqual(len(uv.check_magnitude(text, 10)), 1)


class TestNominalReal(unittest.TestCase):
    def test_nominal(self):
        self.assertEqual(types("2020 年销售额 1 亿元，2025 年增长到 1.5 亿元。"), ["nominal_vs_real"])

    def test_real_ok(self):
        self.assertEqual(types("2020 年销售额 1 亿元，2025 年按不变价计算增长到 1.5 亿元。"), [])

    def test_single_year_ok(self):
        self.assertEqual(types("2025 年销售额增长到 1.5 亿元。"), [])

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.md")
            with open(p, "w", encoding="utf-8") as fh:
                fh.write("价格 $25。\n")
            buf = io.StringIO()
            with redirect_stdout(buf):
                uv.main([p])
            self.assertEqual(json.loads(buf.getvalue())["counts"]["warning"], 1)


if __name__ == "__main__":
    unittest.main()
