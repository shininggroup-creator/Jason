import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

import _helpers  # noqa: F401
from tools.jib import numeric_validator as nv


def types(text, **kw):
    return [i.type for i in nv.validate_text(text, nv.Config(**kw) if kw else None)]


class TestPercentPoint(unittest.TestCase):
    def test_pp_confusion(self):
        issues = nv.validate_text("渗透率从 3% 升到 5%，增长 2%。")
        self.assertEqual([i.type for i in issues], ["percent_vs_point"])
        self.assertIn("2 个百分点", issues[0].suggestion)
        self.assertIn("66.67%", issues[0].suggestion)

    def test_pp_correct(self):
        self.assertEqual(types("渗透率从 3% 升到 5%，增长 2 个百分点。"), [])
        self.assertEqual(types("渗透率从 3% 升到 5%，相对增长 66.7%。"), [])

    def test_pp_wrong_value(self):
        self.assertEqual(types("渗透率从 3% 升到 5%，提高 3 个百分点。"), ["growth_rate_mismatch"])

    def test_english(self):
        self.assertEqual(types("Share rose from 10% to 12%, an increase of 2%."), ["percent_vs_point"])

    def test_bp(self):
        self.assertEqual(types("利率从 3.5% 降至 3.25%，下降 25 个基点。"), [])
        self.assertEqual(types("利率从 3.5% 降至 3.25%，下降 50 个基点。"), ["growth_rate_mismatch"])

    def test_diff_between_percents(self):
        self.assertEqual(types("A 为 5%，B 为 3%，两者相差 2%。"), ["percent_vs_point"])
        self.assertEqual(types("A 为 5%，B 为 3%，两者相差 2 个百分点。"), [])


class TestGrowth(unittest.TestCase):
    def test_growth_mismatch(self):
        issues = nv.validate_text("收入从 2 亿元增长到 3 亿元，增长 40%。")
        self.assertEqual([i.type for i in issues], ["growth_rate_mismatch"])
        self.assertIn("50%", issues[0].suggestion)

    def test_growth_ok(self):
        self.assertEqual(types("收入从 2 亿元增长到 3 亿元，增长 50%。"), [])
        self.assertEqual(types("Revenue rose from $2M to $3M, an increase of 50%."), [])

    def test_tolerance_configurable(self):
        self.assertEqual(types("收入从 2 亿增至 3 亿，增长 52%。"), ["growth_rate_mismatch"])
        self.assertEqual(types("收入从 2 亿增至 3 亿，增长 52%。", tol_pct=3), [])

    def test_difference(self):
        self.assertEqual(types("收入从 2 亿增至 3 亿，增加 1 亿。"), [])
        self.assertEqual(types("收入从 2 亿增至 3 亿，增加 2 亿。"), ["difference_mismatch"])
        self.assertEqual(types("A 为 300，B 为 120，两者相差 200。"), ["difference_mismatch"])

    def test_direction(self):
        self.assertIn("direction_mismatch", types("用户数从 5 万降至 4 万，增长 20%。"))

    def test_arrow(self):
        self.assertEqual(types("毛利率 20% → 25%，增长 5%。"), ["percent_vs_point"])


