import copy
import unittest

from tools.jib.recon import update as U
from tests.jib.test_recon_ach import _case as ach_case


def codes(c, before=None):
    return [x["code"] for x in U.check(c, before)]


def _eid(c, claim):
    return next(e["id"] for e in c["evidence"] if e["claim"] == claim)


class T(unittest.TestCase):
    def test_retraction_invalidates_and_moves_leader(self):
        c = ach_case()
        c["evidence"] = [{"id": "E1", "source": "S4", "claim": "网友称已关门", "supports": ["H2"], "contradicts": ["H1"]},
                         {"id": "E2", "source": "S1", "claim": "登记状态存续", "supports": ["H1", "H2"]}]
        c["conclusions"] = [{"id": "C1", "text": "已停业", "hypothesis": "H2", "evidence": ["E1"], "date": "2026-12-01"}]
        U.check(c)                                   # 登记编号
        c["conclusions"][0]["evidence"] = [_eid(c, "网友称已关门")]
        before = copy.deepcopy(c)
        next(e for e in c["evidence"] if e["claim"] == "网友称已关门")["status"] = "retracted"
        res = U.check(c, before)
        self.assertIn("U01", [x["code"] for x in res])
        self.assertIn("失效", next(x for x in res if x["code"] == "U01")["detail"])
        self.assertIn("U02", [x["code"] for x in res])
        self.assertIn("U02", codes(copy.deepcopy(c)))   # 没有旧副本时也能比较

    def test_indicator_triggered(self):
        c = {"conclusions": [{"id": "C1", "date": "2026-12-01"}], "sources": [{"id": "S1", "publisher": "x", "url": "https://x/1", "text": "a"}],
             "judgment": {"risks": [{"text": "交期延误", "indicator": "排产推迟"}], "changes_if": ["工厂停电限产"]},
             "evidence": [{"id": "E1", "source": "S1", "claim": "工厂通知排产推迟两周", "date": "2026-12-05"}]}
        r = U.check(c)
        self.assertEqual([x["target"] for x in r if x["code"] == "U03"], ["风险1"])

    def test_update_discipline(self):
        c = {"sources": [{"id": "S1", "publisher": "x", "url": "https://x/1", "text": "a"}],
             "evidence": [{"id": "E1", "source": "S1", "claim": "新判决", "date": "2026-12-06", "contradicts": ["H1"]}],
             "conclusions": [{"id": "C1", "hypothesis": "H1", "date": "2026-12-01",
                              "history": [{"date": "2026-12-01", "probability": 0.5, "reason": "初判"},
                                          {"date": "2026-12-02", "probability": 0.9, "reason": "感觉更确定"},
                                          {"date": "2026-12-03", "probability": 0.85}]}]}
        r = [x["detail"] for x in U.check(c) if x["code"] == "U04"]
        self.assertTrue(any("没写理由" in d for d in r))
        self.assertTrue(any("40%" in d for d in r))
        self.assertTrue(any("反对证据" in d for d in r))

    def test_predictions_and_review(self):
        c = {"as_of": "2026-12-08", "predictions": [
            {"id": "P1", "p": 0.9, "deadline": "2026-11-30", "criterion": "到港", "outcome": 0},
            {"id": "P2", "p": 0.8, "deadline": "2026-12-01", "criterion": "付款"},
            {"id": "P3", "p": 0.6},
            {"id": "P4", "p": 0.9, "deadline": "2026-11-01", "criterion": "x", "outcome": 0, "review": {"cause": "运气"}}]}
        cs = codes(c)
        for k in ("U05", "U06", "U07"):
            self.assertIn(k, cs)
        r = U.retrospective(c["predictions"])
        self.assertEqual(r["n"], 2)
        self.assertGreater(r["overconfidence"], 0.5)
        self.assertIn("预测复盘", U.render(c))


if __name__ == "__main__":
    unittest.main()
