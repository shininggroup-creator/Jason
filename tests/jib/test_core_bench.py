"""Bench engine: hash lock, isolation, contamination check, four modes, budget, blind grading."""
import io
import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from _core_fixtures import FIX, FORMAL, QUAR, TEST, FakeBackend, config, ledger_config, note, registry_all
from tools.jib.core import bench_engine as be
from tools.jib.core.config import sha256_file
from tools.jib.core.gateway import RetrievalGateway

QPATH = os.path.join(FIX, "bench", "questions.jsonl")
RPATH = os.path.join(FIX, "bench", "rubric.jsonl")
SKILLS = {"SK-JHS-001": "技能：汇报时先给出判断，再补充支撑材料。"}


class FakeAnswerer:
    def __init__(self, cost=0.0, fail_on=None):
        self.requests = []
        self.cost = cost
        self.fail_on = fail_on

    def answer(self, req):
        self.requests.append(json.loads(json.dumps(req)))
        if self.fail_on and req["qid"] == self.fail_on:
            raise TimeoutError("fake timeout")
        n = len(self.requests)
        return {"text": "虚构答卷%d" % n, "usage": {"input_tokens": 10, "output_tokens": 5, "cost_usd": self.cost}}


class FakeGrader:
    def __init__(self):
        self.sheets = []

    def grade(self, sheet):
        self.sheets.append(dict(sheet))
        return {"score": float(sheet["answer"].replace("虚构答卷", "")), "max_score": 100}


def cfg(**over):
    base = dict(questions_path=QPATH, questions_sha256=sha256_file(QPATH), rubric_path=RPATH,
                rubric_sha256=sha256_file(RPATH), model="fake-model", model_version="0.0",
                modes=["baseline"], topic_id=FORMAL, seed=3)
    base.update(over)
    return be.BenchConfig(**base)


def gateway(items):
    return RetrievalGateway(ledger_config(ids=("N1", "N2", "NQ", "NT")), FakeBackend(items))


class TestLocking(unittest.TestCase):
    def test_hash_mismatch_refuses(self):
        for over in ({"questions_sha256": "0" * 64}, {"rubric_sha256": "f" * 64}):
            a = FakeAnswerer()
            with self.assertRaises(be.BenchIntegrityError):
                be.BenchEngine(cfg(**over), a, FakeGrader()).run()
            self.assertEqual(a.requests, [])

    def test_unlocked_refuses(self):
        with self.assertRaises(be.BenchIntegrityError):
            be.BenchEngine(cfg(questions_sha256=None), FakeAnswerer(), FakeGrader())
        with self.assertRaises(ValueError):
            be.BenchEngine(cfg(modes=["cheat"]), FakeAnswerer(), FakeGrader())
        with self.assertRaises(ValueError):
            be.BenchEngine(cfg(cost_cap_usd=-1), FakeAnswerer(), FakeGrader())

    def test_question_file_with_answers_refused(self):
        with tempfile.TemporaryDirectory() as d:
            q = os.path.join(d, "q.jsonl")
            with open(q, "w", encoding="utf-8") as fh:
                fh.write(json.dumps({"qid": "X", "question": "虚构？", "reference_answer": "虚构答案"}) + "\n")
            with self.assertRaises(be.IsolationError):
                be.BenchEngine(cfg(questions_path=q, questions_sha256=sha256_file(q)), FakeAnswerer(), FakeGrader()).run()

    def test_bad_lines_and_duplicate_qids(self):
        with tempfile.TemporaryDirectory() as d:
            q = os.path.join(d, "q.jsonl")
            for content in ('{"qid": "X", "question": "a"}\n{"qid": "X", "question": "b"}\n',
                            '{"question": "no qid"}\n', "not json\n", '{"qid": "Y"}\n'):
                with open(q, "w", encoding="utf-8") as fh:
                    fh.write(content)
                with self.assertRaises(be.BenchIntegrityError, msg=content):
                    be.BenchEngine(cfg(questions_path=q, questions_sha256=sha256_file(q)), FakeAnswerer(), FakeGrader()).run()


