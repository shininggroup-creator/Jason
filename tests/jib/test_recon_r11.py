"""JIB-RECON-FAST-ITERATION-R11: evidence-to-check linkage (G3), absence coverage (G5/A03/consistency),
evidence dates (freshness). Written before the fix; the failing ones reproduce the business-sprint feedback."""
import unittest

from tools.jib.recon import ach, api, consistency, gaps, timeliness

AS_OF = "2026-12-09"


def _req(*subqs):
    return {"question": "虚构问题", "sub_questions": list(subqs)}


def _g3(res):
    return [r for r in res if r["code"] == "G3"]


class G3LinkageTests(unittest.TestCase):
    def test_same_meaning_different_wording_explicit_link_clears(self):
        c = {"requirement": _req({"id": "Q1", "text": "是否要求资质", "indicators": [{"id": "I1", "text": "询价页资质要求字段"}]}),
             "evidence": [{"id": "E1", "question": "Q1", "kind": "fact", "indicators": ["I1"],
                           "claim": "页面写明投标须持有承包商资质认证（资质要求：是）"}]}
        self.assertEqual(_g3(gaps.check(c)), [])

    def test_link_by_exact_indicator_text_also_works(self):
        c = {"requirement": _req({"id": "Q1", "text": "资质", "indicators": ["询价页资质要求字段"]}),
             "evidence": [{"id": "E1", "question": "Q1", "kind": "fact", "indicators": ["询价页资质要求字段"],
                           "claim": "页面写明须持承包商认证"}]}
        self.assertEqual(_g3(gaps.check(c)), [])

    def test_similar_words_but_different_indicator_not_cleared(self):
        # evidence is explicitly about the listing median; the sold median only appears as words in it
        c = {"requirement": _req({"id": "Q1", "text": "价格水平", "indicators": [
                {"id": "I1", "text": "成交价中位数"}, {"id": "I2", "text": "挂牌价中位数"}]}),
             "evidence": [{"id": "E1", "question": "Q1", "kind": "fact", "indicators": ["I2"],
                           "claim": "挂牌价中位数 52 万；成交价中位数口径未公布"}]}
        res = _g3(gaps.check(c))
        self.assertEqual(len(res), 1)
        self.assertIn("成交价中位数", res[0]["detail"])

    def test_wrong_explicit_link_reported_and_indicator_stays_open(self):
        c = {"requirement": _req({"id": "Q1", "text": "资质", "indicators": [{"id": "I1", "text": "资质字段"}]}),
             "evidence": [{"id": "E1", "question": "Q1", "kind": "fact", "indicators": ["I9"], "claim": "页面写明须持认证"}]}
        res = _g3(gaps.check(c))
        self.assertTrue(any(r["target"] == "E1" for r in res), res)          # link that matches nothing
        self.assertTrue(any(r["target"] == "Q1" and "资质字段" in r["detail"] for r in res), res)

    def test_link_into_another_subquestion_is_not_an_observation(self):
        c = {"requirement": _req({"id": "Q1", "text": "a", "indicators": [{"id": "I1", "text": "甲指标"}]},
                                 {"id": "Q2", "text": "b", "indicators": [{"id": "I2", "text": "乙指标"}]}),
             "evidence": [{"id": "E1", "question": "Q2", "kind": "fact", "indicators": ["I1", "I2"], "claim": "乙方面的记录"}]}
        res = _g3(gaps.check(c))
        self.assertTrue(any(r["target"] == "Q1" and "甲指标" in r["detail"] for r in res), res)
        self.assertTrue(any(r["target"] == "E1" for r in res), res)
        self.assertFalse(any(r["target"] == "Q2" for r in res), res)

    def test_partial_indicators_only_unlinked_one_flagged(self):
        c = {"requirement": _req({"id": "Q1", "text": "a", "indicators": [
                {"id": "I1", "text": "登记存续状态"}, {"id": "I2", "text": "参保人数"}]}),
             "evidence": [{"id": "E1", "question": "Q1", "kind": "fact", "indicators": ["I1"], "claim": "公示系统显示企业仍在营业"}]}
        res = _g3(gaps.check(c))
        self.assertEqual([r["target"] for r in res], ["Q1"])
        self.assertIn("参保人数", res[0]["detail"])

    def test_truly_missing_indicator_flagged(self):
        c = {"requirement": _req({"id": "Q1", "text": "a", "indicators": ["保险记录"]}),
             "evidence": [{"id": "E1", "question": "Q1", "kind": "fact", "claim": "无关内容"}]}
        self.assertEqual(len(_g3(gaps.check(c))), 1)

    def test_retracted_linked_evidence_does_not_count(self):
        c = {"requirement": _req({"id": "Q1", "text": "a", "indicators": [{"id": "I1", "text": "保险记录"}]}),
             "evidence": [{"id": "E1", "question": "Q1", "kind": "fact", "indicators": ["I1"], "status": "retracted",
                           "claim": "保险记录显示已投保"}]}
        res = _g3(gaps.check(c))
        self.assertEqual(len(res), 1)
        self.assertIn("撤回", res[0]["detail"])

    def test_weak_source_linked_evidence_is_insufficient(self):
        c = {"sources": [{"id": "S1", "publisher": "论坛", "url": "https://forum.example.invalid/1", "reliability": "F"}],
             "requirement": _req({"id": "Q1", "text": "a", "indicators": [{"id": "I1", "text": "保险记录"}]}),
             "evidence": [{"id": "E1", "source": "S1", "question": "Q1", "kind": "fact", "indicators": ["I1"],
                           "claim": "有人说保险记录显示已投保"}]}
        res = _g3(gaps.check(c))
        self.assertEqual(len(res), 1)
        self.assertIn("证据不足", res[0]["detail"])

    def test_link_does_not_change_ach_or_evidence_fields(self):
        # linkage only affects G3; ACH scores and evidence reliability/confidence fields are untouched
        import copy
        base = {"as_of": AS_OF, "sources": [{"id": "S1", "publisher": "p", "url": "https://a.example.invalid/1", "reliability": "C"}],
                "hypotheses": [{"id": "H1"}, {"id": "H2"}],
                "requirement": _req({"id": "Q1", "text": "a", "indicators": [{"id": "I1", "text": "x"}]}),
                "evidence": [{"id": "E1", "source": "S1", "question": "Q1", "kind": "fact", "claim": "y 记录", "supports": ["H1"]}]}
        linked = copy.deepcopy(base)
        linked["evidence"][0]["indicators"] = ["I1"]
        a, b = ach.analyse(copy.deepcopy(base)), ach.analyse(copy.deepcopy(linked))
        self.assertEqual(a["scores"], b["scores"])
        snap = copy.deepcopy(linked["evidence"][0])
        gaps.check(linked)
        self.assertEqual(linked["evidence"][0], snap)

    def test_legacy_case_without_new_fields_unchanged(self):
        c = {"requirement": _req({"id": "Q1", "text": "主体", "indicators": ["登记存续", "参保人数"]}),
             "evidence": [{"id": "E1", "question": "Q1", "claim": "公示系统显示登记存续"}]}
        res = _g3(gaps.check(c))
        self.assertEqual(len(res), 1)
        self.assertIn("参保", res[0]["detail"])

    def test_status_exposed_per_indicator(self):
        c = {"requirement": _req({"id": "Q1", "text": "a", "indicators": [
                {"id": "I1", "text": "甲"}, {"id": "I2", "text": "乙"}, {"id": "I3", "text": "丙"}]}),
             "evidence": [{"id": "E1", "source": "S1", "question": "Q1", "kind": "fact", "indicators": ["I1"], "claim": "甲的记录"},
                          {"id": "E2", "source": "S1", "question": "Q1", "kind": "fact", "indicators": ["I2"], "status": "retracted", "claim": "乙"}],
             "sources": [{"id": "S1", "publisher": "p", "url": "https://a.example.invalid/1", "reliability": "B"}], "as_of": AS_OF}
        st = {r["indicator"]: r["status"] for r in api.run("gaps", c)["result"]["indicators"]}
        self.assertEqual(st, {"I1": "已关联", "I2": "已撤回或无效", "I3": "尚未观察到"})


