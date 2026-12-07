import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

import _helpers  # noqa: F401
from cards_fixture import V1_GOOD, V1_TITLE, V2_GOOD
from tools.jib import knowledge_audit as ka


class TestAudit(unittest.TestCase):
    def _cards(self):
        a = V2_GOOD
        b = V2_GOOD.replace("SK-201｜示例成本测算｜", "SK-202｜示例成本测算法｜")
        c = V2_GOOD.replace("SK-201｜示例成本测算｜Sample Cost Estimation", "SK-201｜完全不同｜Different Thing") \
            .replace("检索关键词：成本测算; 单位成本; cost estimation; unit cost", "检索关键词：风险; 合规; risk; compliance")
        return [
            {"source": "a", "title": "", "content": a, "id": None},
            {"source": "b", "title": "", "content": b, "id": None},
            {"source": "c", "title": "", "content": c, "id": None},
            {"source": "d", "title": V1_TITLE, "content": V1_GOOD, "id": "SK-090"},
        ]

    def test_audit(self):
        rep = ka.audit(self._cards(), known={"SK-001", "SK-020", "SK-045", "SK-090", "SK-201", "SK-202"})
        s = rep["summary"]
        self.assertEqual(s["cards"], 4)
        self.assertEqual(s["valid"], 4)
        self.assertEqual(rep["duplicates"][0]["id"], "SK-201")
        pairs = {(p["a"], p["b"]) for p in rep["similar_titles"]}
        self.assertIn(("SK-201", "SK-202"), pairs)
        ov = {(p["a"], p["b"]) for p in rep["keyword_overlaps"]}
        self.assertIn(("SK-201", "SK-202"), ov)
        self.assertNotIn(("SK-201", "SK-201"), ov)
        md = ka.to_markdown(rep)
        self.assertIn("重复编号", md)

    def test_keywords_and_titles(self):
        self.assertEqual(ka.extract_keywords("检索关键词：A; b，C"), {"a", "b", "c"})
        self.assertEqual(ka.norm_title("【技能卡 SK-001】竞争 | ACH"), "竞争ach")
        self.assertAlmostEqual(ka.jaccard({"a", "b"}, {"b", "c"}), 1 / 3)
        self.assertEqual(ka.jaccard(set(), {"a"}), 0.0)

    def test_load_dir_and_jsonl_cli(self):
        with tempfile.TemporaryDirectory() as d:
            cdir = os.path.join(d, "cards")
            os.mkdir(cdir)
            with open(os.path.join(cdir, "a.md"), "w", encoding="utf-8") as fh:
                fh.write(V2_GOOD)
            with open(os.path.join(cdir, "skip.json"), "w") as fh:
                fh.write("{}")
            self.assertEqual(len(ka.load_cards(cdir)), 1)
            jl = os.path.join(d, "cards.jsonl")
            with open(jl, "w", encoding="utf-8") as fh:
                fh.write(json.dumps({"id": "SK-090", "title": V1_TITLE, "content": V1_GOOD}, ensure_ascii=False) + "\n\n")
                fh.write(json.dumps({"id": "SK-201", "title": "", "content": V2_GOOD}, ensure_ascii=False) + "\n")
            md = os.path.join(d, "r.md")
            buf = io.StringIO()
            with redirect_stdout(buf):
                ka.main([jl, "--markdown", md, "--summary-only"])
            rep = json.loads(buf.getvalue())
            self.assertEqual(rep["summary"]["cards"], 2)
            self.assertNotIn("cards", rep)
            self.assertTrue(os.path.exists(md))


if __name__ == "__main__":
    unittest.main()
