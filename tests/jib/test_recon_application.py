"""JIB-RECON-APPLICATION-001: verification V01-V05, project-owned checklist, max_age_days, unified API, feedback.
All data is fictional."""
import copy
import json
import os
import tempfile
import unittest
from pathlib import Path

from tools.jib.recon import api, feedback, gaps, timeliness, verification

REPO = Path(__file__).resolve().parents[2]


def vcase():
    return {
        "sources": [{"id": "S1", "url": "https://agent.example/a", "origin": "interested"},
                    {"id": "S2", "url": "https://registry.example/b", "reliability": "A"},
                    {"id": "S3", "url": "https://developer.example/c", "origin": "subject"}],
        "evidence": [
            {"id": "E1", "source": "S1", "subject": "虚构区中位价", "value": 900, "unit": "千",
             "metric": {"definition": "挂牌价", "period": "2026Q3"}, "claim": "中位价 90 万"},
            {"id": "E2", "source": "S2", "subject": "虚构区中位价", "value": 780, "unit": "千",
             "metric": {"definition": "成交价", "period": "2026Q3"}, "claim": "中位价 78 万"},
            {"id": "E3", "source": "S2", "subject": "虚构区中位价", "value": 760, "unit": "千", "claim": "中位价 76 万"},
            {"id": "E4", "source": "S3", "stage": "已批准", "claim": "开发商称轨道站已批准"},
            {"id": "E5", "source": "S2", "stage": "proposed", "claim": "规划文件列为提议"},
        ],
        "conclusions": [
            {"id": "C1", "text": "轨道站将开工带动房价", "assumes_stage": "开工", "evidence": ["E5"]},
            {"id": "C2", "text": "轨道站已批准", "assumes_stage": "approved", "evidence": ["E4"]},
            {"id": "C3", "text": "明年上涨 10%", "kind": "forecast", "evidence": ["E2"]},
            {"id": "C4", "text": "明年上涨 5%", "kind": "预测", "evidence": ["E2"],
             "drivers": [{"text": "新增供给少", "evidence": ["E5"]}]},
        ],
        "contradictions": [{"id": "X1", "kind": "数值冲突", "subject": "虚构区中位价", "evidence": ["E1", "E2"],
                            "status": "open"}],
    }


class VerificationTests(unittest.TestCase):
    def test_codes(self):
        got = {(i["code"], i["target"]) for i in verification.check(vcase())}
        self.assertIn(("V01", "E1、E2"), got)
        self.assertTrue(any(c == "V02" and "E3" in t for c, t in got))
        self.assertIn(("V03", "C1"), got)        # needs 开工, evidence only 提议
        self.assertIn(("V03", "C2"), got)        # 批准 only from the developer itself
        self.assertIn(("V04", "C3"), got)
        self.assertNotIn(("V04", "C4"), got)     # driver with evidence
        self.assertIn(("V05", "X1"), got)

    def test_clean_and_resolved(self):
        c = vcase()
        c["contradictions"][0]["status"] = "resolved"
        c["conclusions"] = []
        c["evidence"] = c["evidence"][:2]
        c["evidence"][0]["metric"] = dict(c["evidence"][1]["metric"])
        self.assertEqual(verification.check(c), [])

    def test_stage_rank(self):
        self.assertLess(verification.stage_rank("规划"), verification.stage_rank("拨款"))
        self.assertEqual(verification.stage_rank("unknown"), -1)


class ProjectOwnedPieces(unittest.TestCase):
    def test_checklist_path(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "jpis_checklist.json")
            json.dump({"checklists": {"demo": {"items": [{"id": "D1", "kw": "洪水|淹水", "risk": "洪泛区"}]}}},
                      open(p, "w", encoding="utf-8"))
            res = gaps.check({"requirement": {"question": "虚构区是否值得买", "sub_questions": []}}, "demo", p)
            self.assertEqual([r["target"] for r in res if r["code"] == "G4"], ["D1"])
            res = gaps.check({"requirement": {"question": "虚构区洪水风险", "sub_questions": []}}, "demo", p)
            self.assertFalse([r for r in res if r["code"] == "G4"])

    def test_max_age_days(self):
        c = {"as_of": "2026-12-08", "sources": [{"id": "S1"}],
             "evidence": [{"id": "E1", "source": "S1", "date": "2026-11-01", "max_age_days": 14},
                          {"id": "E2", "source": "S1", "date": "2026-11-01", "max_age_days": 60}]}
        st = {a["evidence"]: a["status"] for a in timeliness.check(c)}
        self.assertEqual(st["E1"], "过期")
        self.assertNotEqual(st["E2"], "过期")


