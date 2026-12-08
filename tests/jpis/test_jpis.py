"""JPIS 测试：全部使用虚构数据。"""
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from jpis import config, db, growth, listings as L, privacy, report, scheduler as S, sources
from jpis.adapters import base, files
from jpis.adapters.base import Adapter, RateLimiter, run_adapter, write_series


def mem():
    c = db.connect(":memory:")
    sources.seed(c)
    return c


def cfg(**kw):
    d = tempfile.mkdtemp(prefix="jpis-test-")
    return config.Config(private_dir=Path(d), **kw)


def rec(addr, guide="$1,000,000 - $1,100,000", **kw):
    return {"address": addr, "guide_text": guide, "suburb": "Testville", **kw}


class TestSchemaAndPrivacy(unittest.TestCase):
    def test_all_tables_exist(self):
        c = mem()
        names = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for t in db.TABLES:
            self.assertIn(t, names)

    def test_refuses_tracked_repo_path(self):
        with self.assertRaises(privacy.PrivacyError):
            privacy.ensure_private_path(config.REPO_ROOT / "docs" / "leak.sqlite")

    def test_private_dir_is_ignored(self):
        privacy.ensure_private_path(config.REPO_ROOT / "private" / "jpis" / "x.sqlite")

    def test_default_db_under_private(self):
        self.assertIn("private", str(config.Config().db_path))

    def test_predictions_immutable(self):
        c = mem()
        c.execute("INSERT INTO predictions(made_at,subject,metric,horizon,predicted_point) VALUES('2026-12-08','X','cagr','5y',4.5)")
        with self.assertRaises(sqlite3.DatabaseError):
            c.execute("UPDATE predictions SET predicted_point=9")
        with self.assertRaises(sqlite3.DatabaseError):
            c.execute("DELETE FROM predictions")
        c.execute("UPDATE predictions SET actual=3.9, settled_at='2031-12-08'")  # 结算允许

    def test_unregistered_source_rejected(self):
        c = mem()
        with self.assertRaises(KeyError):
            sources.get(c, "nope")