class G5CoverageTests(unittest.TestCase):
    H = [{"id": "H1", "text": "有记录"}, {"id": "H2", "text": "无记录"}]

    def _case(self, ev):
        ev = dict(ev, source="S1")
        return {"as_of": AS_OF, "hypotheses": self.H,
                "sources": [{"id": "S1", "publisher": "p", "url": "https://a.example.invalid/1", "reliability": "B"}],
                "evidence": [ev, {"id": "E9", "source": "S1", "kind": "fact", "claim": "另一条肯定证据", "supports": ["H1"]}]}

    def _flags(self, ev):
        import copy
        c = self._case(ev)
        g5 = [r for r in gaps.check(copy.deepcopy(c)) if r["code"] == "G5" and r["target"] == ev["id"]]
        ca = copy.deepcopy(c)
        res = ach.analyse(ca)
        uid = ca["evidence"][0]["id"]
        a03 = [f for f in res["flags"] if f["code"] == "A03" and f["target"] == uid]
        return g5, a03, consistency._absence_unbounded(c["evidence"][0])

    def test_valid_coverage_passes_everywhere(self):
        ev = {"id": "E1", "kind": "absence", "claim": "未查到同型号成交价", "contradicts": ["H1"],
              "coverage": "只查了一个平台的公开页面，已售数据需登录"}
        g5, a03, unb = self._flags(ev)
        self.assertEqual((g5, a03, unb), ([], [], False))

    def test_empty_coverage_flagged_everywhere(self):
        ev = {"id": "E1", "kind": "absence", "claim": "未查到成交价", "contradicts": ["H1"], "coverage": ""}
        g5, a03, unb = self._flags(ev)
        self.assertTrue(g5 and a03 and unb)

    def test_placeholder_coverage_flagged_everywhere(self):
        for ph in ("无", "N/A", "待补", "-", "TBD"):
            ev = {"id": "E1", "kind": "absence", "claim": "未查到成交价", "contradicts": ["H1"], "coverage": ph}
            g5, a03, unb = self._flags(ev)
            self.assertTrue(g5 and a03 and unb, ph)

    def test_placeholder_variants_from_independent_cases(self):
        # found by the independent new cases (case_04 E3): first candidate missed "待补充"
        for ph in ("待补充", "待填写", "暂缺", "未填写"):
            ev = {"id": "E1", "kind": "absence", "claim": "论坛未查到投诉", "contradicts": ["H1"], "coverage": ph}
            g5, a03, unb = self._flags(ev)
            self.assertTrue(g5 and a03 and unb, ph)

    def test_failure_written_in_coverage_text_is_failed(self):
        # found by the independent new cases (case_04 E5 / case_05 E4): failure stated in words, not in status
        for ev in ({"id": "E1", "kind": "absence", "claim": "未查到抵押登记", "contradicts": ["H1"],
                    "coverage": "车管所网上查询（查询失败，页面无法打开）"},
                   {"id": "E1", "kind": "absence", "claim": "官网加盟页打不开，未查到加盟费标准", "contradicts": ["H1"]}):
            g5, a03, unb = self._flags(ev)
            self.assertTrue(g5 and a03 and unb, ev)
            self.assertIn("失败", g5[0]["detail"])

    def test_numbers_in_text_are_not_http_failures(self):
        # regression found on the business case3: "42,500" was read as an HTTP 5xx by the first fix
        ev = {"id": "E1", "kind": "absence", "claim": "未查到本地成交价；美国成交 USD 14,500-42,500", "contradicts": ["H1"],
              "coverage": "WebSearch 一次；未登录拍卖平台历史成交库"}
        self.assertEqual(self._flags(ev), ([], [], False))
        ev2 = dict(ev, coverage="平台页面返回 503")
        self.assertTrue(all(self._flags(ev2)[:2]))

    def test_failed_search_is_not_a_finding(self):
        ev = {"id": "E1", "kind": "absence", "claim": "成交价页面打不开", "contradicts": ["H1"],
              "coverage": {"channels": "拍卖平台已售页", "status": "failed"}}
        g5, a03, unb = self._flags(ev)
        self.assertTrue(g5 and a03 and unb)
        self.assertIn("失败", g5[0]["detail"])

    def test_structured_coverage_dict_accepted(self):
        ev = {"id": "E1", "kind": "absence", "claim": "未查到", "contradicts": ["H1"],
              "coverage": {"channels": "裁判文书网", "period": "2015-2026", "status": "done"}}
        self.assertEqual(self._flags(ev), ([], [], False))

    def test_absence_kind_without_negation_words_still_checked(self):
        ev = {"id": "E1", "kind": "absence", "claim": "平台上没有该型号的挂牌", "contradicts": ["H1"]}
        g5, a03, unb = self._flags(ev)
        self.assertTrue(g5 and a03 and unb)

    def test_reliable_record_of_nonexistence_is_a_fact_not_g5(self):
        ev = {"id": "E1", "kind": "fact", "claim": "官方登记库查询结果：没有记录", "contradicts": ["H1"]}
        g5, a03, unb = self._flags(ev)
        self.assertEqual((g5, a03, unb), ([], [], False))

    def test_positive_statement_with_negation_word_not_g5(self):
        ev = {"id": "E1", "kind": "fact", "claim": "审计发现此前未发现的关联账户", "supports": ["H1"]}
        g5, a03, unb = self._flags(ev)
        self.assertEqual((g5, a03, unb), ([], [], False))

    def test_legacy_no_kind_negation_text_still_flagged(self):
        c = {"evidence": [{"id": "E1", "claim": "裁判文书网查不到诉讼"}]}
        self.assertTrue(any(r["code"] == "G5" for r in gaps.check(c)))

    def test_legacy_limit_words_in_note_still_accepted(self):
        c = {"evidence": [{"id": "E1", "kind": "absence", "claim": "查不到诉讼", "note": "该网只收录公开文书，查不到不等于没有"}]}
        self.assertFalse(any(r["code"] == "G5" for r in gaps.check(c)))


