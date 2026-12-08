"""JIB-RECON-BUGFIX-001: multi-hypothesis evidence misread as contradiction.
Each situation is tested for both false positives (normal ACH misread as contradiction) and false negatives
(a genuine contradiction hidden). Fictional data only."""
import copy
import unittest

from tools.jib.recon import ach, api, consistency, contradictions, review


def S(n):
    return [{"id": f"S{i}", "url": f"https://s{i}.example/r", "reliability": "B"} for i in range(1, n + 1)]


def hcase(cited, hypothesis="H1", extra=()):
    c = {"as_of": "2026-12-08", "sources": S(6), "hypotheses": [{"id": "H1"}, {"id": "H2"}, {"id": "H3"}],
         "evidence": [
             {"id": "E1", "source": "S1", "kind": "fact", "claim": "区内人口持续增长", "supports": ["H1", "H2"]},
             {"id": "E2", "source": "S2", "kind": "fact", "claim": "新增供给有限", "supports": ["H1"], "contradicts": ["H2"]},
             {"id": "E3", "source": "S3", "kind": "fact", "claim": "利率上行压低买力", "supports": ["H2"]},
         ] + list(extra),
         "conclusions": [{"id": "C1", "text": "价格上涨假设领先", "confidence": "high", "evidence": cited}]}
    if hypothesis:
        c["conclusions"][0]["hypothesis"] = hypothesis
    return c


def ignored(c):
    contradictions.update_ledger(c)
    return [i for i in consistency.check(c) if i["type"] == "忽略矛盾证据"]


def types(c):
    contradictions.update_ledger(c)
    return {i["type"] for i in consistency.check(c)}


class MultiHypothesis(unittest.TestCase):
    def test_shared_evidence_not_contradiction(self):          # 1 same evidence supports several hypotheses
        self.assertEqual(ignored(hcase(["E1"])), [])
        self.assertEqual(ignored(hcase(["E1", "E2"])), [])

    def test_rival_support_is_competition(self):               # 3 competition between hypotheses
        # E2 supports H1 and refutes H2: evidence FOR the rival H2 (E1, E3) is not "ignored contradiction" of H1
        self.assertEqual(ignored(hcase(["E2"])), [])

    def test_same_hypothesis_for_and_against_still_flagged(self):   # 4 genuine opposition stays (no false negative)
        ex = [{"id": "E4", "source": "S4", "kind": "fact", "claim": "成交量连续下降", "contradicts": ["H1"]}]
        got = ignored(hcase(["E1", "E2"], extra=ex))
        self.assertEqual(len(got), 1)
        self.assertEqual(len(got[0]["detail"]), 1)

    def test_ach_marks_detected(self):                          # opposition written as ACH marks is not missed
        ex = [{"id": "E4", "source": "S4", "kind": "fact", "claim": "成交量连续下降", "ach": {"H1": "II", "H2": "C"}}]
        self.assertTrue(ignored(hcase(["E1", "E2"], extra=ex)))

    def test_conclusion_about_rival_gets_rivals_against(self):
        # a conclusion about H2 citing E1 must see E2 (which contradicts H2)
        self.assertTrue(ignored(hcase(["E1"], hypothesis="H2")))

    def test_inferred_scope_without_hypothesis(self):
        # no hypothesis field: E2 alone supports only H1 -> scope H1 -> no false contradiction
        self.assertEqual(ignored(hcase(["E2"], hypothesis=None)), [])
        # E1 supports H1 and H2: scope ambiguous -> keep the conservative flag AND say why
        t = types(hcase(["E1"], hypothesis=None))
        self.assertIn("忽略矛盾证据", t)
        self.assertIn("结论假设范围不明", t)

    def test_unknown_scope_falls_back(self):
        c = hcase(["E5"], hypothesis=None,
                  extra=[{"id": "E5", "source": "S5", "kind": "fact", "claim": "无假设标注"}])
        c["evidence"][1]["contradicts"] = ["H1"]   # H1 now has for (E1) and against (E2)
        c["conclusions"][0]["evidence"] = ["E1"]
        self.assertTrue(ignored(c))                 # E1 -> scope {H1,H2}; H1 against E2 counted

    def test_low_diagnostic(self):                              # 2 low-diagnostic evidence
        c = hcase(["E1"])
        res = ach.analyse(copy.deepcopy(c))
        self.assertTrue(res["non_diagnostic"])      # ACH still reports it, nothing removed
        self.assertEqual(ignored(c), [])


