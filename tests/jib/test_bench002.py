"""JIB-BENCH-002 harness tests. Fictional data only."""
import os
import tempfile
import unittest

from tools.jib.bench002 import blind, metrics, report, schema, score_objective as so


def l2_key(qid="F-L2", uses=5, decoys=3):
    obj = []
    for i in range(10):
        exp = "use" if i < uses else "not_use"
        obj.append({"field": "decisions", "iid": "s%d" % (i + 1), "expected": exp,
                    "decoy": exp == "not_use" and i < uses + decoys})
    return {"qid": qid, "objective": obj, "anchors": [{"aid": "r1", "desc": "理由提及适用条件", "must": True}]}


class TestSchema(unittest.TestCase):
    def test_bank_ok(self):
        q = [{"qid": "F-L2", "card": "SK-999", "level": "L2", "prompt": "虚构", "items": []}]
        self.assertEqual(schema.validate_bank(q, [l2_key()]), [])

    def test_leak_detected(self):
        q = [{"qid": "F-L2", "card": "SK-999", "level": "L2", "prompt": "x", "reference_answer": "y"}]
        errs = schema.validate_bank(q, [l2_key()])
        self.assertTrue(any("leaks" in e for e in errs))

    def test_l2_constraints(self):
        self.assertTrue(schema.validate_l2(l2_key(uses=7)))
        self.assertTrue(schema.validate_l2(l2_key(decoys=1)))
        self.assertEqual(schema.validate_l2(l2_key()), [])

    def test_qid_mismatch(self):
        q = [{"qid": "F-1", "card": "SK-999", "level": "L1", "prompt": "x"}]
        self.assertTrue(any("mismatch" in e for e in schema.validate_bank(q, [l2_key()])))

    def test_jsonl_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.jsonl")
            schema.write_jsonl(p, [{"qid": "x", "t": "中文"}])
            self.assertEqual(schema.read_jsonl(p), [{"qid": "x", "t": "中文"}])


class TestObjective(unittest.TestCase):
    def test_l2_all_use_fails(self):
        a = {"qid": "F-L2", "decisions": {"s%d" % i: "use" for i in range(1, 11)}}
        s = so.score_answer(l2_key(), a)
        self.assertTrue(s["l2"]["all_use"])
        self.assertFalse(s["l2"]["pass_decisions"])
        self.assertEqual(s["l2"]["misuse_rate"], 1.0)
        self.assertEqual(s["l2"]["false_refusal_rate"], 0.0)

    def test_l2_pass(self):
        dec = {"s%d" % i: ("use" if i <= 5 else "not_use") for i in range(1, 11)}
        dec["s10"] = "use"  # one non-decoy misuse
        s = so.score_answer(l2_key(), {"qid": "F-L2", "decisions": dec})
        self.assertEqual(s["correct"], 9)
        self.assertTrue(s["l2"]["pass_decisions"])
        self.assertEqual(s["l2"]["decoy_rejects"], 3)

    def test_l2_needs_decoy_rejects(self):
        dec = {"s%d" % i: ("use" if i <= 5 else "not_use") for i in range(1, 11)}
        dec["s6"] = dec["s7"] = "use"  # two decoys accepted -> 8/10 but only 1 decoy rejected
        s = so.score_answer(l2_key(), {"qid": "F-L2", "decisions": dec})
        self.assertEqual(s["correct"], 8)
        self.assertFalse(s["l2"]["pass_decisions"])

    def test_numbers_tolerance_and_strings(self):
        k = {"qid": "F-L3", "objective": [{"field": "numbers", "name": "ppv", "expected": 15.4, "tol": 0.5}]}
        self.assertTrue(so.score_answer(k, {"qid": "F-L3", "numbers": {"ppv": "15.0%"}})["items"][0]["ok"])
        self.assertFalse(so.score_answer(k, {"qid": "F-L3", "numbers": {"ppv": 16}})["items"][0]["ok"])
        it = so.score_answer(k, {"qid": "F-L3", "numbers": {}})["items"][0]
        self.assertTrue(it["missing"])
        self.assertFalse(so.score_answer(k, {"qid": "F-L3", "numbers": {"ppv": True}})["items"][0]["ok"])

    def test_choices_and_refuse(self):
        k = {"qid": "F-L4", "objective": [{"field": "choices", "name": "v", "expected": "fail"},
                                          {"field": "refuse", "iid": "c", "expected": True}]}
        s = so.score_answer(k, {"qid": "F-L4", "choices": {"v": " FAIL "}, "refuse": {"c": "yes"}})
        self.assertEqual([i["ok"] for i in s["items"]], [True, False])  # non-bool refuse is not accepted