class FreshnessDateTests(unittest.TestCase):
    def _rec(self, ev, src=None, **kw):
        c = {"as_of": AS_OF, "sources": [src] if src else [], "evidence": [ev]}
        return timeliness.check(c, **kw)[0]

    def test_explicit_evidence_date(self):
        r = self._rec({"id": "E1", "date": "2026-11-01", "claim": "x"})
        self.assertEqual((r["date_from"], r["status"]), ("evidence", "有效"))

    def test_source_published_date(self):
        r = self._rec({"id": "E1", "source": "S1", "claim": "x"}, {"id": "S1", "published": "2026-10-01"})
        self.assertEqual((r["date_from"], r["status"]), ("source", "有效"))

    def test_year_in_text_is_not_the_evidence_date(self):
        r = self._rec({"id": "E1", "kind": "absence", "coverage": "只查一个平台", "claim": "未查到 2024 年以来同型号的成交价"})
        self.assertEqual((r["date"], r["status"]), (None, "无日期"))
        self.assertTrue(r.get("text_dates_ignored"))

    def test_api_reports_unknown_date_not_stale(self):
        c = {"as_of": AS_OF, "evidence": [{"id": "E1", "source": "S1", "claim": "该店 2019 年开业"}],
             "sources": [{"id": "S1", "publisher": "p", "url": "https://a.example.invalid/2"}]}
        codes = [i["code"] for i in api.run("freshness", c)["issues"]]
        self.assertEqual(codes, ["时效：无日期"])

    def test_really_stale_still_flagged(self):
        r = self._rec({"id": "E1", "date": "2025-01-01", "volatility": "high", "claim": "报价"})
        self.assertEqual(r["status"], "过期")

    def test_unknown_date(self):
        r = self._rec({"id": "E1", "claim": "没有任何日期"})
        self.assertEqual(r["status"], "无日期")

    def test_future_date(self):
        r = self._rec({"id": "E1", "date": "2027-01-05", "claim": "x"})
        self.assertEqual(r["status"], "日期晚于基准日")

    def test_project_max_age_days(self):
        r = self._rec({"id": "E1", "date": "2026-10-09", "max_age_days": 60, "claim": "运费报价"})
        self.assertEqual(r["status"], "过期")


if __name__ == "__main__":
    unittest.main()