def vcase(ea, eb):
    return {"sources": S(2), "evidence": [dict({"id": "E1", "source": "S1", "subject": "虚构区中位价", "unit": "千"}, **ea),
                                         dict({"id": "E2", "source": "S2", "subject": "虚构区中位价", "unit": "千"}, **eb)]}


class FactConflicts(unittest.TestCase):
    def kinds(self, c):
        return [x["kind"] for x in contradictions.detect(c)]

    def test_true_conflict_kept(self):                          # 5 genuinely incompatible values
        self.assertEqual(self.kinds(vcase({"value": 900}, {"value": 780})), ["数值冲突"])
        same = {"definition": "成交价", "period": "2026Q3"}
        self.assertEqual(self.kinds(vcase({"value": 900, "metric": same}, {"value": 780, "metric": dict(same)})),
                         ["数值冲突"])

    def test_basis_difference(self):                            # 6 statistical basis
        self.assertEqual(self.kinds(vcase({"value": 900, "metric": {"definition": "挂牌价"}},
                                          {"value": 780, "metric": {"definition": "成交价"}})), ["口径差异"])

    def test_basis_unknown_on_one_side_stays_conflict(self):
        # not stated is not assumed different: one side without metric is still a conflict (V02 asks for basis)
        self.assertEqual(self.kinds(vcase({"value": 900, "metric": {"definition": "挂牌价"}}, {"value": 780})),
                         ["数值冲突"])

    def test_period_difference(self):                           # 7 time difference
        self.assertEqual(self.kinds(vcase({"value": 900, "period": "2026Q3"}, {"value": 700, "period": "2021Q3"})),
                         ["时点差异"])
        # publication dates alone do not make it a time difference
        self.assertEqual(self.kinds(vcase({"value": 900, "date": "2026-10-01"}, {"value": 700, "date": "2025-01-01"})),
                         ["数值冲突"])

    def test_basis_and_period_not_counted_against_conclusion(self):
        c = vcase({"value": 900, "metric": {"definition": "挂牌价"}}, {"value": 780, "metric": {"definition": "成交价"}})
        c["conclusions"] = [{"id": "C1", "text": "中位价约 78 万", "confidence": "high", "evidence": ["E2"]}]
        self.assertEqual(ignored(c), [])
        c = vcase({"value": 900}, {"value": 780})
        c["conclusions"] = [{"id": "C1", "text": "中位价约 78 万", "confidence": "high", "evidence": ["E2"]}]
        self.assertTrue(ignored(c))                # genuine conflict still flagged

    def test_retracted_not_in_hypothesis_ledger(self):
        ex = [{"id": "E4", "source": "S4", "kind": "fact", "claim": "已撤回", "contradicts": ["H1"], "status": "retracted"}]
        self.assertEqual(ignored(hcase(["E1", "E2"], extra=ex)), [])


    def test_interested_basis_gap_still_v05(self):
        # 中介指导价 vs 独立成交: basis differs, but the promotional-vs-actual gap must not disappear
        c = vcase({"value": 875, "metric": {"definition": "指导价"}}, {"value": 960, "metric": {"definition": "可比成交"}})
        c["sources"][0]["origin"] = "interested"
        r = api.run("verification", c)
        self.assertIn("V05", {i["code"] for i in r["issues"]})
        c["sources"][0].pop("origin")              # both independent: basis difference only, no V05
        self.assertNotIn("V05", {i["code"] for i in api.run("verification", c)["issues"]})


class MissingAndDuplicate(unittest.TestCase):
    def test_absence_not_counted_as_contradiction(self):        # 8 information missing
        ex = [{"id": "E4", "source": "S4", "kind": "absence", "claim": "规划系统未查到该项目", "contradicts": ["H1"]}]
        c = hcase(["E1", "E2"], extra=ex)
        self.assertEqual(ignored(c), [])
        self.assertIn("未查到不等于不存在", types(hcase(["E1", "E2"], extra=copy.deepcopy(ex))))
        flags = ach.analyse(hcase(["E1", "E2"], extra=copy.deepcopy(ex)))["flags"]
        self.assertIn("A03", {f["code"] for f in flags})

    def test_absence_with_coverage_counts(self):
        ex = [{"id": "E4", "source": "S4", "kind": "absence", "claim": "规划系统未查到该项目",
               "coverage": "该系统收录全部已受理申请", "contradicts": ["H1"]}]
        self.assertTrue(ignored(hcase(["E1", "E2"], extra=ex)))

    def test_duplicate_sources(self):                           # 9 duplicate sources
        c = hcase(["E1", "E5"], extra=[{"id": "E5", "source": "S5", "kind": "fact", "claim": "转载 E1", "supports": ["H1"]}])
        c["sources"][4]["cites"] = ["S1"]
        self.assertIn("重复计权风险", types(c))
        self.assertNotIn("忽略矛盾证据", types(copy.deepcopy(c)))