class TestListings(unittest.TestCase):
    def test_cross_platform_merge(self):
        c = mem()
        self.assertEqual(L.observe(c, rec("12 Smith Street, Testville VIC 3999", url="a/1"), platform="agencyA", source_id="agency_pages", day="2026-12-01"), ["new"])
        ev = L.observe(c, rec("12 Smith St Testville", url="b/9"), platform="agencyB", source_id="agency_pages", day="2026-12-01")
        self.assertEqual(ev, ["cross_platform_merge"])
        self.assertEqual(c.execute("SELECT COUNT(*) FROM properties").fetchone()[0], 1)
        self.assertEqual(c.execute("SELECT COUNT(*) FROM listings").fetchone()[0], 2)
        self.assertEqual(len(L.active_properties(c)), 1)
        self.assertEqual(sorted(L.active_properties(c)[0]["platforms"]), ["agencyA", "agencyB"])

    def test_price_drop_and_rise(self):
        c = mem()
        L.observe(c, rec("1 A St"), platform="p", source_id="agency_pages", day="2026-12-01")
        self.assertEqual(L.observe(c, rec("1 A St"), platform="p", source_id="agency_pages", day="2026-12-02"), [])
        self.assertIn("price_drop", L.observe(c, rec("1 A St", "$950,000 - $1,040,000"), platform="p", source_id="agency_pages", day="2026-12-03"))
        self.assertIn("price_rise", L.observe(c, rec("1 A St", "$1.1m"), platform="p", source_id="agency_pages", day="2026-12-04"))

    def test_passed_in_and_sold(self):
        c = mem()
        L.observe(c, rec("2 B St", status="auction"), platform="p", source_id="agency_pages", day="2026-12-01")
        self.assertIn("passed_in", L.observe(c, rec("2 B St", status="passed in"), platform="p", source_id="agency_pages", day="2026-12-05"))
        self.assertIn("sold", L.observe(c, rec("2 B St", status="sold", sold_price=1_020_000), platform="p", source_id="agency_pages", day="2026-12-09"))
        self.assertEqual(c.execute("SELECT price FROM sold_properties").fetchone()[0], 1_020_000)

    def test_missing_is_not_sold(self):
        c = mem()
        L.observe(c, rec("3 C St", url="u3"), platform="p", source_id="agency_pages", day="2026-12-01")
        L.close_run(c, platform="p", seen_keys=set(), day="2026-12-02", source_id="agency_pages", complete=True)
        L.close_run(c, platform="p", seen_keys=set(), day="2026-12-20", source_id="agency_pages", complete=True)
        st = c.execute("SELECT status FROM listings").fetchone()[0]
        self.assertEqual(st, "withdrawn_or_unknown")
        self.assertEqual(c.execute("SELECT COUNT(*) FROM sold_properties").fetchone()[0], 0)
        self.assertEqual(L.observe(c, rec("3 C St", url="u3"), platform="p", source_id="agency_pages", day="2027-01-10"), ["relisted"])

    def test_incomplete_scan_makes_no_inference(self):
        c = mem()
        L.observe(c, rec("4 D St"), platform="p", source_id="agency_pages", day="2026-12-01")
        out = L.close_run(c, platform="p", seen_keys=set(), day="2026-12-02", source_id="agency_pages", complete=False)
        self.assertTrue(out["skipped"])
        self.assertIsNone(c.execute("SELECT missing_since FROM listings").fetchone()[0])

    def test_relisted_after_sale(self):
        c = mem()
        c.execute("INSERT INTO sold_properties(property_id,address,sold_date,price,source_id,collected_at) VALUES(?,?,?,?,?,?)",
                  (L.property_id("5 E St"), "5 E St", "2025-03-01", 900000, "manual_import", "x"))
        self.assertEqual(L.observe(c, rec("5 E St"), platform="p", source_id="agency_pages", day="2026-12-01"), ["relisted"])

    def test_stale_uses_agency_listed_date(self):
        c = mem()
        L.observe(c, rec("6 F St", listed="2026-09-15"), platform="p", source_id="agency_pages", day="2026-12-08")
        self.assertEqual(len(L.stale(c, "2026-12-08", 60)), 1)

    def test_budget_bands(self):
        self.assertEqual(L.budget_band(1e6, 1.1e6, cfg()), "unknown")
        k = cfg(budget_price=1_100_000, budget_all_in=1_100_000)
        self.assertEqual(L.budget_band(1e6, 1.1e6, k), "in")
        self.assertEqual(L.budget_band(1.12e6, 1.2e6, k), "stretch")
        self.assertEqual(L.budget_band(1.3e6, 1.4e6, k), "over")
        self.assertEqual(L.budget_band(1e6, 1.1e6, k, "all_in"), "stretch")  # 含税费口径更紧

    def test_import_listings_rejects_bad_rows(self):
        c = mem()
        d = tempfile.mkdtemp()
        f = Path(d) / "l.csv"
        f.write_text("address,guide_text,land_sqm\n7 G St,$900k,600\n,$1m,500\n8 H St,$1m,abc\n", encoding="utf-8")
        s = files.import_listings(c, f, platform="p", source_id="agency_pages", day="2026-12-01", complete=True)
        self.assertEqual(s["rows"], 1)
        self.assertEqual(len(s["rejected"]), 2)
        self.assertTrue(s["close"]["skipped"])  # 有坏行 → 视为不完整扫描，不推断消失


