import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

import _helpers  # noqa: F401
from cards_fixture import V1_GOOD, V1_TITLE, V2_GOOD
from tools.jib import card_validator as cv

KNOWN = {"SK-001", "SK-020", "SK-045", "SK-090", "SK-201"}


def codes(r):
    return sorted(e["code"] for e in r["errors"])


class TestV2(unittest.TestCase):
    def test_good(self):
        r = cv.validate_card(V2_GOOD, KNOWN)
        self.assertEqual(r["template"], "v2")
        self.assertEqual(r["id"], "SK-201")
        self.assertTrue(r["ok"], r)

    def test_line1(self):
        r = cv.validate_card(V2_GOOD.replace("SK-201｜示例成本测算｜Sample Cost Estimation",
                                             "SK-201｜示例成本测算"), KNOWN)
        self.assertIn("line1_format", codes(r))

    def test_line2_fields(self):
        r = cv.validate_card(V2_GOOD.replace("｜版本：v2.0", ""), KNOWN)
        self.assertEqual(codes(r), ["line2_field"])

    def test_keywords_bilingual(self):
        r = cv.validate_card(V2_GOOD.replace("; cost estimation; unit cost", ""), KNOWN)
        self.assertEqual(codes(r), ["line3_bilingual"])

    def test_missing_section(self):
        r = cv.validate_card(V2_GOOD.replace("【验证方法】\n与历史账目对比。\n", ""), KNOWN)
        self.assertEqual(codes(r), ["missing_section"])

    def test_steps(self):
        r = cv.validate_card(V2_GOOD.replace("5. 做敏感性分析。\n", ""), KNOWN)
        self.assertEqual(codes(r), ["too_few_steps"])

    def test_steps_other_numbering(self):
        t = V2_GOOD.replace("1. 列出", "第一步 列出").replace("2. 列出", "第二步 列出")
        self.assertTrue(cv.validate_card(t, KNOWN)["ok"])

    def test_source_url(self):
        r = cv.validate_card(V2_GOOD.replace("https://example.org/cost-accounting", "某教材"), KNOWN)
        self.assertEqual(codes(r), ["source_no_url"])

    def test_calc_example_required(self):
        r = cv.validate_card(V2_GOOD.replace("【可执行计算示例】\nFC=1000, VC=2, Q=500 -> TC=2000\n", ""), KNOWN)
        self.assertEqual(codes(r), ["missing_calc_example"])
        t = V2_GOOD.replace("【可执行计算示例】\nFC=1000, VC=2, Q=500 -> TC=2000\n", "") \
            .replace("【公式与参数】\nTC = FC + VC × Q\n", "").replace("S12", "S03")
        self.assertTrue(cv.validate_card(t, KNOWN)["ok"])

    def test_unknown_ref(self):
        r = cv.validate_card(V2_GOOD.replace("SK-020", "SK-999"), KNOWN)
        self.assertEqual(codes(r), ["unknown_ref"])
        self.assertIn("SK-999", r["errors"][0]["message"])

    def test_no_known_ids_skips_ref_check(self):
        self.assertTrue(cv.validate_card(V2_GOOD.replace("SK-020", "SK-999"))["ok"])

    def test_empty_section(self):
        r = cv.validate_card(V2_GOOD.replace("一张成本表。\n", ""), KNOWN)
        self.assertEqual(codes(r), ["empty_section"])