class ReviewFindings(unittest.TestCase):
    """Independent review of ad59d3b: classification must not be so loose that genuine conflicts get hidden."""

    def kinds(self, a, b):
        return [x["kind"] for x in contradictions.detect(vcase(a, b))]

    def test_period_spellings_are_same_period(self):            # finding 1
        for pa, pb in (("2024", "2024年"), ("2024-06", "2024年6月"), ("2024Q3", "2024年第三季度")):
            self.assertEqual(self.kinds({"value": 10, "period": pa}, {"value": 3, "period": pb}), ["数值冲突"], (pa, pb))
        self.assertEqual(self.kinds({"value": 10, "period": "2024"}, {"value": 3, "period": "2023年"}), ["时点差异"])
        # unparseable period: not assumed different
        self.assertEqual(self.kinds({"value": 10, "period": "去年"}, {"value": 3, "period": "今年"}), ["数值冲突"])

    def test_basis_only_on_basis_keys(self):                     # finding 2
        self.assertEqual(self.kinds({"value": 10, "metric": {"region": "上海"}}, {"value": 3, "metric": {"region": "上海市"}}),
                         ["数值冲突"])
        self.assertEqual(self.kinds({"value": 5000, "metric": {"definition": "注册资本", "note": "工商"}},
                                    {"value": 100, "metric": {"definition": "注册资本", "note": "年报"}}), ["数值冲突"])
        self.assertEqual(self.kinds({"value": 900, "metric": {"definition": "挂牌价"}},
                                    {"value": 780, "metric": {"definition": "成交价"}}), ["口径差异"])

    def test_positive_claim_with_absence_word_still_counts(self):   # finding 3
        ex = [{"id": "E4", "source": "S4", "kind": "fact", "claim": "银行流水显示此前未发现的账户向其转账500万",
               "contradicts": ["H1"]}]
        c = hcase(["E1", "E2"], extra=ex)
        self.assertTrue(ignored(c))
        self.assertNotIn("未查到不等于不存在", types(hcase(["E1", "E2"], extra=copy.deepcopy(ex))))

    def test_odd_hypothesis_fields(self):                         # finding 4
        ex = [{"id": "E4", "source": "S4", "kind": "fact", "claim": "成交量下降", "contradicts": ["H1"]}]
        for h in ({"id": "H1"}, [{"id": "H1"}], ["H1"]):
            self.assertTrue(ignored(hcase(["E1", "E2"], hypothesis=h, extra=copy.deepcopy(ex))), h)
        c = hcase(["E1", "E2"], hypothesis=1, extra=copy.deepcopy(ex))
        self.assertTrue(ignored(c))                               # unreadable: conservative rule, no crash

    def test_odd_ach_field_no_crash(self):                        # finding 5
        for bad in (["H1"], "H1:C"):
            c = hcase(["E1"], extra=[{"id": "E4", "source": "S4", "kind": "fact", "claim": "x", "ach": bad}])
            review.run_all(c)
            consistency.check(c)

    def test_retracted_ignored_everywhere(self):                  # finding 6
        c = vcase({"value": 900}, {"value": 780, "status": "retracted"})
        self.assertEqual(contradictions.detect(c), [])
        ex = [{"id": "E4", "source": "S4", "kind": "fact", "claim": "错标", "supports": ["H1"], "contradicts": ["H1"],
               "status": "retracted"}]
        self.assertEqual(contradictions.self_contradicting(hcase(["E1"], extra=ex)), [])


def jpis_case():
    """JPIS original minimal reproduction (Melbourne 12-month price direction; public market data, structure only)."""
    rows = [("E1", "fact", ["H1", "H2"], ["H3"]), ("E2", "fact", ["H1"], ["H3"]), ("E3", "fact", ["H1", "H2"], ["H3"]),
            ("E4", "reported", ["H1", "H2"], []), ("E5", "fact", ["H2", "H3"], ["H1"]), ("E6", "reported", ["H2"], []),
            ("E7", "fact", ["H1", "H2"], ["H3"]), ("E8", "fact", ["H1", "H2"], ["H3"])]
    return {"as_of": "2026-12-08", "sources": S(8),
            "hypotheses": [{"id": "H1", "text": "继续下跌>5%"}, {"id": "H2", "text": "横盘±5%"}, {"id": "H3", "text": "回升>5%"}],
            "evidence": [{"id": i, "source": f"S{n + 1}", "kind": k, "claim": f"公开市场数据 {i}", "supports": sp,
                          "contradicts": ct} for n, (i, k, sp, ct) in enumerate(rows)],
            "conclusions": [{"id": "C1", "text": "未来 12 个月以横盘为主", "confidence": "moderate",
                             "evidence": ["E1", "E3", "E5", "E6", "E8"]}]}


