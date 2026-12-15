"""Synthetic four-table receipts and adversarial scalar/type substitutions."""
import copy
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from record_report import build, summarize


class LinkIssueTests(unittest.TestCase):
    @staticmethod
    def fixture(private=3, groups=2, unclear=1):
        n = private + groups + unclear
        return dict(
            schema="WX-LOCAL-001/1", version="0.382", channel="命令行", phase="checked", diagnostics=[],
            months=dict(compared=1, equal=1, different=0, lowerMonths=0, lowerRows=0, higherMonths=0,
                        higherRows=0, onlyEvidence=0, onlyEvidenceRows=0, onlyMonthly=0, onlyMonthlyRows=0,
                        explicitZero=0, invalidMonths=0, repeatedMonths=0, dayRows=0, invalidCountRows=0,
                        uncomparable=0, undatedEvidence=0, badMonthRows=0, gaps=0, oppositeDifferences=False),
            rows=dict(monthly=1, people=1, groups=1, evidence=n),
            coverage=dict(privateRows=private, groupRows=groups, unclassified=unclear, privateMatched=0,
                          groupMatched=0, notLinked=n, full=n, text=0, summary=0, media=0,
                          filteredOrBlank=0, missingDateOrSide=0),
            queries=[dict(name=label, state="无样本") for label in ("月报", "跟进", "找人", "来源回查", "群分类")],
            passed=0, source=dict(field="未回读", route="none", followups=0, sameProfile=False, manual=False),
            next="links", windowsInterface="未验证", iphoneRoundTrip="未验证", completeness="未验证",
            linkIssues=[dict(code="missing", count=3), dict(code="groupConflict", count=2),
                        dict(code="unknown", count=1)],
        )

    def test_coverage_copies_only_fixed_counts_and_preserves_zero_voice(self):
        raw = self.fixture()
        raw["coverage"].update(full=1, text=1, summary=1, media=2, filteredOrBlank=1,
                               voiceMarkers=0, voiceTranscripts=0, accidental="synthetic-private",
                               examples=[123], dynamicCount=8)
        report = build(raw)
        self.assertEqual(report["coverage"], dict(
            privateRows=3, groupRows=2, unclassified=1, privateMatched=0, groupMatched=0,
            full=1, text=1, summary=1, media=2, filteredOrBlank=1, voiceMarkers=0, voiceTranscripts=0))
        self.assertEqual(report["searchableRows"], 2)
        raw["coverage"]["media"] = 88
        text = summarize(report)
        for fragment in ("正文 1 行", "通用文本 1 行", "摘要 1 行", "媒体占位 2 行",
                         "过滤或空白 1 行", "语音占位 0 行", "可查转写 0 行"):
            self.assertIn(fragment, text)
        self.assertNotIn("synthetic-private", text + json.dumps(report))

    def test_coverage_conservation_and_safe_types_at_both_boundaries(self):
        raw = self.fixture()
        raw["coverage"].update(full=4, media=2, voiceMarkers=2, voiceTranscripts=1)
        report = build(raw)
        cases = [dict(full=3), dict(text=1), dict(privateMatched=1), dict(groupMatched=1),
                 dict(unclassified=0), dict(voiceMarkers=3), dict(voiceTranscripts=3),
                 dict(voiceTranscripts=-1), dict(voiceMarkers=2.0), dict(voiceTranscripts=True),
                 dict(filteredOrBlank=2**53), dict(groupRows="synthetic-private")]
        for func, doc in ((build, raw), (summarize, report)):
            for change in cases:
                with self.subTest(func=func.__name__, change=change):
                    with self.assertRaises(ValueError) as err:
                        func(dict(doc, coverage=dict(doc["coverage"], **change)))
                    self.assertNotIn("synthetic-private", str(err.exception))
            for missing in ("privateRows", "voiceMarkers", "voiceTranscripts"):
                with self.assertRaises(ValueError):
                    func(dict(doc, coverage={k: v for k, v in doc["coverage"].items() if k != missing}))
        for change in (dict(searchableRows=6), dict(missingDateOrSide=1),
                       dict(coverage=dict(report["coverage"], privateRows=2, groupRows=3))):
            with self.assertRaises(ValueError):
                summarize(dict(report, **change))

    def test_all_codes_render_as_fixed_labels_with_a_priority_action(self):
        cases = [
            ((1, 0, 0), ["personHeaders", "badEntry", "missing", "conflict", "repeated"]),
            ((0, 1, 0), ["groupHeaders", "groupBad", "groupMissing", "groupAmbiguous", "groupConflict"]),
            ((0, 0, 1), ["unknown"]),
        ]
        for counts, codes in cases:
            for code in codes:
                with self.subTest(code=code):
                    raw = self.fixture(*counts)
                    raw["linkIssues"] = [dict(code=code, count=1)]
                    report = build(raw)
                    self.assertEqual(report["linkIssues"], raw["linkIssues"])
                    self.assertIsNot(report["linkIssues"][0], raw["linkIssues"][0])
                    text = summarize(report)
                    self.assertNotIn(code, text)
                    self.assertIn("优先", text)
                    self.assertIn("1 行", text)

    def test_descending_order_ties_and_groups(self):
        raw = self.fixture()
        report = build(raw)
        text = summarize(report)
        for fragment in ("私聊没有对应档案 3 行", "群编号相同，其他共同编号缺失或不一致 2 行",
                         "会话类型不明或冲突 1 行", "批次"):
            self.assertIn(fragment, text)
        raw["linkIssues"][0]["count"] = 2
        raw["linkIssues"].append(dict(code="repeated", count=1))
        self.assertEqual(build(raw)["linkIssues"], raw["linkIssues"])
        self.assertEqual(report["linkIssues"][0]["count"], 3)

    def test_all_linked_and_inconsistent_summary(self):
        raw = self.fixture()
        raw["coverage"].update(privateRows=4, privateMatched=4, groupMatched=2, unclassified=0, notLinked=0)
        raw["linkIssues"] = []
        report = build(raw)
        self.assertEqual(report["linkIssues"], [])
        self.assertNotIn("优先处理", summarize(report))
        with self.assertRaises(ValueError):
            build(dict(raw, linkIssues=[dict(code="missing", count=1)]))
        report = build(self.fixture())
        for changed in [dict(report, state="checked"), dict(report, unlinkedRows=2),
                        dict(report, rows=dict(report["rows"], evidence=1))]:
            with self.assertRaises(ValueError):
                summarize(changed)

    def test_invalid_issue_list_rejected_at_both_boundaries(self):
        raw = self.fixture()
        report = build(raw)
        first, second, last = raw["linkIssues"]
        cases = [None, {}, [], [second, first, last], [first, second], [first, second, last, last],
                 [dict(code="missing", count=2), second, last, dict(code="missing", count=1)],
                 [dict(first, code="groupBad"), dict(second, code="conflict"), last],
                 [first, second, dict(last, code="synthetic-private")],
                 [first, second, dict(last, line=7)], [first, second, dict(last, note="synthetic-private")],
                 [first, second, {}], [first, second, "synthetic-private"]]
        for count in [True, 1.0, 0, -1, 2**53, "1"]:
            cases.append([first, second, dict(last, count=count)])
        for invalid in cases:
            for func, doc in [(build, raw), (summarize, report)]:
                with self.assertRaises(ValueError) as err:
                    func(dict(doc, linkIssues=invalid))
                self.assertNotIn("synthetic-private", str(err.exception))
        for doc in (dict(raw, version="0.367"), {k: v for k, v in raw.items() if k != "linkIssues"}):
            with self.assertRaises(ValueError):
                build(doc)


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
        self.assertEqual(report["linkIssues"], [])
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
        self.assertCountEqual(report["linkIssues"], [dict(code=code, count=1)
                                                     for code in ("missing", "groupMissing", "unknown")])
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