class TestGrowth(unittest.TestCase):
    def setUp(self):
        self.c = mem()
        vals = {"2000": 100, "2001": 110, "2002": 99, "2003": 105, "2004": 121, "2005": 120}
        for p, v in vals.items():
            write_series(self.c, "historical_prices", {"region": "Testville", "dwelling_type": "house", "series_type": "median", "freq": "Y"},
                         p, v, source_id="manual_import", extra={"n_sales": 50})
        for i, y in enumerate(range(2000, 2006)):
            for q in range(1, 5):
                write_series(self.c, "economic_indicators", {"indicator": "cpi", "region": "Melbourne", "freq": "Q"},
                             f"{y}-Q{q}", 100 * 1.02 ** i, source_id="abs_cpi")

    def test_returns_drawdown_inflation(self):
        a = growth.analyze(self.c, "Testville", freq="Y", benchmark=None)
        self.assertEqual(a["returns"][3]["total_pct"], round((120 / 99 - 1) * 100, 1))
        self.assertEqual(a["max_drawdown_pct"], -10.0)
        self.assertEqual(a["drawdowns"][0]["recovered"], "2004")
        self.assertAlmostEqual(a["returns"][5]["real_cagr_pct"], round(((1.2 / 1.02 ** 5) ** 0.2 - 1) * 100, 2), places=2)
        self.assertIsNone(a["returns"][30])
        self.assertIn("note", a["coverage"])

    def test_insufficient_data(self):
        self.assertIn("error", growth.analyze(self.c, "Nowhere", freq="Y"))

    def test_revision_creates_version(self):
        k = {"region": "Testville", "dwelling_type": "house", "series_type": "median", "freq": "Y"}
        self.assertEqual(write_series(self.c, "historical_prices", k, "2005", 120, source_id="manual_import"), "unchanged")
        self.assertEqual(write_series(self.c, "historical_prices", k, "2005", 123, source_id="manual_import"), "revised")
        self.assertEqual(growth.get_series(self.c, "Testville", "house", "median", "Y")["2005"], 123)
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM historical_prices WHERE period='2005'").fetchone()[0], 2)

    def test_import_rejects_mixed_types(self):
        d = tempfile.mkdtemp()
        f = Path(d) / "h.csv"
        f.write_text("region,dwelling_type,series_type,freq,period,value\nX,house,median,Y,2020,1\nX,mixed,median,Y,2021,1\n"
                     "X,house,median,Y,20x1,1\nX,house,median,Y,2022,-5\n", encoding="utf-8")
        s = files.import_historical(self.c, f, "manual_import")
        self.assertEqual(s["inserted"], 1)
        self.assertEqual(len(s["rejected"]), 3)

    def test_cycle_window_requires_start(self):
        self.assertIsNone(growth.cycle_performance({"2008-Q3": 1, "2009-Q2": 2})["GFC 2008-09"])
        self.assertEqual(growth.cycle_performance({"2008-Q1": 100, "2009-Q2": 95})["GFC 2008-09"], -5.0)


class Boom(Adapter):
    source_id = "abs_cpi"
    max_retries = 1
    calls = 0

    def fetch(self):
        Boom.calls += 1
        raise ConnectionError("network down")


class Good(Adapter):
    source_id = "rba_f11"

    def fetch(self):
        return [{"period": "2026-11", "value": 4.83}]

    def store(self, c, rows):
        return sum(write_series(c, "economic_indicators", {"indicator": "cash_rate", "region": "AU", "freq": "M"},
                                r["period"], r["value"], source_id=self.source_id) != "unchanged" for r in rows)


class Blocked(Good):
    source_id = "rea"


class TestAdapters(unittest.TestCase):
    def test_failure_isolated_and_retried(self):
        c = mem()
        Boom.calls = 0
        r1 = run_adapter(c, Boom(), sleep=lambda s: None)
        r2 = run_adapter(c, Good(), sleep=lambda s: None)
        self.assertEqual((r1.status, r2.status, r2.records), ("failed", "ok", 1))
        self.assertEqual(Boom.calls, 2)
        self.assertIsNotNone(c.execute("SELECT last_failure FROM source_registry WHERE source_id='abs_cpi'").fetchone()[0])
        self.assertEqual(c.execute("SELECT COUNT(*) FROM job_runs WHERE status='failed'").fetchone()[0], 1)

    def test_blocked_source_never_fetched(self):
        self.assertEqual(run_adapter(mem(), Blocked()).status, "skipped")

    def test_rate_limiter(self):
        t = [0.0]
        slept = []
        rl = RateLimiter(2.0, clock=lambda: t[0], sleep=lambda s: (slept.append(s), t.__setitem__(0, t[0] + s)))
        rl.wait(); t[0] += 0.5; rl.wait()
        self.assertEqual(slept, [1.5])


def utc(*a):
    return datetime(*a, tzinfo=timezone.utc)


