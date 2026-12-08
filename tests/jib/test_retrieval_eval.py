import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

import _helpers  # noqa: F401
from tools.jib import retrieval_eval as re_

QUESTIONS = [
    {"qid": "q1", "query": "竞争性假设", "lang": "zh", "expected": ["SK-001"], "domain": "S01"},
    {"qid": "q2", "query": "base rate", "lang": "en", "expected": ["SK-045"], "domain": "S02", "related": ["SK-007"]},
    {"qid": "q3", "query": "混合 query", "lang": "mix", "expected": ["SK-020"], "domain": "S02"},
    {"qid": "q4", "query": "红烧肉怎么做", "lang": "zh", "expected": [], "domain": "neg"},
]
RESULTS = [
    {"qid": "q1", "ranked": [{"note_title": "【技能卡 SK-001】竞争性假设分析 | ACH", "snippet": "…"},
                             {"card_id": "SK-001", "snippet": "dup"}], "latency_ms": 100},
    {"qid": "q2", "ranked": [{"note_title": "资料原文：某书", "snippet": "SK-045 mentioned"},
                             {"card_id": "SK-007"}, {"note_title": "SK-045｜贝叶斯更新｜Bayesian Updating"}],
     "latency_ms": 300},
    {"qid": "q3", "ranked": [{"card_id": "SK-099"}], "latency_ms": 200},
    {"qid": "q4", "ranked": [{"card_id": "SK-010"}], "latency_ms": 50},
]


class TestParse(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(re_.parse_card_id("SK-123｜名字｜Name"), "SK-123")
        self.assertEqual(re_.parse_card_id("【技能卡 SK-12】名字"), "SK-012")
        self.assertEqual(re_.parse_card_id("【技能卡SK－007】"), "SK-007")
        self.assertEqual(re_.parse_card_id("sk_45 x"), "SK-045")
        self.assertIsNone(re_.parse_card_id("TASK-12"))
        self.assertIsNone(re_.parse_card_id("资料原文"))
        self.assertIsNone(re_.parse_card_id(None))

    def test_item_id_ignores_snippet(self):
        self.assertIsNone(re_.item_id({"note_title": "资料", "snippet": "SK-045"}))
        self.assertEqual(re_.item_id("SK-9"), "SK-009")


class TestEvaluate(unittest.TestCase):
    def setUp(self):
        self.rep = re_.evaluate(QUESTIONS, RESULTS, k=10)

    def test_overall(self):
        o = self.rep["overall"]
        self.assertEqual(o["positive"], 3)
        self.assertEqual(o["negative"], 1)
        self.assertAlmostEqual(o["top1"], round(1 / 3, 4))
        self.assertAlmostEqual(o["top5"], round(2 / 3, 4))
        self.assertAlmostEqual(o["mrr"], round((1 + 1 / 3) / 3, 4))
        self.assertEqual(o["negative_with_results"], 1.0)
        # 7 ranked items in total, 1 duplicate (SK-001 twice)
        self.assertAlmostEqual(o["duplicate_ratio"], round(1 / 7, 4))
        # positives: q1 0 irrelevant, q2 1 (unparsed), q3 1 -> 2/6
        self.assertAlmostEqual(o["irrelevant_ratio"], round(2 / 6, 4))
        self.assertEqual(o["latency_ms_p50"], 150.0)
        self.assertEqual(self.rep["misses"], ["q3"])

    def test_groups(self):
        self.assertEqual(self.rep["by_lang"]["en"]["top1"], 0.0)
        self.assertEqual(self.rep["by_lang"]["en"]["top5"], 1.0)
        self.assertEqual(self.rep["by_domain"]["S01"]["top1"], 1.0)
        self.assertIsNone(self.rep["by_domain"]["neg"]["top1"])

    def test_k_cut(self):
        rep = re_.evaluate(QUESTIONS, RESULTS, k=1)
        self.assertEqual(rep["overall"]["top5"], round(1 / 3, 4))

    def test_missing_result(self):
        rep = re_.evaluate(QUESTIONS, RESULTS[:1])
        self.assertEqual(rep["overall"]["missing_results"], 3)

    def test_markdown_and_cli(self):
        md = re_.to_markdown(self.rep)
        self.assertIn("Top-1", md)
        self.assertIn("语言:zh", md)
        with tempfile.TemporaryDirectory() as d:
            qp, rp = os.path.join(d, "q.jsonl"), os.path.join(d, "r.jsonl")
            for path, rows in ((qp, QUESTIONS), (rp, RESULTS)):
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
            jp, mp = os.path.join(d, "o.json"), os.path.join(d, "o.md")
            buf = io.StringIO()
            with redirect_stdout(buf):
                re_.main([qp, rp, "--json", jp, "--markdown", mp])
            self.assertIn("检索评测报告", buf.getvalue())
            with open(jp, encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["overall"]["questions"], 4)


if __name__ == "__main__":
    unittest.main()