class TestBlind(unittest.TestCase):
    def setUp(self):
        self.ans = [{"qid": "F-1", "group": g, "run": r,
                     "text": "根据知识库，SK-045 指出要先定先验。结论是 0.3。", "usage": {"input_tokens": 9}}
                    for g in "ABCD" for r in (1, 2)]

    def test_strip_and_map(self):
        b, m = blind.blind_answers(self.ans, seed="s1")
        self.assertEqual(len(b), 8)
        self.assertEqual(blind.leak_check(b), [])
        for x in b:
            self.assertNotIn("group", x)
            self.assertNotIn("usage", x)
            self.assertNotIn("SK-045", x["text"])
        self.assertEqual(sorted(v["group"] for v in m.values()), sorted("AABBCCDD"))

    def test_reproducible_and_seed_sensitive(self):
        b1, _ = blind.blind_answers(self.ans, seed="s1")
        b2, _ = blind.blind_answers(self.ans, seed="s1")
        b3, _ = blind.blind_answers(self.ans, seed="s2")
        self.assertEqual(b1, b2)
        self.assertNotEqual([x["anon_id"] for x in b1], [x["anon_id"] for x in b3])

    def test_seal_unseal(self):
        _, m = blind.blind_answers(self.ans, seed="s1")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "map.json")
            h = blind.seal(m, p)
            self.assertEqual(blind.unseal(p, h), m)
            with self.assertRaises(ValueError):
                blind.unseal(p, "0" * 64)


class TestMetrics(unittest.TestCase):
    def scores(self):
        out = []
        for i in range(8):
            out.append({"qid": "q%d" % i, "group": "A", "run": 1, "accuracy": 0.5})
            out.append({"qid": "q%d" % i, "group": "C", "run": 1, "accuracy": 0.9})
            out.append({"qid": "q%d" % i, "group": "C", "run": 2, "accuracy": 0.9 if i % 2 else 0.7})
        return out

    def test_paired_and_permutation(self):
        d = metrics.paired_diffs(self.scores(), "A", "C")
        self.assertEqual(len(d), 8)
        self.assertTrue(all(x > 0 for x in d))
        p = metrics.sign_flip_test(d)
        self.assertLess(p, 0.01)
        self.assertEqual(metrics.sign_flip_test([0.1, -0.1]), 1.0)

    def test_stability(self):
        st = metrics.stability(self.scores())
        self.assertEqual(st["C"], 0.5)
        self.assertIsNone(st["A"])

    def test_kappa(self):
        self.assertEqual(metrics.cohen_kappa([1, 0, 1, 0], [1, 0, 1, 0]), 1.0)
        self.assertAlmostEqual(metrics.cohen_kappa([1, 1, 0, 0], [1, 0, 1, 0]), 0.0)
        ag = metrics.agreement({"a": True, "b": False, "c": True}, {"a": True, "b": True, "c": True})
        self.assertEqual(ag["disagreements"], ["b"])

    def test_binom(self):
        self.assertAlmostEqual(metrics.binom_pass_prob(0.5, 10, 8), 0.0546875)

    def test_bootstrap_ci(self):
        lo, hi = metrics.bootstrap_ci([0.1, 0.2, 0.3, 0.4])
        self.assertLessEqual(lo, hi)

    def test_report_tables(self):
        lv = {"q%d" % i: "L3" for i in range(8)}
        t = report.group_table(self.scores(), lv)
        self.assertIn("50.0%", t)
        c = report.comparison_table(self.scores())
        self.assertIn("C−A", c)


class TestLocalSearch(unittest.TestCase):
    def test_scope_and_rank(self):
        import json as _j
        from tools.jib.bench002 import local_search as ls
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "n.jsonl")
            rows = [{"topic_id": "T1", "title": "贝叶斯更新", "content": "先验 似然 后验 base rate"},
                    {"topic_id": "T1", "title": "价格弹性", "content": "需求 价格 弹性"},
                    {"topic_id": "SECRET", "title": "贝叶斯 测试题", "content": "贝叶斯 后验 答案"}]
            with open(p, "w", encoding="utf-8") as f:
                for r in rows:
                    f.write(_j.dumps(r, ensure_ascii=False) + "\n")
            idx = ls.Index(ls.load(p, "T1"))
            self.assertEqual(len(idx.docs), 2)
            top = idx.search("贝叶斯 后验", 5)
            self.assertEqual(idx.docs[top[0][1]][0], "贝叶斯更新")
            self.assertFalse(any("测试题" in t for t, _ in idx.docs))


if __name__ == "__main__":
    unittest.main()
