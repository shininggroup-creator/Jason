"""Unified card schema: old/new formats, SK vs SK-JHS ids, unknown fields, guarded promote()."""
import io
import os
import unittest
from contextlib import redirect_stdout

from _core_fixtures import EXPORT
from cards_fixture import V1_GOOD, V1_TITLE, V2_GOOD
from tools.jib.core import card_schema as cs


class TestIds(unittest.TestCase):
    def test_two_series_kept_apart(self):
        ids = cs.extract_ids("见 SK-045、SK-JHS-012、sk_7、SK－JHS 3、SK-JHS-0012 与 XSK-9")
        self.assertEqual([i[2] for i in ids], ["SK-045", "SK-JHS-012", "SK-007", "SK-JHS-003", "SK-JHS-012"])
        self.assertEqual(cs.split_id("SK-JHS-012"), ("SK-JHS", 12))
        self.assertEqual(cs.split_id("SK-012"), ("SK", 12))
        self.assertIsNone(cs.parse_skill_id("没有编号"))


class TestParse(unittest.TestCase):
    def test_new_format_fields(self):
        c = cs.parse_card(V2_GOOD)
        self.assertEqual(c["format"], "new")
        self.assertEqual((c["skill_id"], c["name_zh"], c["name_en"]), ("SK-201", "示例成本测算", "Sample Cost Estimation"))
        self.assertEqual(c["domain"], "S12 商业测算")
        self.assertEqual(c["evidence_grade"], "B")
        self.assertEqual(c["review_status"], "Claude 已审")
        self.assertEqual(c["version"], "v2.0")
        self.assertEqual(c["sources"], ["https://example.org/cost-accounting"])
        self.assertEqual(c["related"], ["SK-045", "SK-020"])
        self.assertEqual(c["applicability"], "短期、产能未饱和。")
        self.assertEqual(c["failure_conditions"], "规模效应明显时线性假设失效。")
        for f in ("source_check_status", "test_status", "review_date", "common_misuse"):
            self.assertEqual(c[f], "unknown", f)
        self.assertEqual(set(cs.FIELDS) - set(c), set())

    def test_old_format_fields(self):
        c = cs.parse_card(V1_GOOD, V1_TITLE)
        self.assertEqual(c["format"], "old")
        self.assertEqual((c["skill_id"], c["name_zh"], c["name_en"]), ("SK-090", "示例旧卡", "Sample Legacy Card"))
        self.assertEqual(c["source_check_status"], "已核对")
        self.assertEqual(c["credibility"], "中")
        self.assertEqual(c["evidence_grade"], "unknown")  # 可信度 is never converted into a grade
        self.assertEqual(c["common_misuse"], "忘记第二步。")
        self.assertEqual(c["failure_conditions"], "仅用于测试。")
        self.assertEqual(c["related"], ["SK-001"])
        self.assertEqual(c["review_status"], "unknown")

    def test_old_format_title_inside_body(self):
        c = cs.parse_card(V1_TITLE + "\n" + V1_GOOD)
        self.assertEqual((c["format"], c["skill_id"]), ("old", "SK-090"))

    def test_old_format_without_title_warns(self):
        c = cs.parse_card(V1_GOOD)
        self.assertEqual(c["format"], "old")
        self.assertIn("title_missing", c["parse_warnings"])
        self.assertIn("skill_id_missing", c["parse_warnings"])

    def test_jhs_card(self):
        with open(os.path.join(EXPORT, "knowledge_bases", "KB_FORMAL_FAKE", "card_jhs_001.md"), encoding="utf-8") as fh:
            text = fh.read().split("---", 2)[2]
        c = cs.parse_card(text)
        self.assertEqual((c["skill_id"], c["id_series"], c["evidence_grade"]), ("SK-JHS-001", "SK-JHS", "C"))
        self.assertEqual(c["related"], ["SK-JHS-002"])

    def test_missing_grade_stays_unknown(self):
        text = V2_GOOD.replace("证据等级：B｜", "")
        self.assertEqual(cs.parse_card(text)["evidence_grade"], "unknown")
        text2 = V2_GOOD.replace("【原始来源】\nhttps://example.org/cost-accounting\n", "")
        self.assertEqual(cs.parse_card(text2)["sources"], "unknown")

    def test_explicit_status_fields_copied_verbatim(self):
        text = V2_GOOD.replace("版本：v2.0", "版本：v2.1｜原文核对：已核对 3/5｜测试：未测试｜审核日期：2026-12-01")
        c = cs.parse_card(text)
        self.assertEqual((c["source_check_status"], c["test_status"], c["review_date"], c["version"]),
                         ("已核对 3/5", "未测试", "2026-12-01", "v2.1"))

    def test_not_a_card(self):
        c = cs.parse_card("普通资料笔记，没有卡片结构。")
        self.assertEqual(c["format"], "unknown")
        self.assertFalse(cs.is_card(c))
        self.assertIn("not_a_skill_card", c["parse_warnings"])

    def test_broken_line2_warns(self):
        text = V2_GOOD.replace("领域：S12 商业测算｜证据等级：B｜审核：Claude 已审｜版本：v2.0", "没有字段的第二行")
        c = cs.parse_card(text)
        self.assertIn("line2_unparsed", c["parse_warnings"])
        self.assertEqual(c["evidence_grade"], "unknown")

    def test_cli(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as fh:
            fh.write(V2_GOOD)
        try:
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(cs.main([fh.name]), 0)
            self.assertIn('"skill_id": "SK-201"', buf.getvalue())
        finally:
            os.unlink(fh.name)


class TestPromote(unittest.TestCase):
    EV = {"reviewer": "DeepSeek", "date": "2026-12-01", "record_ref": "review-log#1"}

    def test_promote_with_evidence(self):
        c = cs.parse_card(V2_GOOD)
        p = cs.promote(c, "review_status", "second_reviewed", self.EV)
        self.assertEqual(p["review_status"], "second_reviewed")
        self.assertEqual(p["promotions"][0]["previous"], "Claude 已审")
        self.assertEqual(p["promotions"][0]["reviewer"], "DeepSeek")
        self.assertEqual(c["review_status"], "Claude 已审")  # original untouched
        d = cs.promote(p, "review_status", "deployed", dict(self.EV, reviewer="Jason"))
        self.assertEqual(d["review_status"], "deployed")
        self.assertEqual(len(d["promotions"]), 2)

    def test_no_downgrade_or_same_level(self):
        c = cs.promote(cs.parse_card(V2_GOOD), "review_status", "second_reviewed", self.EV)
        for target in ("second_reviewed", "same_source_reviewed"):
            with self.assertRaises(cs.PromotionError):
                cs.promote(c, "review_status", target, self.EV)

    def test_deploy_requires_second_review(self):
        with self.assertRaises(cs.PromotionError):
            cs.promote(cs.parse_card(V2_GOOD), "review_status", "deployed", self.EV)

    def test_same_author_rejected(self):
        old = cs.parse_card(V1_GOOD, V1_TITLE)  # 提炼：Claude
        with self.assertRaises(cs.PromotionError):
            cs.promote(old, "review_status", "second_reviewed", dict(self.EV, reviewer="claude"))
        old["extractor"] = "Kimi"
        with self.assertRaises(cs.PromotionError):
            cs.promote(old, "review_status", "second_reviewed", dict(self.EV, reviewer="Kimi"))

    def test_test_status(self):
        c = cs.parse_card(V2_GOOD)
        p = cs.promote(c, "test_status", "retrieval_passed", self.EV)
        self.assertEqual(p["test_status"], "retrieval_passed")
        with self.assertRaises(cs.PromotionError):
            cs.promote(p, "test_status", "retrieval_passed", self.EV)
        with self.assertRaises(cs.PromotionError):
            cs.promote(c, "test_status", "bogus", self.EV)
        with self.assertRaises(cs.PromotionError):
            cs.promote(c, "evidence_grade", "A", self.EV)


if __name__ == "__main__":
    unittest.main()


class TestOldCardWithCoreSection(unittest.TestCase):
    def test_old_title_wins_over_core_section(self):
        from tools.jib.core.card_schema import parse_card
        title = "【技能卡 SK-014】虚构高级搜索 | Fictional Advanced Search"
        body = ("英文名：Fictional Advanced Search｜英文检索词：a; b; c; d; e\n"
                "【核心原理】虚构说明。\n【什么时候用】虚构。\n")
        c = parse_card(body, title=title)
        self.assertEqual(c["skill_id"], "SK-014")
        self.assertEqual(c["format"], "old")
