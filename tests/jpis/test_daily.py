import tempfile, unittest
from pathlib import Path
from jpis import daily, db


class TestDaily(unittest.TestCase):
    def test_steps_isolate_failures(self):
        s = daily.Steps()
        self.assertEqual(s.run("ok", lambda: {"n": 1}), {"n": 1})
        self.assertIsNone(s.run("bad", lambda: 1 / 0))
        self.assertEqual([x["step"] for x in s.failed], ["bad"])
        self.assertIn("ZeroDivisionError", s.failed[0]["error"])

    def test_fetch_sois_host_allowlist(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td); c = db.connect(d / "x.sqlite")
            (d / "discover-keep-2026-12-08.tsv").write_text("address\tsoi_url\n1 A St, B\thttps://evil.example.com/a.pdf\n2 C St, D\thttps://images.listonce.com.au/x.pdf\n", encoding="utf-8")
            r = daily.fetch_sois(c, d, "2026-12-08", fetch=lambda u: b"not a pdf")
            self.assertEqual(r["downloaded"], 0)
            self.assertEqual(len(r["failed"]), 2)
            self.assertIn("域名不在允许列表", r["failed"][0])

    def test_coverage_lines_failed_collect(self):
        s = daily.Steps(); s.run("collect", lambda: 1 / 0)
        txt = "\n".join(daily.coverage_lines(None, s, {"超预算": 3}, 5, 114))
        self.assertIn("采集失败", txt); self.assertIn("0/1", txt); self.assertIn("超预算 3", txt)