class ApiTests(unittest.TestCase):
    def test_registry_covers_18(self):
        keys = {c["key"] for c in api.capabilities()}
        need = {"requirements", "collection_plan", "source_map", "source_reliability", "independence", "dedup",
                "verification", "gaps", "contradictions", "ach", "risk_opportunity", "voi", "cost_control",
                "depth", "judgment", "stopping", "update", "retrospective"}
        self.assertTrue(need <= keys)

    def test_every_capability_envelope_no_mutation(self):
        case = json.load(open(REPO / "docs/jib/recon-brain/trial/case-template.json", encoding="utf-8"))
        orig = copy.deepcopy(case)
        for k in api.CAPS:
            e = api.run(k, case)
            self.assertEqual(e["api_version"], api.API_VERSION)
            self.assertIn(e["status"], ("pass", "issues", "error"), k)
            if e["status"] == "error":
                self.assertEqual(e["error"]["type"], "input_missing", k)
            for i in e["issues"]:
                self.assertEqual(set(i), {"code", "target", "detail", "fix"}, k)
        self.assertEqual(case, orig)

    def test_verification_via_api(self):
        e = api.run("verification", vcase())
        self.assertEqual(e["status"], "issues")
        self.assertTrue({"V01", "V03", "V04", "V05"} <= {i["code"] for i in e["issues"]})

    def test_warnings(self):
        w = api.run("dedup", {"sources": [{"id": "S1", "name": "x"}]})["warnings"]
        self.assertTrue(any("S1" in x for x in w))
        self.assertEqual(api.run("verification", dict(vcase(), as_of="2026-12-08"))["warnings"], [])

    def test_errors(self):
        self.assertEqual(api.run("nope", {})["error"]["type"], "input_invalid")
        self.assertEqual(api.run("ach", [])["error"]["type"], "input_invalid")
        e = api.run("ach", {})
        self.assertEqual(e["error"]["type"], "input_missing")
        self.assertEqual(set(e["error"]["missing"]), {"hypotheses", "evidence"})
        self.assertEqual(api.run("gaps", {}, checklist="x.json")["error"]["type"], "input_missing")
        self.assertEqual(api.run("gaps", {"requirement": {"question": "q"}}, domain="不存在")["error"]["type"],
                         "input_invalid")

    def test_all_and_cli(self):
        r = api.run("all", vcase())
        self.assertEqual([x["capability"] for x in r["results"]], api.STANDARD)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "c.json")
            json.dump(vcase(), open(p, "w", encoding="utf-8"), ensure_ascii=False)
            self.assertEqual(api.main(["run", "verification", p]), 1)
            self.assertEqual(api.main(["run", "ach", p]), 2)
            self.assertEqual(api.main(["list"]), 0)


class FeedbackTests(unittest.TestCase):
    def rec(self, **kw):
        r = feedback.template()
        r.update(kw)
        return r

    def test_add_and_summary(self):
        with tempfile.TemporaryDirectory() as d:
            f = feedback.add(self.rec(), d)
            feedback.add(self.rec(category="over_analysis", capability="stopping", tokens=1200, minutes=30), d)
            feedback.add(self.rec(), d)
            self.assertEqual(oct(f.stat().st_mode & 0o777), "0o600")
            s = feedback.summary("jpis", d)
            self.assertEqual(s["records"], 3)
            self.assertEqual(s["by_category"]["遗漏"], 2)
            self.assertEqual(s["tokens"], 1200)
            self.assertIn(("gaps", "omission"), s["repeated"])

    def test_validation(self):
        self.assertTrue(feedback.validate(self.rec(category="other")))
        self.assertTrue(feedback.validate(self.rec(gap_type="x")))
        self.assertTrue(feedback.validate(self.rec(capability="made_up")))
        self.assertTrue(feedback.validate(self.rec(problem="")))
        self.assertTrue(feedback.validate(self.rec(tokens=-1)))
        self.assertTrue(feedback.validate(self.rec(project="../x")))
        self.assertTrue(feedback.validate(self.rec(evidence="api_key: abc")))
        self.assertTrue(feedback.validate(self.rec(evidence="卡号 4111111111111111")))
        self.assertEqual(feedback.validate(self.rec()), [])

    def test_repo_path_refused(self):
        for p in (str(REPO), str(REPO / "logs"), str(REPO / "tests/../data")):
            with self.assertRaises(ValueError):
                feedback.add(self.rec(), p)
        self.assertFalse((REPO / "logs" / "jpis.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