class TestModesAndIsolation(unittest.TestCase):
    def test_four_modes_and_record(self):
        a, g = FakeAnswerer(), FakeGrader()
        gw = gateway([note("N1", [FORMAL], content="虚构知识：成本可以分为固定和变动两部分。"),
                      note("NQ", [QUAR], content="隔离库候选内容"), note("NT", [TEST], content="测试库内容")])
        with tempfile.TemporaryDirectory() as out:
            rec = be.BenchEngine(cfg(modes=list(be.MODES), skill_ids=[]), a, g, gw, SKILLS).run(out)
            saved = os.listdir(out)
        self.assertEqual(saved, ["run-%s.json" % rec["run_id"]])
        self.assertEqual(rec["status"], "completed")
        self.assertEqual((rec["model"], rec["model_version"]), ("fake-model", "0.0"))
        self.assertEqual(rec["questions_sha256"], sha256_file(QPATH))
        self.assertEqual(rec["rubric_sha256"], sha256_file(RPATH))
        self.assertNotIn("questions_path", rec["config"])
        by = {(r["qid"], r["mode"]): r for r in rec["results"]}
        self.assertEqual(len(by), 8)
        # FQ-1 has no skill_ids and config has none -> skill modes have empty skill list
        req = {(r["qid"], r["mode"]): r for r in a.requests}
        self.assertEqual(req[("FQ-1", "baseline")]["context"], [])
        self.assertEqual(req[("FQ-1", "knowledge")]["context"], ["虚构知识：成本可以分为固定和变动两部分。"])
        self.assertEqual(req[("FQ-2", "skill")]["skills"], [SKILLS["SK-JHS-001"]])
        self.assertEqual(req[("FQ-2", "combined")]["skills"], [SKILLS["SK-JHS-001"]])
        self.assertEqual(len(req[("FQ-2", "combined")]["context"]), 1)
        for r in a.requests:  # isolated / test content never reaches the answerer
            blob = json.dumps(r, ensure_ascii=False)
            for bad in ("隔离库候选内容", "测试库内容", "十五", "rubric", "reference"):
                self.assertNotIn(bad, blob)
            self.assertEqual(set(r), {"qid", "question", "mode", "context", "skills"})
        self.assertEqual(rec["cost"]["input_tokens"], 80)
        self.assertEqual(set(rec["summary"]), set(be.MODES))
        self.assertTrue(all(r["status"] == "graded" for r in rec["results"]))

    def test_blind_grading(self):
        a, g = FakeAnswerer(), FakeGrader()
        rec = be.BenchEngine(cfg(modes=["baseline", "skill"]), a, g, None, SKILLS).run()
        self.assertEqual(len(g.sheets), 4)
        for s in g.sheets:
            self.assertEqual(set(s), {"anon_id", "question", "rubric", "reference_answer", "max_score", "answer"})
            self.assertNotIn("mode", s)
            self.assertRegex(s["anon_id"], r"^R\d{4}$")
        graded_order = [int(s["answer"].replace("虚构答卷", "")) for s in g.sheets]
        self.assertNotEqual(graded_order, sorted(graded_order))  # shuffled (seed=3)
        # mapping restored: each row's score equals the answer number it produced
        for i, r in enumerate(a.requests, 1):
            row = next(x for x in rec["results"] if x["qid"] == r["qid"] and x["mode"] == r["mode"])
            self.assertEqual(row["score"], float(i))
        # same seed -> same order (reproducible)
        g2 = FakeGrader()
        be.BenchEngine(cfg(modes=["baseline", "skill"]), FakeAnswerer(), g2, None, SKILLS).run()
        self.assertEqual([s["answer"] for s in g.sheets], [s["answer"] for s in g2.sheets])

    def test_contamination_via_retrieval(self):
        leak = note("N1", [FORMAL], content="资料：总成本等于十加一乘五，结果为十五。")
        a = FakeAnswerer()
        with tempfile.TemporaryDirectory() as out:
            with self.assertRaises(be.ContaminationError):
                be.BenchEngine(cfg(modes=["knowledge"]), a, FakeGrader(), gateway([leak])).run(out)
            with open(os.path.join(out, os.listdir(out)[0]), encoding="utf-8") as fh:
                saved = json.load(fh)
        self.assertEqual(a.requests, [])
        self.assertEqual(saved["status"], "aborted_contamination")
        self.assertEqual(saved["failures"][0]["reason"], "contamination")

    def test_contamination_via_skill(self):
        skills = {"SK-JHS-001": "指出应当先给出明确结论再展开理由"}
        with self.assertRaises(be.ContaminationError):
            be.BenchEngine(cfg(modes=["skill"]), FakeAnswerer(), FakeGrader(), None, skills).run()

    def test_overlap_metric(self):
        self.assertEqual(be.contamination_overlap("无关文字", "", n=3), 0.0)
        self.assertGreater(be.contamination_overlap("先讲结论然后讲理由和例子", "先讲结论，然后讲理由和例子", n=4), 0.9)
        # n-grams shared with the question itself are not counted
        q = "汇报时先说什么"
        self.assertEqual(be.contamination_overlap(q, q, question=q, n=3), 0.0)

    def test_failures_recorded(self):
        gw = RetrievalGateway(config(), FakeBackend([]), registry_all())
        rec = be.BenchEngine(cfg(modes=["knowledge"], topic_id=QUAR), FakeAnswerer(), FakeGrader(), gw).run()
        self.assertTrue(all(r["failure_reason"] == "gateway_denied:topic_isolated" for r in rec["results"]))
        rec2 = be.BenchEngine(cfg(modes=["knowledge"]), FakeAnswerer(), FakeGrader(), None).run()
        self.assertEqual(rec2["results"][0]["failure_reason"], "no_gateway_or_topic")
        rec3 = be.BenchEngine(cfg(modes=["skill"], skill_ids=["SK-404"]), FakeAnswerer(), FakeGrader(), None, {}).run()
        self.assertTrue(rec3["results"][0]["failure_reason"].startswith("skill_missing"))
        rec4 = be.BenchEngine(cfg(), FakeAnswerer(fail_on="FQ-1"), FakeGrader()).run()
        self.assertEqual(rec4["results"][0]["failure_reason"], "answerer_error:TimeoutError")
        self.assertEqual(rec4["results"][1]["status"], "graded")
        self.assertEqual(len(rec4["failures"]), 1)


