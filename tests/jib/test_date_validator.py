import datetime as dt
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

import _helpers  # noqa: F401
from tools.jib import date_validator as dv

CUT = dt.date(2026, 12, 7)


def types(text, cutoff=CUT):
    return sorted(i.type for i in dv.check_text(text, cutoff))


class TestExtract(unittest.TestCase):
    def test_formats(self):
        raws = [(r.kind, r.start.isoformat()) for r in dv.extract_dates(
            "2026-11-30、2026年3月5日、March 3, 2027、3 May 2025、2025年7月、Q1 2026、2026Q2、"
            "2026年第三季度、H1 2025、2025年下半年、FY2026、FY25、2024-25财年、2023 年")]
        self.assertIn(("day", "2026-11-30"), raws)
        self.assertIn(("day", "2026-03-05"), raws)
        self.assertIn(("day", "2027-03-03"), raws)
        self.assertIn(("day", "2025-05-03"), raws)
        self.assertIn(("month", "2025-07-01"), raws)
        self.assertIn(("quarter", "2026-01-01"), raws)
        self.assertIn(("quarter", "2026-04-01"), raws)
        self.assertIn(("quarter", "2026-07-01"), raws)
        self.assertIn(("half", "2025-01-01"), raws)
        self.assertIn(("half", "2025-07-01"), raws)
        self.assertIn(("fiscal_year", "2025-07-01"), raws)
        self.assertIn(("fiscal_year", "2024-07-01"), raws)
        self.assertIn(("year", "2023-01-01"), raws)

    def test_fy_range(self):
        s, e = dv.fiscal_year_range(2026)
        self.assertEqual((s, e), (dt.date(2025, 7, 1), dt.date(2026, 6, 30)))
        s, e = dv.fiscal_year_range(2026, 10)
        self.assertEqual((s, e), (dt.date(2025, 10, 1), dt.date(2026, 9, 30)))
        self.assertEqual(dv.fiscal_year_range(2026, 1)[0], dt.date(2026, 1, 1))


class TestChecks(unittest.TestCase):
    def test_after_cutoff(self):
        issues = dv.check_text("2027 年 3 月 15 日公司发布了年报。", CUT)
        self.assertEqual([(i.type, i.severity) for i in issues], [("after_cutoff", "warning")])

    def test_forecast_is_info(self):
        issues = dv.check_text("预计到 2030 年市场规模达 100 亿。", CUT)
        self.assertEqual([(i.type, i.severity) for i in issues], [("after_cutoff", "info")])

    def test_before_cutoff_ok(self):
        self.assertEqual(types("截至 2026-11-30，收入 3 亿。"), [])
        self.assertEqual(types("2026 年收入 3 亿。"), [])

    def test_no_cutoff(self):
        self.assertEqual(types("2027 年 3 月 15 日发布。", None), [])

    def test_fiscal_mix(self):
        self.assertEqual(types("FY2026 收入 5 亿澳元，2025 年利润 1 亿澳元。"), ["fiscal_calendar_mix", "fy_undefined"])

    def test_fiscal_defined(self):
        self.assertEqual(types("本文 FY 指澳洲财年（7 月 1 日至次年 6 月 30 日）。FY2026 收入 5 亿，2025 年利润 1 亿。"), [])

    def test_period_mix(self):
        self.assertEqual(types("Q3 收入 2 亿元，高于全年目标的一半。"), ["period_mix"])

    def test_yoy(self):
        self.assertEqual(types("收入同比增长 20%。"), ["yoy_missing_base"])
        self.assertEqual(types("2026 年第三季度收入同比增长 20%。"), [])
        self.assertEqual(types("收入较去年同期同比增长 20%。"), [])
        self.assertEqual(types("Revenue rose 5% YoY."), ["yoy_missing_base"])

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.md")
            with open(p, "w", encoding="utf-8") as fh:
                fh.write("The report was published on March 3, 2027.\n")
            buf = io.StringIO()
            with redirect_stdout(buf):
                dv.main([p, "--cutoff", "2026-12-07", "--list-dates"])
            rep = json.loads(buf.getvalue())
            self.assertEqual(rep["issues"][0]["type"], "after_cutoff")
            self.assertEqual(rep["dates"][0]["start"], "2027-03-03")


if __name__ == "__main__":
    unittest.main()
