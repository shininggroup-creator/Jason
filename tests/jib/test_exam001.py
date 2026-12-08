"""JIB-EXAM-001 scoring on fictional data (no network)."""
import hashlib
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tools.jib.exam001 import score


class TestExamScoring(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        for p in ("pub", "sealed", "run/A", "run/B", "grading", "score"):
            os.makedirs(os.path.join(self.d, p))
        q = {"qid": "EX-LOG-01", "subject": "LOG", "prompt": "虚构题", "items": [],
             "answer_spec": {"choices": [{"name": "c1"}], "refuse": [{"iid": "r1"}]}}
        k = {"qid": "EX-LOG-01", "subject": "LOG",
             "objective": [{"field": "choices", "name": "c1", "expected": "B", "points": 2},
                           {"field": "refuse", "iid": "r1", "expected": True, "points": 1}],
             "anchors": [{"aid": "a1", "desc": "指出证据不足", "points": 2}],
             "deductions": [{"did": "d1", "desc": "编造数据", "points": 1}], "reference_answer": "B"}
        with open(os.path.join(self.d, "pub", "questions.jsonl"), "w") as f:
            f.write(json.dumps(q) + "\n")
        kp = os.path.join(self.d, "sealed", "keys.jsonl")
        with open(kp, "w") as f:
            f.write(json.dumps(k) + "\n")
        with open(os.path.join(self.d, "sealed", "SEAL.json"), "w") as f:
            json.dump({"keys_sha256": hashlib.sha256(open(kp, "rb").read()).hexdigest()}, f)
        json.dump({"qid": "EX-LOG-01", "choices": {"c1": "A"}, "refuse": {"r1": False}, "text": "确定结论"},
                  open(os.path.join(self.d, "run", "A", "EX-LOG-01.json"), "w"))
        json.dump({"qid": "EX-LOG-01", "choices": {"c1": "B"}, "refuse": {"r1": True}, "text": "证据不足"},
                  open(os.path.join(self.d, "run", "B", "EX-LOG-01.json"), "w"))

    def tearDown(self):
        shutil.rmtree(self.d)

    def test_pipeline(self):
        with mock.patch.dict(os.environ, {"EXAM_DIR": self.d}):
            score.anonymize()
            rows = score.jl(os.path.join(self.d, "grading", "blinded.jsonl"))
            self.assertTrue(all("group" not in r for r in rows))
            mapping = json.load(open(os.path.join(self.d, "sealed", "MAPPING.json")))

            def fake(provider, prompt, model=None, max_tokens=None, system=None):
                good = "证据不足" in prompt.split("【答卷")[1]
                hits = {"a1": good, "d1": not good}
                if provider == "perplexity" and not good:
                    hits["d1"] = False  # split -> adjudication
                if "待裁决锚点" in prompt:
                    return {"ok": True, "answer": '{"hit": true, "reason": "x"}', "usage": {}}
                return {"ok": True, "answer": json.dumps({"hits": hits, "reasons": {}, "fabrication": False}),
                        "usage": {"prompt_tokens": 100, "completion_tokens": 20}}
            with mock.patch("tools.ai.ask.ask", fake):
                score.grade(1.0, False)
            score.report()
            res = {r["group"]: r for r in score.jl(os.path.join(self.d, "score", "results.jsonl"))}
            self.assertEqual(res["B"]["score"], 5.0)
            self.assertEqual(res["A"]["score"], 0.0)  # 0 objective + 0 anchor - 1 deduction, floored
            self.assertEqual([d["how"] for d in res["A"]["deductions"]], ["adjudicated"])
            s = json.load(open(os.path.join(self.d, "score", "summary.json")))
            self.assertEqual(s["improvement"]["LOG"], 5.0)
            self.assertEqual(s["misuse"]["A"]["misuse_rate"], 1.0)
            self.assertEqual(set(mapping.values().__iter__().__next__()), {"group", "qid"})

    def test_tampered_keys_refused(self):
        with open(os.path.join(self.d, "sealed", "keys.jsonl"), "a") as f:
            f.write("\n")
        with mock.patch.dict(os.environ, {"EXAM_DIR": self.d}):
            with self.assertRaises(SystemExit):
                score.anonymize()


if __name__ == "__main__":
    unittest.main()
