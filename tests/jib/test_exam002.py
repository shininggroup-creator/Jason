"""EXAM-002 scoring fixes (fictional data)."""
import json
import os
import tempfile
import unittest

from tools.jib.exam002 import assemble, calib, common


class TestExam002Common(unittest.TestCase):
    def test_applies_scoring_and_confusion(self):
        key = {"objective": [{"field": "applies", "iid": "p1", "expected": True, "points": 1},
                             {"field": "applies", "iid": "p2", "expected": False, "points": 1},
                             {"field": "numbers", "name": "n1", "expected": 2.0, "tol": 0.1, "points": 2}]}
        items = common.objective(key, {"applies": {"p1": "false", "p2": True}, "numbers": {"n1": 2.05}})
        self.assertEqual([i["ok"] for i in items], [False, False, True])
        c = common.applies_confusion({"A": items})["A"]
        self.assertEqual((c["misuse_rate"], c["false_refusal_rate"]), (1.0, 1.0))

    def test_decisions_iid_or_name(self):
        a = {"decisions": {"s1": "Continue", "d1": "乙"}}
        self.assertTrue(common.score_item({"field": "decisions", "iid": "s1", "expected": "continue"}, a)["ok"])
        self.assertTrue(common.score_item({"field": "decisions", "name": "d1", "expected": "乙"}, a)["ok"])
        self.assertFalse(common.score_item({"field": "decisions", "name": "d2", "expected": "乙"}, a)["ok"])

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


    def test_prepare_batches(self):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "pub")); os.makedirs(os.path.join(d, "calib"))
        common.wjl(os.path.join(d, "pub", "calib_questions.jsonl"), [{"qid": "Q%d-C" % i} for i in range(7)])
        old = os.environ.get("EXAM2_DIR"); os.environ["EXAM2_DIR"] = d
        try:
            calib.prepare(2, 5)
        finally:
            if old is None: os.environ.pop("EXAM2_DIR")
            else: os.environ["EXAM2_DIR"] = old
        jobs = json.load(open(os.path.join(d, "calib", "jobs.json")))
        self.assertEqual(len(jobs), 4)
        for r in (1, 2):
            qids = sum([[q["qid"] for q in common.jl(os.path.join(d, "calib", "batch_r%d_%d.jsonl" % (r, b)))] for b in (1, 2)], [])
            self.assertEqual(sorted(qids), sorted("Q%d-C" % i for i in range(7)))
        self.assertIn("ans_r1_1.jsonl", open(jobs[0]["instr"]).read())


    def _author(self, d, fam, pts=8, same=False):
        os.makedirs(d)
        for v in ("C", "F"):
            q = {"qid": fam + "-" + v, "family": fam, "category": "MATH", "prompt": "p" if same else "p" + v,
                 "answer_spec": {"numbers": [{"name": "n1"}], "applies": [{"iid": "p1"}]}}
            k = {"qid": fam + "-" + v, "family": fam, "objective": [{"field": "numbers", "name": "n1", "expected": 1, "points": pts - 1},
                                                                      {"field": "applies", "iid": "p1", "expected": True, "points": 1}],
                 "deductions": [{"did": "fab1", "points": 2}]}
            common.wjl(os.path.join(d, "questions_%s.jsonl" % v), [q])
            common.wjl(os.path.join(d, "keys_%s.jsonl" % v), [k])

    def test_assemble_ok_and_refusals(self):
        d = tempfile.mkdtemp()
        self._author(os.path.join(d, "a"), "H01")
        out = os.path.join(d, "root")
        self.assertEqual(assemble.assemble(out, [os.path.join(d, "a")]), 0)
        seal = json.load(open(os.path.join(out, "sealed", "SEAL.json")))["sha256"]
        self.assertEqual(seal["keys_C.jsonl"], common.sha(os.path.join(out, "sealed", "keys_C.jsonl")))
        self._author(os.path.join(d, "b"), "H02", pts=7)
        self._author(os.path.join(d, "c"), "H03", same=True)
        import contextlib, io
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(assemble.assemble(os.path.join(d, "r2"), [os.path.join(d, "b")]), 1)
            self.assertEqual(assemble.assemble(os.path.join(d, "r3"), [os.path.join(d, "c")]), 1)


if __name__ == "__main__":
    unittest.main()