class TestBudget(unittest.TestCase):
    def test_default_cap_zero_blocks_paid_calls(self):
        a = FakeAnswerer()
        rec = be.BenchEngine(cfg(price_in_per_1k=0.01), a, FakeGrader()).run()
        self.assertEqual(a.requests, [])
        self.assertEqual(rec["status"], "stopped_budget")
        self.assertTrue(all(r["status"] == "skipped_budget" for r in rec["results"]))

    def test_actual_cost_over_cap_stops(self):
        a = FakeAnswerer(cost=0.01)
        rec = be.BenchEngine(cfg(modes=["baseline", "skill"], cost_cap_usd=0.015), a, FakeGrader(), None, SKILLS).run()
        self.assertEqual(len(a.requests), 2)
        self.assertEqual(rec["status"], "stopped_budget")
        self.assertEqual([r["status"] for r in rec["results"]], ["graded", "graded", "skipped_budget", "skipped_budget"])
        self.assertAlmostEqual(rec["cost"]["cost_usd"], 0.02)
        self.assertEqual(rec["summary"]["baseline"]["skipped_budget"], 1)

    def test_token_priced_cost(self):
        rec = be.BenchEngine(cfg(price_in_per_1k=0.001, price_out_per_1k=0.002, cost_cap_usd=10, max_output_tokens=10),
                             _NoCostAnswerer(), FakeGrader()).run()
        self.assertAlmostEqual(rec["cost"]["cost_usd"], 2 * (10 * 0.001 + 5 * 0.002) / 1000)


class _NoCostAnswerer(FakeAnswerer):
    def answer(self, req):
        out = super().answer(req)
        out["usage"].pop("cost_usd")
        return out


class TestBenchConfig(unittest.TestCase):
    def test_load_and_verify(self):
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(QPATH, os.path.join(d, "q.jsonl"))
            shutil.copy(RPATH, os.path.join(d, "r.jsonl"))
            p = os.path.join(d, "bench.json")
            with open(p, "w", encoding="utf-8") as fh:
                json.dump({"questions_path": "q.jsonl", "questions_sha256": sha256_file(QPATH),
                           "rubric_path": "r.jsonl", "rubric_sha256": sha256_file(RPATH), "model": "m"}, fh)
            c = be.load_bench_config(p)
            self.assertEqual(c.questions_path, os.path.join(d, "q.jsonl"))
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(be.main(["verify", p]), 0)
                self.assertEqual(be.main(["hash", QPATH]), 0)
            self.assertIn(sha256_file(QPATH), buf.getvalue())
            with mock.patch.dict(os.environ, {be.BENCH_ENV: p}):
                self.assertEqual(be.load_bench_config().model, "m")
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(be.BENCH_ENV, None)
            with self.assertRaises(be.BenchIntegrityError):
                be.load_bench_config()


if __name__ == "__main__":
    unittest.main()
