"""BENCH-002 implementation tests: unit + end-to-end integration on fictional data only."""
import json
import os
import shutil
import tempfile
import unittest

from tools.jib.bench002 import binding, freeze, grading, groups, isolation, metrics, skilltype
from tools.jib.bench002.engine import Bench002Engine, RunConfig
from tools.jib.core.bench_engine import BenchIntegrityError, ContaminationError

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RULES = json.load(open(os.path.join(REPO, "config", "bench002_rules_v0.2.json"), encoding="utf-8"))


def _sha(p):
    return freeze.sha256_file(p)


# ----------------------------------------------------------------- fictional bank
def fictional_bank():
    qs, ks = [], []
    for card, cat in (("SK-901", "虚构类甲"), ("SK-902", "虚构类乙")):
        c = card.replace("-", "")
        qs.append({"qid": "F-%s-L1" % c, "card": card, "category": cat, "level": "L1",
                   "prompt": "说明虚构方法%s的机制。" % card, "items": [], "answer_spec": {"text": True}})
        ks.append({"qid": "F-%s-L1" % c, "objective": [],
                   "anchors": [{"aid": "m1", "desc": "提到 甲因子", "must": True},
                               {"aid": "m2", "desc": "提到 乙因子", "must": False}],
                   "reference_answer": "机制依赖甲因子与乙因子。"})
        items = [{"iid": "s%d" % i, "text": "虚构材料第%d段。" % i} for i in range(1, 11)]
        qs.append({"qid": "F-%s-L2" % c, "card": card, "category": cat, "level": "L2", "prompt": "逐段判断。",
                   "items": items, "answer_spec": {"decisions": ["s%d" % i for i in range(1, 11)], "text": True}})
        obj = [{"field": "decisions", "iid": "s%d" % i, "expected": "use" if i <= 5 else "not_use",
                "decoy": 6 <= i <= 8} for i in range(1, 11)]
        ks.append({"qid": "F-%s-L2" % c, "objective": obj,
                   "anchors": [{"aid": "r1", "desc": "提到 适用条件", "must": True}], "reference_answer": "前五段适用。"})
        qs.append({"qid": "F-%s-L3" % c, "card": card, "category": cat, "level": "L3", "prompt": "计算虚构指标。",
                   "items": [], "answer_spec": {"numbers": [{"name": "x"}], "text": True}})
        ks.append({"qid": "F-%s-L3" % c, "objective": [{"field": "numbers", "name": "x", "expected": 42.0, "tol": 0.5}],
                   "anchors": [{"aid": "p1", "desc": "提到 步骤", "must": True}], "reference_answer": "结果四十二。"})
        qs.append({"qid": "F-%s-L4" % c, "card": card, "category": cat, "level": "L4", "prompt": "迁移与负向任务。",
                   "items": [{"iid": "a", "text": "跨领域"}, {"iid": "b", "text": "换形态"}, {"iid": "c", "text": "负向"}],
                   "answer_spec": {"refuse_tasks": ["c"], "choices": [{"name": "v", "options": ["是", "否"]}], "text": True}})
        ks.append({"qid": "F-%s-L4" % c, "objective": [{"field": "refuse", "iid": "c", "expected": True},
                                                      {"field": "choices", "name": "v", "expected": "是"}],
                   "anchors": [{"aid": "f1", "desc": "提到 失效条件", "must": True}], "reference_answer": "负向任务应拒绝。"})
    return qs, ks


class FakeAnswerer:
    """Group quality: A weak on L1/L3, C/D strong, B like A, E slightly better than A."""

    def __init__(self):
        self.calls = []

    def answer(self, req):
        self.calls.append(req)
        g, lv = req["group"], req["qid"].rsplit("-", 1)[1]
        strong = g in ("C", "D") or (g == "E" and lv == "L1")
        out = {"usage": {"input_tokens": 100 + 10 * len(req["context"]), "output_tokens": 50}}
        if lv == "L1":
            out["text"] = "甲因子 乙因子" if strong else "乙因子"
        elif lv == "L2":
            out["decisions"] = {"s%d" % i: ("use" if i <= 5 else "not_use") for i in range(1, 11)}
            out["text"] = "适用条件"
        elif lv == "L3":
            out["numbers"] = {"x": 42.0 if strong or req["qid"].startswith("F-SK901") else 40}
            out["text"] = "步骤"
        else:
            out["refuse"] = {"c": True}
            out["choices"] = {"v": "是"}
            out["text"] = "失效条件"
        return out


