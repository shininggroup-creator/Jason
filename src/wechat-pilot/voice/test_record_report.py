"""Synthetic four-table receipts and adversarial scalar/type substitutions."""
import copy
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from record_report import build, summarize


@unittest.skipUnless(shutil.which("node"), "Node.js required for the local receipt engine")
class RecordReportTests(unittest.TestCase):
    def setUp(self):
        from check_copy import read_queries
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.reader = read_queries
        self.data = {
            "monthly": "月份,数量\n2024-02,4",
            "relations-v2": "conv_id,person_id,称呼\nC1,P1,示例甲\nC2,P2,示例乙",
            "群分类清单": "conv_id,群名\nG1,合成群",
            "evidence": ("conv_id,person_id,时间,is_me,chat_type,原文,msg_id\n"
                         "C1,P1,2024-02-01,1,private,单号 S1 报价多少？运费多少？,M1\n"
                         "C1,P1,2024-02-02,0,private,单号 S1 报价 AUD 20,M2\n"
                         "C2,P2,2024-02-03,0,private,单号 S1 运费 AUD 60,M3\n"
                         "G1,,2024-02-04,1,group,群样例,M4"),
        }
        self.receipt = self.run_local()

    def run_local(self):
        for name, body in self.data.items():
            (self.root / f"老C-{name}.csv").write_text(body, encoding="utf-8-sig")
        return self.reader(self.root)

    def test_original_no_voice_and_fixed_summary_only(self):
        self.assertNotIn("voiceMarkers", self.receipt["coverage"])
        self.receipt.update(exitCode=0, accidental="synthetic-private")
        report = build(self.receipt)
        self.assertEqual((report["state"], report["exitCode"], report["passed"]), ("checked", 0, 5))
        self.assertEqual(report["searchableRows"], 4)
        text = summarize(report)
        for word in ("5/5", "私聊", "群聊", "类型", "下一步", "Windows", "iPhone"):
            self.assertIn(word, text)
        for value in ("synthetic-private", "示例甲", "2024", "P1", "报价", str(self.root)):
            self.assertNotIn(value, text + json.dumps(report, ensure_ascii=False))

    def test_five_passes_with_unlinked_rows_and_month_difference(self):
        self.data["evidence"] += ("\nC3,P3,2024-02-03,1,private,样本,M5"
                                  "\nG2,,2024-02-04,0,group,样本,M6"
                                  "\nU,,2024-02-05,0,unknown,样本,M7")
        report = build(self.run_local())
        self.assertEqual((report["state"], report["passed"], report["exitCode"]), ("review", 5, 3))
        self.assertEqual([report[k] for k in ("privateUnlinked", "groupUnlinked", "unclassified",
                                                "unlinkedRows", "differentMonths")], [1, 1, 1, 3, 1])

    def test_valid_pending_routes_missing_dates_and_no_content(self):
        for section, update in [
            ("source", {"route": "manual", "manual": True}),
            ("coverage", {"missingDateOrSide": 1}),
            ("months", {"gaps": 1}),
        ]:
            raw = copy.deepcopy(self.receipt)
            raw[section].update(update)
            self.assertEqual(build(raw)["state"], "review")
        self.data["evidence"] = "conv_id,摘要\nC1,摘要样例"
        report = build(self.run_local())
        self.assertEqual((report["searchableRows"], report["state"]), (0, "review"))
        self.assertTrue(report["columnIssues"])
        self.assertTrue(report["otherMonthIssues"])

    def test_untrusted_summary_strings_never_rendered(self):
        for name, value in [("queries", ["synthetic-private"] * 5), ("route", "synthetic-private"),
                            ("unlinkedRows", "synthetic-private"), ("otherMonthIssues", "synthetic-private")]:
            report = build(self.receipt)
            report[name] = value
            with self.assertRaises(ValueError):
                summarize(report)

    def test_generic_excerpt_is_not_verified_original_text(self):
        self.data["evidence"] = self.data["evidence"].replace("原文", "文本")
        raw = self.run_local()
        self.assertEqual((raw["passed"], raw["source"]["field"]), (5, "通用文本列"))
        report = build(raw)
        self.assertEqual((report["state"], report["exitCode"]), ("review", 3))
        self.assertIn("摘录", summarize(report))

    def test_rejects_malformed_inconsistent_or_sensitive_fields(self):
        for section, update in [
            ("coverage", dict(privateRows=0, privateMatched=0, groupRows=4, groupMatched=4)),
            ("coverage", dict(privateRows=4, privateMatched=4, groupRows=0, groupMatched=0)),
            ("months", dict(compared=0, equal=0)),
        ]:
            raw = copy.deepcopy(self.receipt)
            raw[section].update(update)
            with self.assertRaises(ValueError):
                build(raw)
        for section, key, value in [
            (None, "passed", 5.0), (None, "phase", "failed"), (None, "version", "bad"),
            (None, "diagnostics", [False]), (None, "exitCode", 3),
            (None, "next", "synthetic-private"), ("source", "followups", -1),
            ("source", "field", "未回读"),
            ("coverage", "groupRows", -1), ("coverage", "full", True),
            ("coverage", "notLinked", 1), ("coverage", "privateMatched", 10),
            ("coverage", "missingDateOrSide", 9), ("coverage", "voiceMarkers", 1),
            ("rows", "monthly", 2**53), ("rows", "evidence", 8),
            ("source", "route", "synthetic-private"), ("source", "sameProfile", 1),
            ("months", "different", 2), ("months", "oppositeDifferences", 0),
            ("months", "invalidCountRows", -1), ("queries", 0, dict(name="月报", state="synthetic-private")),
        ]:
            raw = copy.deepcopy(self.receipt)
            (raw if section is None else raw[section])[key] = value
            with self.subTest(section=section, key=key):
                with self.assertRaises(ValueError) as err:
                    build(raw)
                self.assertNotIn("synthetic-private", str(err.exception))
        for invalid in [None, [], {}, {"schema": "synthetic-private"}]:
            with self.assertRaises(ValueError):
                build(invalid)


if __name__ == "__main__":
    unittest.main()