class JpisOriginal(unittest.TestCase):
    def test_check_no_longer_reports_contradiction(self):
        res = review.run_all(jpis_case())
        types_ = {c["type"] for c in res["corrections"]}
        self.assertNotIn("未解决矛盾", types_)          # JPIS saw two of these before the fix
        self.assertNotIn("忽略矛盾证据", types_)
        self.assertEqual(res["hypothesis_balance"]["H1"], {"for": 6, "against": 1})
        self.assertEqual(res["hypothesis_balance"]["H3"], {"for": 1, "against": 5})

    def test_cli_report_shows_balance_not_contradiction(self):
        from tools.jib.recon import report
        txt = report.render(jpis_case())
        sec = txt[txt.index("## 四、矛盾证据"):txt.index("## 五、")]
        self.assertIn("未发现", sec)
        self.assertIn("H1：支持 6 条，反对 1 条", sec)

    def test_ach_still_works(self):
        c = jpis_case()
        r = ach.analyse(c)
        loc = {e["id"]: e.get("local_id") for e in c["evidence"]}
        self.assertEqual(r["leader"], "H2")             # H2 has no evidence against it
        self.assertEqual({loc[x] for x in r["non_diagnostic"]}, {"E4", "E6"})   # only "C" marks: not diagnostic (unchanged rule)

    def test_high_confidence_h1_conclusion_still_sees_e5(self):
        c = jpis_case()
        c["conclusions"][0].update(hypothesis="H1", confidence="high", evidence=["E1", "E2"])
        self.assertTrue(ignored(c))                    # genuine against evidence for H1 is not hidden

    def test_true_value_conflict_still_reported(self):
        c = jpis_case()
        c["evidence"] += [{"id": "E9", "source": "S1", "subject": "墨尔本中位价", "value": 780, "unit": "千"},
                          {"id": "E10", "source": "S2", "subject": "墨尔本中位价", "value": 860, "unit": "千"}]
        self.assertIn("未解决矛盾", {x["type"] for x in review.run_all(c)["corrections"]})


class Reporting(unittest.TestCase):
    def test_api_and_review_label_kinds(self):
        c = hcase(["E1"])
        r = api.run("contradictions", c)
        self.assertEqual(r["issues"], [])                               # for/against on H2 is ACH, not an issue
        self.assertEqual(r["result"]["hypothesis_balance"]["H2"], {"for": 2, "against": 1})
        c2 = vcase({"value": 900}, {"value": 780})
        self.assertIn("未解决矛盾", {i["code"] for i in api.run("contradictions", c2)["issues"]})
        res = review.run_all(hcase(["E2"]))
        self.assertNotIn("忽略矛盾证据", res["summary"])
        self.assertNotIn("未解决矛盾", res["summary"])

    def test_self_contradicting_evidence(self):
        ex = [{"id": "E4", "source": "S4", "kind": "fact", "claim": "标注错误", "supports": ["H1"], "contradicts": ["H1"]}]
        c = hcase(["E1"], extra=ex)
        self.assertIn("证据自相矛盾", {i["code"] for i in api.run("contradictions", c)["issues"]})
        self.assertIn("证据自相矛盾", review.run_all(hcase(["E1"], extra=copy.deepcopy(ex)))["summary"])

    def test_stop_not_blocked_by_hypothesis_tension(self):
        from tools.jib.recon import budget
        c = jpis_case()
        c["log"] = [{"new_evidence": ["E1"], "conclusion_changed": True}]
        contradictions.update_ledger(c)
        self.assertEqual(contradictions.open_facts(c), [])
        self.assertEqual(budget.replay(c)["stop_at"], 1)              # moderate conclusion at target: may stop
        c["evidence"] += [{"id": "E9", "source": "S1", "subject": "中位价", "value": 780, "unit": "千"},
                          {"id": "E10", "source": "S2", "subject": "中位价", "value": 860, "unit": "千"}]
        contradictions.update_ledger(c)
        self.assertIsNone(budget.replay(c)["stop_at"])                # genuine conflict still blocks

    def test_ach_unchanged(self):
        r = api.run("ach", hcase(["E2"]))
        self.assertTrue(r["result"]["leader"].startswith("H"))
        self.assertEqual(set(r["result"]["scores"]), {"H1", "H2", "H3"})


if __name__ == "__main__":
    unittest.main()