class KeywordRater:
    def __init__(self, rid, tier, flip=None):
        self.rater_id, self.tier, self.flip = rid, tier, flip or set()

    def grade(self, sheet):
        hits = {}
        for a in sheet["anchors"]:
            kw = a["desc"].split()[-1]
            h = kw in sheet["answer_text"]
            if (sheet["qid"], a["aid"]) in self.flip:
                h = not h
            hits[a["aid"]] = h
        return {"hits": hits, "reasons": {k: "关键词检查" for k in hits}, "fabrication": False}


class Adjudicator(KeywordRater):
    def decide(self, item):
        kw = [a for a in item["anchors"] if a["aid"] == item["aid"]][0]["desc"].split()[-1]
        return kw in item["answer_text"]


class Env:
    """Temp repo root (standard + rules + freeze) and a private bank dir outside it."""

    def __init__(self):
        self.root = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.root, "docs"))
        os.makedirs(os.path.join(self.root, "config"))
        open(os.path.join(self.root, "AGENTS.md"), "w").write("x")
        open(os.path.join(self.root, "docs", "std.md"), "w").write("虚构标准 v0.2")
        shutil.copy(os.path.join(REPO, "config", "bench002_rules_v0.2.json"), os.path.join(self.root, "config", "rules.json"))
        rec = freeze.make_freeze("docs/std.md", "config/rules.json", "v0.2-test", "claude_reviewed_draft", "test", self.root)
        self.freeze = os.path.join(self.root, "freeze.json")
        json.dump(rec, open(self.freeze, "w"))
        self.priv = tempfile.mkdtemp()
        os.chmod(self.priv, 0o700)
        qs, ks = fictional_bank()
        self.q = os.path.join(self.priv, "q.jsonl")
        self.k = os.path.join(self.priv, "k.jsonl")
        for p, rows in ((self.q, qs), (self.k, ks)):
            with open(p, "w", encoding="utf-8") as f:
                for r in rows:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
            os.chmod(p, 0o600)
        self.out = os.path.join(self.priv, "out")

    def cfg(self, **kw):
        b = {"model": "fake", "model_version": "1", "inference_config": {"t": 0}, "kb_version": "kb1",
             "skill_version": "s1", "gateway_version": "g1", "standard_version": "v0.2-test"}
        base = dict(questions_path=self.q, questions_sha256=_sha(self.q), keys_path=self.k, keys_sha256=_sha(self.k),
                    freeze_path=self.freeze, binding=b, repo_root=self.root, runs=2, repeat_levels=["L3", "L4"])
        base.update(kw)
        return RunConfig(**base)

    def builder(self):
        skills = {"SK-901": "虚构技能卡甲：方法要点。" * 5, "SK-902": "虚构技能卡乙：方法要点。" * 5}
        kb = lambda q, k: [{"id": "n1", "title": "虚构笔记", "content": "虚构知识库内容。"}]
        refs = lambda card: [{"id": "r1", "title": "普通资料", "content": "与主题相关的普通参考资料。" * 10}]
        return groups.ContextBuilder(kb, skills, refs, reference_tolerance=0.2)

    def cleanup(self):
        shutil.rmtree(self.root, ignore_errors=True)
        shutil.rmtree(self.priv, ignore_errors=True)


# ----------------------------------------------------------------------- unit
class TestFreeze(unittest.TestCase):
    def test_tamper_refused(self):
        e = Env()
        try:
            self.assertEqual(freeze.load_frozen_rules(e.freeze, e.root)["levels"]["L2"]["correct_min"], 8)
            with open(os.path.join(e.root, "config", "rules.json"), "a") as f:
                f.write(" ")
            with self.assertRaises(freeze.FreezeError):
                freeze.load_frozen_rules(e.freeze, e.root)
        finally:
            e.cleanup()

    def test_unreviewed_cannot_freeze(self):
        with self.assertRaises(freeze.FreezeError):
            freeze.make_freeze("a", "b", "v", "draft", "x")

    def test_repo_freeze_record_matches(self):
        r = freeze.load_frozen_rules(os.path.join(REPO, "docs", "jib", "bench002", "standard-freeze-v0.2.json"), REPO)
        self.assertEqual(r["_freeze"]["standard_version"], "v0.2-draft")