class TestScheduler(unittest.TestCase):
    J = S.JOBS[2]  # daily_report 08:00

    def test_dst_offsets(self):
        # 2026-04-05 夏令时结束（AEDT→AEST），2026-10-04 开始
        self.assertEqual(S.next_run(self.J, utc(2026, 4, 1, 0, 0)).astimezone(timezone.utc), utc(2026, 4, 1, 21, 0))  # AEDT 前一天 21:00Z
        self.assertEqual(S.next_run(self.J, utc(2026, 4, 6, 0, 0)).astimezone(timezone.utc), utc(2026, 4, 6, 22, 0))  # AEST 22:00Z
        self.assertEqual(S.next_run(self.J, utc(2026, 10, 3, 23, 0)).astimezone(timezone.utc), utc(2026, 10, 4, 21, 0))  # 当天切换到 AEDT

    def test_run_key_due_by_local_time(self):
        self.assertIsNone(S.run_key(self.J, utc(2026, 12, 7, 20, 59)))   # 墨尔本 07:59
        self.assertEqual(S.run_key(self.J, utc(2026, 12, 7, 21, 0)), "daily_report:2026-12-08")

    def test_weekly_and_monthly(self):
        self.assertIsNone(S.run_key(S.JOBS[3], utc(2026, 12, 7, 22, 0)))           # 周二不跑周报
        self.assertIsNotNone(S.run_key(S.JOBS[3], utc(2026, 12, 12, 22, 0)))       # 墨尔本周日 09:00
        self.assertIsNotNone(S.run_key(S.JOBS[4], utc(2026, 11, 30, 20, 0)))       # 墨尔本 12-01 07:00

    def test_duplicate_guard_and_resume(self):
        c = mem()
        now = utc(2026, 12, 7, 21, 5)
        rid = S.claim(c, "daily_report", "daily_report:2026-12-08", now)
        self.assertIsNotNone(rid)
        self.assertIsNone(S.claim(c, "daily_report", "daily_report:2026-12-08", now))          # 正在运行 → 拒绝
        S.finish(c, rid, "failed", error="boom")
        rid2 = S.claim(c, "daily_report", "daily_report:2026-12-08", now)                       # 失败 → 允许重跑
        self.assertIsNotNone(rid2)
        S.finish(c, rid2, "ok")
        self.assertIsNone(S.claim(c, "daily_report", "daily_report:2026-12-08", now))          # 已成功 → 不再跑

    def test_stale_running_taken_over(self):
        c = mem()
        S.claim(c, "collect", "collect:2026-12-08", utc(2026, 12, 7, 20, 0))
        self.assertIsNotNone(S.claim(c, "collect", "collect:2026-12-08", utc(2026, 12, 7, 23, 0)))
        self.assertEqual(c.execute("SELECT status FROM job_runs WHERE run_id=1").fetchone()[0], "abandoned")

    def test_tick_runs_due_jobs_once_and_isolates_failures(self):
        from jpis import pipeline
        c, k = mem(), cfg()
        now = utc(2026, 12, 7, 21, 10)  # 墨尔本 08:10
        calls = []
        out = pipeline.tick(c, k, now, collect_fn=lambda c: calls.append(1) or {"a": ("ok", 3, None), "b": ("failed", 0, "x")},
                            report_fn=lambda c, k, d: (_ for _ in ()).throw(RuntimeError("disk")))
        self.assertTrue(str(out["daily_report"]).startswith("failed"))
        self.assertEqual(out["weekly_report"], "not_due")
        out2 = pipeline.tick(c, k, now, collect_fn=lambda c: calls.append(1) or {}, report_fn=lambda c, k, d: "ok-path")
        self.assertEqual(out2["collect"], "already_done_or_running")   # 部分成功的采集不重跑
        self.assertEqual(out2["daily_report"], "ok-path")              # 失败的日报被重跑
        self.assertEqual(len(calls), 1)


class TestReport(unittest.TestCase):
    def test_no_listings_says_so(self):
        txt = report.daily(mem(), cfg(), "2026-12-08")
        self.assertIn("今天没有符合条件、值得关注的房源", txt)
        self.assertIn("预算未在私密配置中设置", txt)

    def test_veto_excluded_from_top(self):
        c = mem()
        L.observe(c, rec("9 V St"), platform="p", source_id="agency_pages", day="2026-12-08")
        c.execute("INSERT INTO property_risks(property_id,risk_type,severity,source_id,collected_at) VALUES(?,?,?,?,?)",
                  (L.property_id("9 V St"), "flood", "veto", "manual_import", "x"))
        self.assertEqual(report.top_properties(c, cfg(budget_price=2e6)), [])

    def test_report_written_to_private_dir(self):
        k = cfg()
        p = report.write_daily(mem(), k, "2026-12-08")
        self.assertTrue(str(p).startswith(str(k.private_dir)))


if __name__ == "__main__":
    unittest.main()