class TestV1(unittest.TestCase):
    def test_good(self):
        r = cv.validate_card(V1_GOOD, KNOWN, title=V1_TITLE, tags=["技能卡", "SK-090", "方法", "Batch-01"])
        self.assertEqual(r["template"], "v1")
        self.assertEqual(r["id"], "SK-090")
        self.assertTrue(r["ok"], r)

    def test_title_in_body(self):
        r = cv.validate_card(V1_TITLE + "\n" + V1_GOOD, KNOWN)
        self.assertTrue(r["ok"], r)

    def test_keywords_count(self):
        r = cv.validate_card(V1_GOOD.replace("; delta; epsilon", ""), KNOWN, title=V1_TITLE)
        self.assertEqual(codes(r), ["en_keywords_count"])

    def test_meta_fields(self):
        r = cv.validate_card(V1_GOOD.replace("｜可信度：中", ""), KNOWN, title=V1_TITLE)
        self.assertEqual(codes(r), ["meta_field"])

    def test_boundary_and_answer(self):
        t = V1_GOOD.replace("【边界】\n仅用于测试。\n", "").replace("参考答案：第一步。", "")
        r = cv.validate_card(t, KNOWN, title=V1_TITLE)
        self.assertEqual(codes(r), ["missing_section", "quiz_no_answer"])

    def test_steps_numbered(self):
        t = V1_GOOD.replace("1. 第一步。\n2. 第二步。", "先做第一步，再做第二步。")
        self.assertEqual(codes(cv.validate_card(t, KNOWN, title=V1_TITLE)), ["no_numbered_steps"])

    def test_step_heading_aliases(self):
        import re as _re
        for h in ("【步骤】", "【步骤（识别清单）】", "【执行步骤】"):
            t = _re.sub(r"【步骤\s*/\s*执行方法】", h, V1_GOOD)
            self.assertNotEqual(t, V1_GOOD)
            r = cv.validate_card(t, KNOWN, title=V1_TITLE)
            self.assertTrue(r["ok"], (h, r))

    def test_v1_with_core_section_stays_v1(self):
        t = V1_GOOD + "\n【核心原理】\n补充说明。\n"
        r = cv.validate_card(t, KNOWN, title=V1_TITLE)
        self.assertEqual(r["template"], "v1")

    def test_tags(self):
        r = cv.validate_card(V1_GOOD, KNOWN, title=V1_TITLE, tags=["技能卡", "a", "b", "c", "d"])
        self.assertEqual(codes(r), ["too_many_tags"])

    def test_bad_title(self):
        r = cv.validate_card(V1_GOOD, KNOWN, title="SK-090 示例旧卡")
        self.assertIn("title_format", codes(r))


class TestHelpers(unittest.TestCase):
    def test_detect(self):
        self.assertEqual(cv.detect_template(V2_GOOD), "v2")
        self.assertEqual(cv.detect_template(V1_GOOD), "v1")
        self.assertEqual(cv.detect_template("随便一段文字"), "unknown")
        r = cv.validate_card("随便一段文字")
        self.assertEqual(r["template"], "unknown")
        self.assertFalse(r["ok"])

    def test_parse_ids(self):
        self.assertEqual(cv.parse_sk_ids("SK-1, SK－045, sk_7 and SK 120"), ["SK-001", "SK-045", "SK-007", "SK-120"])

    def test_cli_with_ids_file(self):
        with tempfile.TemporaryDirectory() as d:
            card = os.path.join(d, "c.md")
            ids = os.path.join(d, "ids.md")
            with open(card, "w", encoding="utf-8") as fh:
                fh.write(V2_GOOD)
            with open(ids, "w", encoding="utf-8") as fh:
                fh.write("| SK-020 | x |\n| SK-045 | y |\n")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cv.main([card, "--ids", ids])
            self.assertEqual(rc, 0, buf.getvalue())
            self.assertTrue(json.loads(buf.getvalue())["ok"])


if __name__ == "__main__":
    unittest.main()


class TestInlineSteps(unittest.TestCase):
    def test_inline_numbered_steps_counted(self):
        from tools.jib.card_validator import count_steps
        body = "1. 估算收益。2. 估算溢价（老 vs 新）。3. 计算折现。4. 比较。5. 设计机制。6. 复测。"
        self.assertEqual(count_steps(body), 6)

    def test_decimal_numbers_not_steps(self):
        from tools.jib.card_validator import count_steps
        self.assertEqual(count_steps("增长率为 3.5%，价格 2.0 元"), 0)

    def test_steps_after_question_mark(self):
        from tools.jib.card_validator import count_steps
        body = "1. 判定变量？2. 选模型。3. 估算！4. 对比：5. 制定策略。"
        self.assertEqual(count_steps(body), 5)