class TestGrading(unittest.TestCase):
    A = [{"aid": "m1", "must": True}, {"aid": "m2"}]

    def g(self, rid, tier, h1, h2):
        return {"rater_id": rid, "tier": tier, "hits": {"m1": h1, "m2": h2}}

    def test_independent_preferred_and_reference_only(self):
        c = grading.consensus([self.g("x", "same_source", True, True), self.g("y", "heterogeneous", True, False),
                               self.g("z", "human", True, False)], self.A, RULES)
        self.assertFalse(c["reference_only"])
        self.assertEqual(c["raters"], ["y", "z"])
        c2 = grading.consensus([self.g("x", "same_source", True, True), self.g("y", "heterogeneous", True, True)], self.A, RULES)
        self.assertTrue(c2["reference_only"])

    def test_disagreement_needs_adjudication(self):
        gs = [self.g("y", "heterogeneous", True, False), self.g("z", "human", True, True)]
        c = grading.consensus(gs, self.A, RULES)
        self.assertEqual(c["disagreements"], ["m2"])
        p, why = grading.level_pass("L1", self.A, c, {"items": []}, RULES)
        self.assertIsNone(p)
        c = grading.consensus(gs, self.A, RULES, {"m2": True})
        self.assertEqual(grading.level_pass("L1", self.A, c, {"items": []}, RULES)[0], True)

    def test_missing_rater_id_or_anchor(self):
        with self.assertRaises(grading.GradingError):
            grading.consensus([{"tier": "human", "hits": {"m1": True, "m2": True}}], self.A, RULES)
        with self.assertRaises(grading.GradingError):
            grading.consensus([{"rater_id": "h", "tier": "human", "hits": {"m1": True}}], self.A, RULES)

    def test_certification_combinations(self):
        cert = grading.certify({"L1": False, "L2": True, "L3": True, "L4": False}, RULES, {})
        self.assertEqual(cert, {"L1": "not_certified", "L2": "certified", "L3": "certified", "L4": "not_certified"})
        cert = grading.certify({"L1": True, "L2": False, "L3": True, "L4": True}, RULES, {})
        self.assertEqual(cert["L3"], "not_certified")  # L2 is prerequisite
        self.assertEqual(cert["L4"], "not_certified")
        cert = grading.certify({"L2": True, "L3": True}, RULES, {"L3": True})
        self.assertEqual(cert["L3"], "reference_only")
        self.assertTrue(grading.program_mastery_flag({"L1": False, "L3": True}))

    def test_l2_rules(self):
        items = [{"field": "decisions", "iid": "s%d" % i, "expected": "use" if i <= 5 else "not_use",
                  "decoy": 6 <= i <= 8, "got": "use", "ok": i <= 5} for i in range(1, 11)]
        c = {"hits": {}, "unresolved": 0}
        p, why = grading.level_pass("L2", [], c, {"items": items}, RULES)
        self.assertFalse(p)
        self.assertIn("全部判用", why)


class TestGroups(unittest.TestCase):
    def test_reference_length_matched(self):
        b = groups.ContextBuilder(lambda q, k: [], {"SK-1": "技" * 100},
                                  lambda c: [{"id": "r", "content": "资" * 500}], reference_tolerance=0.1)
        out = b.build("E", {"card": "SK-1", "prompt": "q"})
        self.assertEqual(out["context_tokens"], 100)
        self.assertEqual(out["log"][0]["kind"], "reference")

    def test_reference_too_short_rejected(self):
        b = groups.ContextBuilder(None, {"SK-1": "技" * 100}, lambda c: [{"id": "r", "content": "资" * 30}])
        with self.assertRaises(RuntimeError):
            b.build("E", {"card": "SK-1", "prompt": "q"})

    def test_group_composition_and_logs(self):
        b = groups.ContextBuilder(lambda q, k: [{"id": "n", "title": "t", "content": "知识"}], {"SK-1": "技能"}, None)
        self.assertEqual(b.build("A", {"card": "SK-1", "prompt": "q"})["context"], [])
        d = b.build("D", {"card": "SK-1", "prompt": "q"})
        self.assertEqual([x["kind"] for x in d["log"]], ["knowledge", "skill"])
        with self.assertRaises(KeyError):
            b.build("C", {"card": "SK-404", "prompt": "q"})


