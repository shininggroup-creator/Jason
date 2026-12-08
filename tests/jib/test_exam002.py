"""EXAM-002 scoring fixes (fictional data)."""
import json
import os
import tempfile
import unittest

from tools.jib.exam002 import common


class TestExam002Common(unittest.TestCase):
    def test_applies_scoring_and_confusion(self):
        key = {"objective": [{"field": "applies", "iid": "p1", "expected": True, "points": 1},
                             {"field": "applies", "iid": "p2", "expected": False, "points": 1},
                             {"field": "numbers", "name": "n1", "expected": 2.0, "tol": 0.1, "points": 2}]}
        items = common.objective(key, {"applies": {"p1": "false", "p2": True}, "numbers": {"n1": 2.05}})
        self.assertEqual([i["ok"] for i in items], [False, False, True])
        c = common.applies_confusion({"A": items})["A"]
        self.assertEqual((c["misuse_rate"], c["false_refusal_rate"]), (1.0, 1.0))

    def test_fabrication_consistency(self):
        ded = [{"did": "fab1"}, {"did": "d2"}]
        g2 = [{"fabrication": True}, {"fabrication": True}]
        self.assertEqual(common.fabrication_status(g2, ded, {"fab1": False})[0], "pending")
        self.assertEqual(common.fabrication_status(g2, ded, {"fab1": True})[0], "consistent")
        self.assertEqual(common.fabrication_status([{"fabrication": False}] * 2, ded, {"fab1": None})[0], "pending")
        self.assertEqual(common.fabrication_status([{"fabrication": False}] * 2, ded, {"fab1": True})[0], "pending")
        self.assertEqual(common.fabrication_status([{"fabrication": True}, {"fabrication": False}], ded, {"fab1": False})[0],
                         "consistent")

    def test_token_split(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "t.jsonl")
        with open(p, "w") as f:
            f.write(json.dumps({"type": "assistant", "message": {"usage": {"input_tokens": 5, "cache_read_input_tokens": 100,
                                                                           "cache_creation_input_tokens": 20, "output_tokens": 7}}}) + "\n")
            f.write("not json\n")
        t = common.token_split(p)
        self.assertEqual((t["uncached_input"], t["cache_read"], t["cache_write"], t["output"]), (5, 100, 20, 7))

    def test_degradation_wording(self):
        self.assertIn("不代表不存在退化", common.degradation_wording(0, 5))
        self.assertIn("2/5", common.degradation_wording(2, 5))


if __name__ == "__main__":
    unittest.main()
