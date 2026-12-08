"""Basic adapter tests (fictional data, no network: ask.ask is replaced by a fake caller)."""
import unittest

from tools.jib.bench002.adapters import common
from tools.jib.bench002.adapters.answerer import AskAnswerer
from tools.jib.bench002.adapters.rater import AskAdjudicator, AskRater


def fake(reply, usage=None, ok=True):
    calls = []

    def caller(provider, prompt, model=None, max_tokens=None, system=None):
        calls.append(prompt)
        return {"ok": ok, "answer": reply, "usage": usage or {"prompt_tokens": 10, "completion_tokens": 5},
                "model": model, "error": "boom"}
    caller.calls = calls
    return caller


REQ = {"qid": "F1", "group": "C", "run": 1, "system": "s", "prompt": "判断", "context": ["资料"],
       "items": [{"iid": "s1", "text": "材料"}], "answer_spec": {"decisions": ["s1"]}}
SHEET = {"anon_id": "X1", "qid": "F1", "level": "L1", "prompt": "题", "items": [], "reference_answer": "参考",
         "answer_text": "答卷", "anchors": [{"aid": "m1", "desc": "要点", "must": True}, {"aid": "m2", "desc": "要点2"}]}


class TestAdapters(unittest.TestCase):
    def test_answer_parsed(self):
        c = fake('```json\n{"text": "结论", "decisions": {"s1": "use"}}\n```')
        out = AskAnswerer("deepseek", "m", caller=c).answer(REQ)
        self.assertEqual(out["decisions"], {"s1": "use"})
        self.assertEqual(out["usage"], {"input_tokens": 10, "output_tokens": 5})
        self.assertNotIn("组别", c.calls[0])

    def test_answer_unparsable_not_guessed(self):
        out = AskAnswerer("deepseek", "m", caller=fake("我不知道")).answer(REQ)
        self.assertTrue(out["parse_error"])
        self.assertNotIn("decisions", out)

    def test_provider_failure_raises(self):
        with self.assertRaises(common.AdapterError):
            AskAnswerer("deepseek", "m", caller=fake("", ok=False)).answer(REQ)

    def test_gemini_usage_estimated(self):
        u = common.normalize_usage({"total_tokens": 100}, "问" * 30, "答" * 10)
        self.assertEqual(u["input_tokens"] + u["output_tokens"], 100)
        self.assertTrue(u["usage_estimated"])

    def test_tier_must_match_vendor(self):
        with self.assertRaises(common.AdapterError):
            common.check_tier("qwen", "qwen", "heterogeneous")
        self.assertEqual(common.check_tier("deepseek", "qwen", "heterogeneous"), "heterogeneous")

    def test_rater_grades_and_rejects_missing_anchor(self):
        b = common.Budget(1.0)
        r = AskRater("R1", "deepseek", "m", "heterogeneous", "qwen", b,
                     caller=fake('{"hits": {"m1": true, "m2": "false"}, "reasons": {}, "fabrication": false}'))
        self.assertEqual(r.grade(SHEET)["hits"], {"m1": True, "m2": False})
        bad = AskRater("R2", "deepseek", "m", "heterogeneous", "qwen", b, caller=fake('{"hits": {"m1": true}}'))
        with self.assertRaises(common.AdapterError):
            bad.grade(SHEET)
        with self.assertRaises(common.AdapterError):
            r.grade(dict(SHEET, group="A"))  # sheet must be blind

    def test_budget_blocks_before_call(self):
        c = fake("{}")
        r = AskRater("R1", "deepseek", "m", "heterogeneous", "qwen", common.Budget(0.0, 1.0, 1.0), caller=c)
        with self.assertRaises(common.BudgetExceeded):
            r.grade(SHEET)
        self.assertEqual(c.calls, [])

    def test_adjudicator(self):
        a = AskAdjudicator("ADJ", "gemini", "m", "heterogeneous", "qwen", common.Budget(1.0),
                           caller=fake('{"hit": true, "reason": "ok"}'))
        item = dict(SHEET, aid="m2", grades=[{"hit": True, "reason": "a"}, {"hit": False, "reason": "b"}])
        self.assertTrue(a.decide(item))


if __name__ == "__main__":
    unittest.main()
