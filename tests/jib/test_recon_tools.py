import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest

from tools.jib.recon import asset_audit, budget, claims, consistency, contradictions, model, review, timeliness
from tools.jib.recon.report import render

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

WIRE = "Harbor Foods will close its Geelong plant in March and move 120 jobs to a new site, the company said in a statement on Monday."

CASE = {
    "question": "虚构公司 Harbor Foods 是否会关闭 Geelong 工厂？",
    "decision": "是否继续向该工厂供货",
    "as_of": "2026-12-01",
    "budget": {"max_steps": 10, "saturation_steps": 2},
    "sources": [
        {"id": "S1", "publisher": "Wire A", "url": "https://www.wire-a.example/news/1?utm_source=x", "published": "2026-11-20",
         "reliability": "B", "text": WIRE},
        {"id": "S2", "publisher": "Paper B", "url": "https://paper-b.example/a", "published": "2026-11-21",
         "reliability": "C", "text": WIRE + " Shares were flat."},
        {"id": "S3", "publisher": "Council minutes", "url": "https://council.example/m", "published": "2026-11-25",
         "reliability": "A", "text": "Planning permit for site rehabilitation lodged by Harbor Foods."},
        {"id": "S4", "publisher": "Forum post", "url": "https://forum.example/t/9", "published": "2025-01-10",
         "reliability": "F", "text": "someone says the plant is expanding"},
        {"id": "S5", "publisher": "Blog C", "url": "https://blog-c.example/p", "published": "2026-11-22",
         "reliability": "D", "cites": ["S1"], "text": "Short note."},
    ],
    "hypotheses": [{"id": "H1", "text": "关闭"}, {"id": "H2", "text": "扩产"}],
    "evidence": [
        {"id": "E1", "source": "S1", "claim": "公司声明称 3 月关闭工厂", "kind": "reported", "supports": ["H1"],
         "subject": "Geelong 岗位迁移数", "value": 120},
        {"id": "E2", "source": "S2", "claim": "公司声明称 3 月关闭工厂", "supports": ["H1"]},
        {"id": "E3", "source": "S3", "claim": "2026-11-25 提交场地修复规划许可", "kind": "fact", "supports": ["H1"]},
        {"id": "E4", "source": "S4", "claim": "工厂可能扩产", "kind": "fact", "supports": ["H2"], "contradicts": ["H1"]},
        {"id": "E5", "source": "S5", "claim": "迁移岗位 150 个", "kind": "reported", "subject": "Geelong 岗位迁移数", "value": 150},
    ],
    "conclusions": [
        {"id": "C1", "text": "工厂肯定会在 3 月关闭", "confidence": "high", "evidence": ["E1", "E2", "E5"]},
        {"id": "C2", "text": "工厂将关闭", "confidence": "moderate", "evidence": ["E1", "E3"]},
    ],
    "log": [
        {"step": 1, "action": "search", "new_evidence": ["E1"], "conclusion_changed": True},
        {"step": 2, "action": "search", "new_evidence": ["E2"]},
        {"step": 3, "action": "search", "new_evidence": ["E5"]},
        {"step": 4, "action": "search", "new_evidence": []},
    ],
    "gaps": ["未取得公司官网原始声明"],
}


def fresh():
    c = copy.deepcopy(CASE)
    model.register(c)
    return c


class TestModel(unittest.TestCase):
    def test_canonical_url(self):
        self.assertEqual(model.canonical_url("http://www.x.com/a/?utm_source=q&id=2"), "https://x.com/a?id=2")
        self.assertEqual(model.canonical_url("https://m.x.com/a/amp"), "https://x.com/a")

    def test_ids_stable_and_remapped(self):
        c1, c2 = fresh(), fresh()
        self.assertEqual([e["id"] for e in c1["evidence"]], [e["id"] for e in c2["evidence"]])
        self.assertTrue(all(e["source"].startswith("SRC-") for e in c1["evidence"]))
        self.assertTrue(c1["sources"][4]["cites"][0].startswith("SRC-"))
        model.register(c1)  # idempotent
        self.assertEqual([e["id"] for e in c1["evidence"]], [e["id"] for e in c2["evidence"]])

    def test_same_claim_same_source_is_duplicate(self):
        c = copy.deepcopy(CASE)
        c["evidence"].append(dict(c["evidence"][0]))
        model.register(c)
        self.assertIn("duplicate_of", c["evidence"][-1])

    def test_independence_groups(self):
        c = fresh()
        g = model.independence_groups(c)
        s = [x["id"] for x in c["sources"]]
        self.assertEqual(g[s[0]], g[s[1]])       # syndicated copy
        self.assertEqual(g[s[0]], g[s[4]])       # citation
        self.assertNotEqual(g[s[0]], g[s[2]])
        self.assertEqual(len(set(g.values())), 3)