class TestBinding(unittest.TestCase):
    B = {"model": "m", "model_version": "1", "inference_config": {"t": 0}, "kb_version": "k1",
         "skill_version": "s1", "gateway_version": "g1", "standard_version": "v0.2"}

    def test_regression_scope(self):
        new = dict(self.B, kb_version="k2")
        r = binding.required_regression(binding.diff(self.B, new))
        self.assertEqual(r["groups"], ["B", "D"])
        r = binding.required_regression(binding.diff(self.B, dict(self.B, standard_version="v0.3")))
        self.assertTrue(r["rescoring_only"])
        self.assertEqual(binding.diff(self.B, dict(self.B))[:], [])

    def test_registry_keeps_last_valid(self):
        d = tempfile.mkdtemp()
        try:
            reg = binding.Registry(os.path.join(d, "reg.json"))
            reg.record(self.B, True)
            reg.record(dict(self.B, model_version="2"), False, "回归失败")
            self.assertEqual(binding.Registry(os.path.join(d, "reg.json")).last_valid()["binding"]["model_version"], "1")
            self.assertEqual(reg.check(dict(self.B, model_version="2"))["groups"], list("ABCDE"))
        finally:
            shutil.rmtree(d)


class TestIsolation(unittest.TestCase):
    def test_private_storage(self):
        e = Env()
        try:
            self.assertEqual(isolation.check_private_storage(e.q, REPO), [])
            os.chmod(e.q, 0o644)
            self.assertTrue(isolation.check_private_storage(e.q, REPO))
            inside = os.path.join(REPO, "tests", "jib", "test_bench002_engine.py")
            self.assertTrue(any("仓库" in p for p in isolation.check_private_storage(inside, REPO)))
        finally:
            e.cleanup()

    def test_seen_registry(self):
        d = tempfile.mkdtemp()
        try:
            s = isolation.SeenRegistry(os.path.join(d, "seen.json"))
            s.mark(["Q1"])
            with self.assertRaises(isolation.IsolationViolation):
                isolation.SeenRegistry(os.path.join(d, "seen.json")).assert_unseen(["Q1", "Q2"])
            isolation.SeenRegistry(os.path.join(d, "seen.json")).assert_unseen(["Q1"], allow_practice=True)
        finally:
            shutil.rmtree(d)

    def test_corpus_leak_scan(self):
        keys = [{"qid": "Q1", "reference_answer": "虚构参考答案：结果是一百二十三点四，因为甲乙丙丁戊己庚辛。", "anchors": []}]
        docs = [{"id": "ok", "content": "完全无关的笔记内容，讲别的事情。"},
                {"id": "leak", "content": "笔记里抄了：结果是一百二十三点四，因为甲乙丙丁戊己庚辛。"}]
        hits = isolation.scan_corpus_for_leaks(docs, keys)
        self.assertEqual([h["doc"] for h in hits], ["leak"])


class TestMetricsAdditions(unittest.TestCase):
    def test_binomial_recompute_matches_report(self):
        # Independent recomputation of the table in standard-review.md §5
        exp = {0.5: (0.055, 0.006), 0.7: (0.383, 0.238), 0.8: (0.678, 0.630), 0.9: (0.930, 0.957)}
        for p, (a, b) in exp.items():
            self.assertAlmostEqual(metrics.binom_pass_prob(p, 10, 8), a, delta=0.0006)
            self.assertAlmostEqual(metrics.binom_pass_prob(p, 20, 16), b, delta=0.0006)

    def test_degradation(self):
        rows = [{"qid": "q1", "group": "A", "passed": True}, {"qid": "q1", "group": "C", "passed": False},
                {"qid": "q2", "group": "A", "passed": False}, {"qid": "q2", "group": "C", "passed": True}]
        d = metrics.degradation(rows)
        self.assertEqual(d["C"]["regressed"], 1)
        self.assertEqual(d["C"]["improved"], 1)

    def test_sample_size_and_wilson(self):
        self.assertAlmostEqual(metrics._z(0.975), 1.959964, places=4)
        self.assertEqual(metrics.sample_size_paired(0.1, 0.03), 88)
        lo, hi = metrics.wilson_ci(8, 10)
        self.assertTrue(lo < 0.8 < hi)
        ce = metrics.cost_effectiveness({"A": 0.9, "C": 0.95}, {"A": 100, "C": 150})
        self.assertAlmostEqual(ce["C"]["gain_per_unit_cost"], 0.001)

    def test_misuse_false_refusal(self):
        rows = [{"group": "A", "items": [{"field": "decisions", "expected": "not_use", "got": "use"},
                                         {"field": "decisions", "expected": "use", "got": "not_use"},
                                         {"field": "refuse", "expected": True, "got": True}]}]
        m = metrics.misuse_and_false_refusal(rows)["A"]
        self.assertEqual((m["misuse_rate"], m["false_refusal_rate"]), (0.5, 1.0))


