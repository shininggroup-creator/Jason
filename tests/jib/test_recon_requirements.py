import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest

from tools.jib.recon import requirements as rq

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def q(i, text, link, ko=False, imp=3, unc=3, cost=2):
    return {"id": f"Q{i}", "text": text, "decision_link": link, "hypotheses": ["是", "否"],
            "indicators": ["登记记录"], "sources": ["官方登记"], "knockout": ko,
            "impact": imp, "uncertainty": unc, "cost": cost}


GOOD = {
    "question": "虚构供应商 A 是否满足签约并预付 30% 的条件",
    "decision": "是否签约预付", "options": ["签约预付", "试单", "放弃"],
    "deadline": "2026-12-31", "as_of": "2026-12-08",
    "sub_questions": [
        q(1, "供应商主体是否真实存续且为生产商", {"签约预付": "否则放弃"}, ko=True, imp=5, unc=4, cost=1),
        q(2, "产品是否已列入目的国认证清单", {"签约预付": "未列入则放弃"}, ko=True, imp=5, unc=3, cost=1),
        q(3, "预付款能否用信用证或托管保障", {"试单": "不能保障则只做试单"}, imp=4, unc=3, cost=1),
        q(4, "目的国同类产品的价格与需求", {"放弃": "无价差则放弃"}, imp=3, unc=2, cost=3),
    ],
    "stop": {"max_steps": 20, "max_sources": 15, "saturation_steps": 3, "sufficient_if": "四问都有两个独立来源"},
}


class RequirementTests(unittest.TestCase):
    def test_good_has_no_issues(self):
        self.assertEqual(rq.check(copy.deepcopy(GOOD)), [])

    def test_plan_puts_knockout_first(self):
        order = [r["id"] for r in rq.plan(GOOD)]
        self.assertEqual(order[:2], ["Q1", "Q2"])
        self.assertEqual(rq.plan(GOOD)[0]["risk"], 20)

    def test_vague_raw_request(self):
        codes = {i["code"] for i in rq.check({"question": "帮我查查这家靠不靠谱", "options": ["做"]})}
        self.assertTrue({"R01", "R02", "R03", "R04", "R10"} <= codes)

    def test_missing_link_indicator_hypothesis_and_duplicate(self):
        r = copy.deepcopy(GOOD)
        r["sub_questions"].append({"id": "Q5", "text": "供应商主体是否真实存续且为生产商吗"})
        codes = {(i["code"], i["target"]) for i in rq.check(r)}
        for c in ("R05", "R06", "R07", "R08", "R15"):
            self.assertIn((c, "Q5"), codes)

    def test_order_flag_when_knockout_listed_late(self):
        r = copy.deepcopy(GOOD)
        r["sub_questions"] = r["sub_questions"][::-1]
        self.assertTrue(any(i["code"] == "R14" for i in rq.check(r)))

    def test_ethics_and_paid_sources(self):
        r = copy.deepcopy(GOOD)
        r["sub_questions"][2]["sources"] = ["冒充客户电话询价"]
        r["sub_questions"][3]["sources"] = ["企查查付费报告"]
        codes = {i["code"] for i in rq.check(r)}
        self.assertIn("R12", codes)
        self.assertIn("R13", codes)
        r["sub_questions"][3]["sources"] = ["企查查付费报告（需 Jason 批准；免费替代：国家企业信用公示系统）"]
        self.assertNotIn("R13", {i["code"] for i in rq.check(r)})

    def test_uncovered_option_and_deadline(self):
        r = copy.deepcopy(GOOD)
        r["options"].append("非独家代理")
        r["deadline"] = "2026-12-01"
        codes = {i["code"] for i in rq.check(r)}
        self.assertIn("R09", codes)
        self.assertIn("R11", codes)

    def test_option_aliases_letter_and_short_form(self):
        r = copy.deepcopy(GOOD)
        r["options"] = ["按原条件签约预付", "小批量试单", "放弃合作"]
        r["sub_questions"][0]["decision_link"] = {"A": "否则放弃"}
        r["sub_questions"][2]["decision_link"] = {"试单": "不能保障则只做试单"}
        r["sub_questions"][3]["decision_link"] = {"3": "无价差则放弃"}
        self.assertNotIn("R09", {i["code"] for i in rq.check(r)})
        r["sub_questions"][3]["decision_link"] = {"是": "继续"}
        self.assertIn("R09", {i["code"] for i in rq.check(r)})

    def test_cli_req(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "case.json")
            json.dump({"requirement": GOOD}, open(p, "w"), ensure_ascii=False)
            r = subprocess.run([sys.executable, "-m", "tools.jib.recon.cli", "req", p], cwd=ROOT,
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("收集顺序", r.stdout)


if __name__ == "__main__":
    unittest.main()