class TestMultiplier(unittest.TestCase):
    def test_ambiguous(self):
        issues = nv.validate_text("销量增长了 3 倍。")
        self.assertEqual(issues[0].type, "multiplier_ambiguous")
        self.assertEqual(issues[0].severity, "warning")

    def test_ambiguous_with_data(self):
        issues = nv.validate_text("销量从 100 万增至 300 万，增长了 3 倍。")
        self.assertEqual([i.type for i in issues], ["multiplier_ambiguous"])
        self.assertIn("是原来的 3 倍", issues[0].suggestion)

    def test_times_of_vs_rate(self):
        issues = nv.validate_text("今年销量是去年的 3 倍，增长 300%。")
        self.assertEqual([i.type for i in issues], ["multiplier_vs_rate"])
        self.assertIn("200%", issues[0].suggestion)
        self.assertEqual(types("今年销量是去年的 3 倍，增长 200%。"), [])

    def test_ratio_mismatch(self):
        self.assertEqual(types("A 公司收入 600 万，是 B 公司 300 万的 3 倍。"), ["ratio_mismatch"])
        self.assertEqual(types("A 公司收入 900 万，是 B 公司 300 万的 3 倍。"), [])
        self.assertEqual(types("销量从 100 增至 250，是原来的 3 倍。"), ["ratio_mismatch"])

    def test_cn_numeral_and_fanfan(self):
        self.assertEqual(types("利润增长了三倍。"), ["multiplier_ambiguous"])
        self.assertEqual(types("利润翻了一番。"), ["multiplier_normalized"])

    def test_english_fold(self):
        self.assertEqual(types("Revenue grew 3-fold over the decade."), ["multiplier_ambiguous"])
        self.assertEqual(types("Costs are 3 times higher than in 2020."), ["multiplier_ambiguous"])


class TestSums(unittest.TestCase):
    def test_share_over_100(self):
        self.assertEqual(types("线上占 45%，线下占 40%，其他占 25%。"), ["share_sum"])

    def test_share_ok(self):
        self.assertEqual(types("线上占 45%，线下占 40%，其他占 15%。"), [])

    def test_share_under_100_partial_not_flagged(self):
        self.assertEqual(types("线上占 45%，线下占 20%。"), [])

    def test_group_sum(self):
        issues = nv.validate_text("全年共 100 家，其中华东 50 家、华南 30 家、华北 30 家。")
        self.assertEqual([(i.type, i.severity) for i in issues], [("group_sum", "error")])
        self.assertEqual(types("全年共 100 家，其中华东 50 家、华南 30 家、华北 20 家。"), [])

    def test_table_total(self):
        t = "| 地区 | 人数 |\n|---|---|\n| 东 | 10 |\n| 西 | 20 |\n| 合计 | 35 |\n"
        self.assertEqual(types(t), ["group_sum"])
        self.assertEqual(types(t.replace("35", "30")), [])

    def test_table_share(self):
        t = "| 渠道 | 占比 |\n|---|---|\n| 线上 | 50% |\n| 线下 | 40% |\n"
        self.assertEqual(types(t), ["share_sum"])
        self.assertEqual(types(t.replace("40%", "50%")), [])

    def test_table_independent_ratios_skipped(self):
        t = "| 类型 | 占比 |\n|---|---|\n| read | 0.7% |\n| write | 1.2% |\n"
        self.assertEqual(types(t), [])


class TestComparison(unittest.TestCase):
    def test_wrong_gt(self):
        self.assertEqual(types("A 公司收入 300 万，高于 B 公司的 2 亿。"), ["comparison_error"])

    def test_wrong_lt(self):
        self.assertEqual(types("A 的毛利率 20% 低于 B 的 15%。"), ["comparison_error"])

    def test_correct(self):
        self.assertEqual(types("2026 年收入 5 亿，高于 2024 年的 3 亿。"), [])
        self.assertEqual(types("Revenue of 5 million is higher than 3 million."), [])

    def test_bi(self):
        self.assertEqual(types("A 的 30 万比 B 的 50 万多。"), ["comparison_error"])
        self.assertEqual(types("A 的 60 万比 B 的 50 万多。"), [])


class TestCLI(unittest.TestCase):
    def test_cli_json(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.md")
            with open(p, "w", encoding="utf-8") as fh:
                fh.write("# t\n\n```\n从 3% 升到 5%，增长 2%\n```\n\n渗透率从 3% 升到 5%，增长 2%。\n")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = nv.main([p, "--normalize", "--fail-on-error"])
            rep = json.loads(buf.getvalue())
            self.assertEqual(rc, 1)
            self.assertEqual(len(rep["issues"]), 1)  # code block ignored
            self.assertEqual(rep["issues"][0]["line"], 7)
            for k in ("line", "type", "text", "suggestion"):
                self.assertIn(k, rep["issues"][0])
            self.assertTrue(rep["quantities"])


if __name__ == "__main__":
    unittest.main()