class TestClaims(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(claims.classify("工厂可能扩产"), "speculation")
        self.assertEqual(claims.classify("这说明公司在收缩"), "inference")
        self.assertEqual(claims.classify("据公司称将裁员"), "reported")
        self.assertEqual(claims.classify("公司声明称 3 月关闭工厂"), "reported")
        self.assertEqual(claims.classify("2026 年营收 3.2 亿元"), "fact")

    def test_flags_fact_misuse(self):
        c = fresh()
        types = {i["type"] for i in claims.check_kinds(c)}
        self.assertIn("事实标注存疑", types)
        self.assertIn("低可靠来源的事实", types)
        e2 = c["evidence"][1]
        self.assertTrue(e2.get("kind_auto"))

    def test_plain_rule_statement_not_flagged(self):
        c = {"sources": [{"id": "S1", "url": "https://reg.example/q", "reliability": "A"}],
             "evidence": [{"id": "E1", "source": "S1", "kind": "fact", "claim": "许可证按门店分别核发，分店需单独申请"}]}
        model.register(c)
        self.assertEqual(claims.check_kinds(c), [])


class TestContradictionTimeliness(unittest.TestCase):
    def test_ledger(self):
        c = fresh()
        led = contradictions.update_ledger(c)
        kinds = {x["kind"] for x in led}
        self.assertEqual(kinds, {"数值冲突", "假设证据相反"})
        n = len(led)
        contradictions.update_ledger(c)
        self.assertEqual(len(c["contradictions"]), n)
        contradictions.resolve(c, led[0]["id"], "以公司原始声明为准")
        self.assertEqual(len(contradictions.open_items(c)), n - 1)
        with self.assertRaises(ValueError):
            contradictions.resolve(c, led[1]["id"], " ")

    def test_age(self):
        c = fresh()
        res = {r["evidence"]: r for r in timeliness.check(c)}
        e4 = c["evidence"][3]["id"]
        e3 = c["evidence"][2]["id"]
        self.assertEqual(res[e4]["status"], "过期")
        self.assertEqual(res[e3]["status"], "有效")
        self.assertEqual(res[e3]["date_from"], "source")   # evidence.date > source.published > claim text


class TestConsistency(unittest.TestCase):
    def test_false_certainty_and_double_count(self):
        c = fresh()
        claims.check_kinds(c)
        timeliness.check(c)
        contradictions.update_ledger(c)
        iss = consistency.check(c)
        c1 = {i["type"] for i in iss if i["conclusion"] == "C1"}
        self.assertIn("虚假确定性", c1)
        self.assertIn("重复计权风险", c1)
        self.assertIn("忽略矛盾证据", c1)
        against = next(i["detail"] for i in iss if i["conclusion"] == "C1" and i["type"] == "忽略矛盾证据")
        self.assertEqual(against, [c["evidence"][3]["id"]])   # only the opposing item, not the council record
        c2 = {i["type"] for i in iss if i["conclusion"] == "C2"}
        self.assertNotIn("虚假确定性", c2)

    def test_over_caution(self):
        c = {"as_of": "2026-12-01", "sources": [
            {"id": f"S{i}", "publisher": f"P{i}", "url": f"https://p{i}.example/x", "published": "2026-11-30",
             "reliability": "B", "text": ["Plant output halted per regulator filing dated late November.",
                                          "Local union confirms all shifts cancelled at the factory site.",
                                          "Satellite heat signature shows furnaces cold since mid month."][i]}
            for i in range(3)],
            "evidence": [{"id": f"E{i}", "source": f"S{i}", "claim": f"2026-11-30 记录 {i} 显示已停产", "kind": "fact"}
                         for i in range(3)],
            "conclusions": [{"id": "C1", "text": "已停产", "confidence": "low", "evidence": ["E0", "E1", "E2"]}]}
        model.register(c)
        timeliness.check(c)
        self.assertIn("过度怀疑", {i["type"] for i in consistency.check(c)})

    def test_probability_level(self):
        self.assertEqual(consistency.level(0.9), 3)
        self.assertEqual(consistency.level(0.1), 3)
        self.assertEqual(consistency.level(0.55), 1)
        self.assertEqual(consistency.level("中"), 2)


class TestBudgetReview(unittest.TestCase):
    def test_saturation_stop(self):
        ctl = budget.StopController({"saturation_steps": 2})
        self.assertFalse(ctl.record({"G1"}, True)["stop"])
        self.assertFalse(ctl.record({"G1"}, False)["stop"])
        self.assertTrue(ctl.record(set(), False)["stop"])

    def test_replay_over_analysis(self):
        c = fresh()
        r = budget.replay(c)
        self.assertEqual(r["stop_at"], 3)            # steps 2 and 3 add only the same origin group
        self.assertEqual(r["over_analysis_steps"], 1)

    def test_step_budget(self):
        ctl = budget.StopController({"max_steps": 2, "saturation_steps": 99})
        ctl.record({"a"}, True)
        self.assertIn("步数预算", ctl.record({"b"}, True)["reason"])

    def test_run_all_and_brier(self):
        c = copy.deepcopy(CASE)
        res = review.run_all(c)
        self.assertTrue(res["corrections"])
        self.assertIn("未解决矛盾", res["summary"])
        self.assertEqual(review.brier([{"p": 0.8, "outcome": 1}, {"p": 0.3, "outcome": 0}, {"p": 0.5}]),
                         {"n": 2, "brier": 0.065, "pending": 1})

    def test_report_render(self):
        c = copy.deepcopy(CASE)
        md = render(c)
        for h in ("结论先行", "证据表", "来源独立性", "矛盾证据", "时效问题", "待修正事项", "过程与预算", "信息缺口"):
            self.assertIn(h, md)
        self.assertIn("未通过一致性检查", md)
        self.assertIn("只算一个", md)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "case.json")
            json.dump(CASE, open(p, "w"), ensure_ascii=False)
            r = subprocess.run([sys.executable, "-m", "tools.jib.recon.cli", "check", p, "--write"],
                               cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(r.returncode, 1, r.stderr)
            self.assertIn("corrections", json.loads(r.stdout))
            saved = json.load(open(p))
            cx = saved["contradictions"][0]["id"]
            r = subprocess.run([sys.executable, "-m", "tools.jib.recon.cli", "resolve", p, cx, "核实原始声明"],
                               cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)


class TestAssetAudit(unittest.TestCase):
    def test_stage_and_exec(self):
        body = "【什么时候用】核实来源可信度\n【步骤】\n1. 评级来源\n2. 交叉核实\n3. 判断真伪\n【边界】不适用于…"
        sc = asset_audit.stage_scores("来源可信度评级", body)
        self.assertEqual(asset_audit.map_stages(sc)[0], "S4")
        self.assertEqual(asset_audit.executability(body), "exec")
        self.assertEqual(asset_audit.executability("纯历史叙述"), "theory")
        self.assertEqual(asset_audit.strip_related("正文 SK-001\n【相关技能卡】SK-002"), "正文 SK-001\n")

    def test_relations_theoretical(self):
        P = [{"sid": "A", "stages": ["S5"], "related": ["B"], "body_refs": ["B"],
              "tendency": {"more_doubt": 5, "stop_decide": 0, "more_search": 0, "base_rate": 0}},
             {"sid": "B", "stages": ["S5"], "related": [], "body_refs": [],
              "tendency": {"more_doubt": 0, "stop_decide": 4, "more_search": 0, "base_rate": 0}}]
        rels = asset_audit.relation_matrix(P)
        self.assertTrue(all(r["status"] == "理论" for r in rels))
        self.assertEqual({r["type"] for r in rels}, {"依赖", "潜在冲突"})


if __name__ == "__main__":
    unittest.main()