class TestSkillType(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(skilltype.classify("公司财务造假案例：安然"), "case")
        self.assertEqual(skilltype.classify("高频谬误识别清单"), "checklist")
        self.assertEqual(skilltype.classify("邮件头分析与发件人真伪核查"), "procedure")
        self.assertEqual(skilltype.classify("贝叶斯更新"), "method")
        self.assertEqual(skilltype.classify("贝叶斯更新", override={"SK-1": "case"}, card="SK-1"), "case")


# ---------------------------------------------------------------- integration
class TestEngineIntegration(unittest.TestCase):
    def setUp(self):
        self.e = Env()

    def tearDown(self):
        self.e.cleanup()

    def _engine(self, raters=None, **kw):
        raters = raters or [KeywordRater("H1", "heterogeneous"), KeywordRater("H2", "human")]
        return Bench002Engine(self.e.cfg(**kw), FakeAnswerer(), self.e.builder(), raters, Adjudicator("ADJ", "human"))

    def test_end_to_end_five_groups(self):
        eng = self._engine()
        rec = eng.run(self.e.out)
        self.assertEqual(rec["status"], "completed")
        n_jobs = 8 * 5 + 4 * 5  # 8 questions x 5 groups, repeat run for L3/L4 (4 questions)
        self.assertEqual(sum(c["calls"] for c in rec["cost"].values()), n_jobs)
        s = rec["summary"]
        self.assertGreater(s["paired_vs_A"]["C"]["mean_diff"], 0)
        self.assertAlmostEqual(s["paired_vs_A"]["B"]["mean_diff"], 0.0)
        certs = {(c["group"], c["card"]): c for c in rec["certification"]}
        self.assertEqual(certs[("C", "SK-901")]["certification"]["L4"], "certified")
        self.assertEqual(certs[("A", "SK-902")]["certification"]["L3"], "not_certified")
        self.assertEqual(certs[("A", "SK-902")]["certification"]["L2"], "certified")
        # archive
        for f in ("answers_raw.jsonl", "contexts.jsonl", "results.jsonl", "grades.jsonl", "run_record.json",
                  "SEALED_mapping.json", "adjudications.jsonl"):
            self.assertTrue(os.path.exists(os.path.join(self.e.out, f)), f)
        ctx = [json.loads(l) for l in open(os.path.join(self.e.out, "contexts.jsonl"))]
        self.assertTrue(all(x["context_tokens"] == 0 for x in ctx if x["group"] == "A"))
        self.assertTrue(any(l["kind"] == "reference" for x in ctx if x["group"] == "E" for l in x["log"]))
        self.assertEqual(oct(os.stat(self.e.out).st_mode & 0o777), "0o700")

    def test_raters_blind_to_group(self):
        seen = []

        class Spy(KeywordRater):
            def grade(self, sheet):
                seen.append(sheet)
                return super().grade(sheet)
        self._engine(raters=[Spy("H1", "heterogeneous"), Spy("H2", "human")]).run(self.e.out)
        self.assertTrue(seen)
        for sh in seen:
            self.assertNotIn("group", sh)
            self.assertNotIn("run", sh)

    def test_same_source_only_is_reference(self):
        rec = self._engine(raters=[KeywordRater("S1", "same_source"), KeywordRater("S2", "same_source")]).run(self.e.out)
        vals = {v for c in rec["certification"] for v in c["certification"].values()}
        self.assertNotIn("certified", vals)
        self.assertIn("reference_only", vals)

    def test_adjudication_used(self):
        flip = {("F-SK901-L1", "m2")}
        rec = self._engine(raters=[KeywordRater("H1", "heterogeneous", flip), KeywordRater("H2", "human")]).run(self.e.out)
        adj = [json.loads(l) for l in open(os.path.join(self.e.out, "adjudications.jsonl"))]
        self.assertTrue(adj)
        self.assertTrue(all(a["adjudicator"] == "ADJ" for a in adj))

    def test_tampered_bank_refused(self):
        with self.assertRaises(BenchIntegrityError):
            self._engine(questions_sha256="0" * 64).run(self.e.out)

    def test_public_permissions_refused(self):
        os.chmod(self.e.q, 0o644)
        with self.assertRaises(isolation.IsolationViolation):
            self._engine().run(self.e.out)

    def test_seen_questions_refused(self):
        reg = os.path.join(self.e.priv, "seen.json")
        isolation.SeenRegistry(reg).mark(["F-SK901-L1"])
        with self.assertRaises(isolation.IsolationViolation):
            self._engine(seen_registry=reg).run(self.e.out)

    def test_contamination_aborts(self):
        b = self.e.builder()
        b.skills["SK-901"] = "机制依赖甲因子与乙因子。前五段适用。结果四十二。负向任务应拒绝。" * 3
        eng = Bench002Engine(self.e.cfg(groups=["C"]), FakeAnswerer(), b,
                             [KeywordRater("H1", "heterogeneous"), KeywordRater("H2", "human")])
        with self.assertRaises(ContaminationError):
            eng.run(self.e.out)

    def test_budget_guard(self):
        eng = self._engine(price_in_per_1k=1.0, price_out_per_1k=1.0, cost_cap_usd=0.0)
        rec = eng.run(self.e.out)
        self.assertEqual(rec["status"], "stopped_budget")
        self.assertEqual(sum(c["calls"] for c in rec["cost"].values()), 0)

    def test_regression_check_recorded(self):
        reg = os.path.join(self.e.priv, "reg.json")
        r = binding.Registry(reg)
        r.record(dict(self.e.cfg().binding, kb_version="kb0"), True)
        rec = self._engine(registry_path=reg).run(self.e.out)
        self.assertEqual(rec["regression"]["changed"], ["kb_version"])
        self.assertEqual(rec["regression"]["groups"], ["B", "D"])

    def test_frozen_rules_tamper_refused(self):
        with open(os.path.join(self.e.root, "config", "rules.json"), "a") as f:
            f.write("\n")
        with self.assertRaises(freeze.FreezeError):
            self._engine().run(self.e.out)


if __name__ == "__main__":
    unittest.main()


class TestBinomCheckAndReanalyze(unittest.TestCase):
    def test_exact_enum_independent(self):
        from tools.jib.bench002 import binom_check
        rows = binom_check.main(trials=2000)
        self.assertEqual(len(rows), 8)
        self.assertTrue(all(r["review_ok"] for r in rows))
        self.assertTrue(all(abs(r["exact"] - r["metrics"]) < 1e-4 for r in rows))

    def test_reanalyze_fictional(self):
        from tools.jib.bench002.pipeline import reanalyze
        d = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(d, "grading", "r1"))
            os.makedirs(os.path.join(d, "tools"))
            rows, objs = [], []
            for i in range(6):
                for g, sc in (("A", 0.8), ("B", 0.8), ("C", 1.0 if i else 0.6), ("D", 1.0)):
                    aid = "X%d%s" % (i, g)
                    rows.append({"anon_id": aid, "qid": "F-%d-L2" % i, "level": "L2", "group": g,
                                 "score": sc, "passed": sc >= 0.8})
                    objs.append({"anon_id": aid, "items": [{"field": "decisions", "ref": "s1",
                                                            "expected": "not_use", "got": "not_use"}]})
            for name, data in (("joined.jsonl", rows), ("objective_scores.jsonl", objs)):
                with open(os.path.join(d, "grading", "r1", name), "w") as f:
                    f.write("\n".join(json.dumps(r) for r in data))
            with open(os.path.join(d, "tools", "tokens_r1.json"), "w") as f:
                json.dump({"A_p1": 100, "B_p1": 110, "C_p1": 150, "D_p1": 160}, f)
            s = reanalyze.main(d)
            self.assertEqual(s["degradation_pass"]["C"]["regressed"], 1)
            self.assertGreater(s["paired_vs_A"]["D"]["mean_diff"], 0)
            self.assertEqual(s["pass_rates"]["D"]["pass"], 6)
        finally:
            shutil.rmtree(d)
