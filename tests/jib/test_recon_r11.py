"""JIB-RECON-FAST-ITERATION-R11: evidence-to-check linkage (G3), absence coverage (G5/A03/consistency),
evidence dates (freshness). Written before the fix; the failing ones reproduce the business-sprint feedback."""
import unittest

from tools.jib.recon import ach, api, consistency, gaps, timeliness

AS_OF = "2026-12-09"


def _req(*subqs):
    return {"question": "虚构问题", "sub_questions": list(subqs)}


def _g3(res):
    return [r for r in res if r["code"] == "G3"]


def _rated(c):
    """Give source-less test evidence a rated (B) source, so linkage tests do not depend on the reliability rule."""
    c.setdefault("sources", []).append({"id": "SB", "publisher": "p", "url": "https://rated.example.invalid/1", "reliability": "B"})
    for e in c.get("evidence", []):
        e.setdefault("source", "SB")
    return c


class G3LinkageTests(unittest.TestCase):
    def test_same_meaning_different_wording_explicit_link_clears(self):
        c = {"requirement": _req({"id": "Q1", "text": "是否要求资质", "indicators": [{"id": "I1", "text": "询价页资质要求字段"}]}),
             "evidence": [{"id": "E1", "question": "Q1", "kind": "fact", "indicators": ["I1"],
                           "claim": "页面写明投标须持有承包商资质认证（资质要求：是）"}]}
        self.assertEqual(_g3(gaps.check(_rated(c))), [])

    def test_link_by_exact_indicator_text_also_works(self):
        c = {"requirement": _req({"id": "Q1", "text": "资质", "indicators": ["询价页资质要求字段"]}),
             "evidence": [{"id": "E1", "question": "Q1", "kind": "fact", "indicators": ["询价页资质要求字段"],
                           "claim": "页面写明须持承包商认证"}]}
        self.assertEqual(_g3(gaps.check(_rated(c))), [])

    def test_similar_words_but_different_indicator_not_cleared(self):
        # evidence is explicitly about the listing median; the sold median only appears as words in it
        c = {"requirement": _req({"id": "Q1", "text": "价格水平", "indicators": [
                {"id": "I1", "text": "成交价中位数"}, {"id": "I2", "text": "挂牌价中位数"}]}),
             "evidence": [{"id": "E1", "question": "Q1", "kind": "fact", "indicators": ["I2"],
                           "claim": "挂牌价中位数 52 万；成交价中位数口径未公布"}]}
        res = _g3(gaps.check(_rated(c)))
        self.assertEqual(len(res), 1)
        self.assertIn("成交价中位数", res[0]["detail"])

    def test_wrong_explicit_link_reported_and_indicator_stays_open(self):
        c = {"requirement": _req({"id": "Q1", "text": "资质", "indicators": [{"id": "I1", "text": "资质字段"}]}),
             "evidence": [{"id": "E1", "question": "Q1", "kind": "fact", "indicators": ["I9"], "claim": "页面写明须持认证"}]}
        res = _g3(gaps.check(_rated(c)))
        self.assertTrue(any(r["target"] == "E1" for r in res), res)          # link that matches nothing
        self.assertTrue(any(r["target"] == "Q1" and "资质字段" in r["detail"] for r in res), res)

    def test_link_into_another_subquestion_is_not_an_observation(self):
        c = {"requirement": _req({"id": "Q1", "text": "a", "indicators": [{"id": "I1", "text": "甲指标"}]},
                                 {"id": "Q2", "text": "b", "indicators": [{"id": "I2", "text": "乙指标"}]}),
             "evidence": [{"id": "E1", "question": "Q2", "kind": "fact", "indicators": ["I1", "I2"], "claim": "乙方面的记录"}]}
        res = _g3(gaps.check(_rated(c)))
        self.assertTrue(any(r["target"] == "Q1" and "甲指标" in r["detail"] for r in res), res)
        self.assertTrue(any(r["target"] == "E1" for r in res), res)
        self.assertFalse(any(r["target"] == "Q2" for r in res), res)

    def test_partial_indicators_only_unlinked_one_flagged(self):
        c = {"requirement": _req({"id": "Q1", "text": "a", "indicators": [
                {"id": "I1", "text": "登记存续状态"}, {"id": "I2", "text": "参保人数"}]}),
             "evidence": [{"id": "E1", "question": "Q1", "kind": "fact", "indicators": ["I1"], "claim": "公示系统显示企业仍在营业"}]}
        res = _g3(gaps.check(_rated(c)))
        self.assertEqual([r["target"] for r in res], ["Q1"])
        self.assertIn("参保人数", res[0]["detail"])

    def test_truly_missing_indicator_flagged(self):
        c = {"requirement": _req({"id": "Q1", "text": "a", "indicators": ["保险记录"]}),
             "evidence": [{"id": "E1", "question": "Q1", "kind": "fact", "claim": "无关内容"}]}
        self.assertEqual(len(_g3(gaps.check(_rated(c)))), 1)

    def test_retracted_linked_evidence_does_not_count(self):
        c = {"requirement": _req({"id": "Q1", "text": "a", "indicators": [{"id": "I1", "text": "保险记录"}]}),
             "evidence": [{"id": "E1", "question": "Q1", "kind": "fact", "indicators": ["I1"], "status": "retracted",
                           "claim": "保险记录显示已投保"}]}
        res = _g3(gaps.check(_rated(c)))
        self.assertEqual(len(res), 1)
        self.assertIn("撤回", res[0]["detail"])

    def test_weak_source_linked_evidence_is_insufficient(self):
        c = {"sources": [{"id": "S1", "publisher": "论坛", "url": "https://forum.example.invalid/1", "reliability": "F"}],
             "requirement": _req({"id": "Q1", "text": "a", "indicators": [{"id": "I1", "text": "保险记录"}]}),
             "evidence": [{"id": "E1", "source": "S1", "question": "Q1", "kind": "fact", "indicators": ["I1"],
                           "claim": "有人说保险记录显示已投保"}]}
        res = _g3(gaps.check(_rated(c)))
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
        res = _g3(gaps.check(_rated(c)))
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
        # changed after independent review (P1-4): a "no record" used against a hypothesis under another kind
        # is not silently accepted; G5 asks to check the kind/coverage. A03/consistency key on kind == absence.
        ev = {"id": "E1", "kind": "fact", "claim": "官方登记库查询结果：没有记录", "contradicts": ["H1"]}
        g5, a03, unb = self._flags(ev)
        self.assertTrue(g5 and "需核实" in g5[0]["detail"])
        self.assertEqual((a03, unb), ([], False))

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


class ReviewFindingsTests(unittest.TestCase):
    """Inputs taken from the independent code review of the first R11 candidate (P1 = would-be new misses)."""
    H = [{"id": "H1", "text": "有记录"}, {"id": "H2", "text": "无记录"}]

    def _flags(self, ev):
        return G5CoverageTests._flags(self, ev)

    def _case(self, ev):
        return G5CoverageTests._case(self, ev)

    def test_p1_1_ordinary_only_word_is_not_a_coverage_statement(self):
        ev = {"id": "E1", "kind": "absence", "claim": "论坛只有零星帖子，未查到投诉", "contradicts": ["H1"]}
        g5, a03, unb = self._flags(ev)
        self.assertTrue(g5 and a03 and unb)

    def test_p1_1_absence_kind_needs_structured_coverage_for_ach(self):
        ev = {"id": "E1", "kind": "absence", "claim": "查不到诉讼", "note": "该网只收录公开文书", "contradicts": ["H1"]}
        g5, a03, unb = self._flags(ev)
        self.assertTrue(a03)              # old A03 reported this; it must not be relaxed

    def test_p1_2_placeholder_with_punctuation_or_longer(self):
        for ph in ("无。", "（无）", "待补充说明", "暂无相关信息", " N/A "):
            ev = {"id": "E1", "kind": "absence", "claim": "未查到", "contradicts": ["H1"], "coverage": ph}
            g5, a03, unb = self._flags(ev)
            self.assertTrue(g5 and a03 and unb, ph)

    def test_p1_3_failure_in_english_or_unfinished(self):
        for cov in ("court site (search failed)", "法院网，查询未完成"):
            ev = {"id": "E1", "kind": "absence", "claim": "未查到", "contradicts": ["H1"], "coverage": cov}
            g5, a03, unb = self._flags(ev)
            self.assertTrue(g5 and a03 and unb, cov)
            self.assertIn("失败", g5[0]["detail"])

    def test_p1_4_not_found_used_against_hypothesis_with_other_kind_needs_check(self):
        for kind, claim in (("fact", "裁判文书网查不到诉讼"), ("reported", "记者称未查到该公司注册信息")):
            ev = {"id": "E1", "kind": kind, "claim": claim, "contradicts": ["H1"]}
            g5 = self._flags(ev)[0]
            self.assertTrue(g5, kind)
            self.assertIn("需核实", g5[0]["detail"])

    def test_p2_3_failure_words_in_claim_body_do_not_mark_search_failed(self):
        for claim, cov in (("未查到该公司融资失败的报道", "36氪、企查查 2020-2026"), ("未查到超时罚款记录", "交通局公示 2024-2026"),
                           ("未查到诉讼", "法院网 状态 500 条以内结果全部浏览")):
            ev = {"id": "E1", "kind": "absence", "claim": claim, "contradicts": ["H1"], "coverage": cov}
            self.assertEqual(self._flags(ev), ([], [], False), claim)

    def test_p2_4_coverage_dict_with_chinese_keys_or_list_of_dicts(self):
        for cov in ({"渠道": "裁判文书网", "范围": "2015-2026"}, [{"channel": "裁判文书网"}]):
            ev = {"id": "E1", "kind": "absence", "claim": "未查到", "contradicts": ["H1"], "coverage": cov}
            self.assertEqual(self._flags(ev), ([], [], False), cov)

    def test_p2_2_retracted_absence_not_reported_by_g5(self):
        c = {"evidence": [{"id": "E1", "kind": "absence", "claim": "未查到", "status": "withdrawn"},
                          {"id": "E2", "kind": "absence", "claim": "未查到", "retracted": True}]}
        self.assertFalse([r for r in gaps.check(c) if r["code"] == "G5"])

    def _g3(self, subq, evs, sources=None):
        c = {"requirement": _req(subq), "evidence": evs, "sources": sources or [
            {"id": "S1", "publisher": "p", "url": "https://a.example.invalid/1", "reliability": "B"}]}
        return _g3(gaps.check(c)), {r["indicator"]: r["status"] for r in gaps.indicator_status(c)[1]}

    def test_p2_5_id_wins_over_other_indicators_text(self):
        res, st = self._g3({"id": "Q1", "text": "a", "indicators": [{"id": "A", "text": "B"}, {"id": "B", "text": "C"}]},
                           [{"id": "E1", "source": "S1", "question": "Q1", "kind": "fact", "indicators": ["B"], "claim": "c 记录"}])
        self.assertEqual(st["B"], "已关联")
        self.assertNotEqual(st["A"], "已关联")

    def test_p2_5_duplicate_indicator_ids_flagged(self):
        res, st = self._g3({"id": "Q1", "text": "a", "indicators": [{"id": "I1", "text": "甲"}, {"id": "I1", "text": "乙"}]},
                           [{"id": "E1", "source": "S1", "question": "Q1", "kind": "fact", "indicators": ["I1"], "claim": "甲"}])
        self.assertTrue(any("重复" in r["detail"] for r in res), res)

    def test_p2_5_bad_indicators_format_reported(self):
        res, st = self._g3({"id": "Q1", "text": "a", "indicators": [{"id": "I1", "text": "甲"}]},
                           [{"id": "E1", "source": "S1", "question": "Q1", "kind": "fact", "indicators": {"I1": True}, "claim": "甲"}])
        self.assertTrue(any(r["target"] == "E1" and "格式" in r["detail"] for r in res), res)

    def test_p2_5_link_without_question_not_counted(self):
        res, st = self._g3({"id": "Q1", "text": "a", "indicators": [{"id": "I1", "text": "甲"}]},
                           [{"id": "E1", "source": "S1", "kind": "fact", "indicators": ["I1"], "claim": "甲记录"}])
        self.assertNotEqual(st["I1"], "已关联")
        self.assertTrue(any(r["target"] == "E1" for r in res), res)

    def test_p2_5_unrated_or_compound_weak_reliability_is_insufficient(self):
        for rel in (None, "E5", "f"):
            src = {"id": "S1", "publisher": "p", "url": "https://a.example.invalid/1"}
            if rel:
                src["reliability"] = rel
            res, st = self._g3({"id": "Q1", "text": "a", "indicators": [{"id": "I1", "text": "甲"}]},
                               [{"id": "E1", "source": "S1", "question": "Q1", "kind": "fact", "indicators": ["I1"], "claim": "甲"}], [src])
            self.assertEqual(st["I1"], "证据不足", rel)

    def test_p2_5_list_source_does_not_crash(self):
        res, st = self._g3({"id": "Q1", "text": "a", "indicators": [{"id": "I1", "text": "甲"}]},
                           [{"id": "E1", "source": ["S1"], "question": "Q1", "kind": "fact", "indicators": ["I1"], "claim": "甲"}])
        self.assertIn("I1", st)

    def test_p2_6_legacy_literal_from_absence_or_retracted_not_observed(self):
        for ev in ({"id": "E1", "question": "Q1", "kind": "absence", "claim": "未查到参保人数", "coverage": "社保公示"},
                   {"id": "E1", "question": "Q1", "kind": "fact", "status": "retracted", "claim": "参保人数 30"}):
            res, st = self._g3({"id": "Q1", "text": "a", "indicators": ["参保人数"]}, [ev])
            self.assertEqual(len(res), 1, ev)


class SecondReviewFindingsTests(unittest.TestCase):
    """Inputs from the independent re-review of candidate two (P1-A..D: reported by b2d9ef3, silent in a49608b)."""
    H = ReviewFindingsTests.H

    def _flags(self, ev):
        return G5CoverageTests._flags(self, ev)

    def _case(self, ev):
        return G5CoverageTests._case(self, ev)

    def test_p1a_failed_status_words_in_coverage_dict(self):
        for st in ("timeout", "查询超时", "timed out"):
            ev = {"id": "E1", "kind": "absence", "claim": "未查到诉讼", "contradicts": ["H1"],
                  "coverage": {"channels": "法院网", "status": st}}
            g5, a03, unb = self._flags(ev)
            self.assertTrue(g5 and a03 and unb, st)

    def test_p1a_dict_without_channel_or_scope_is_not_valid(self):
        ev = {"id": "E1", "kind": "absence", "claim": "未查到诉讼", "contradicts": ["H1"],
              "coverage": {"searched_at": "2026-12-01", "note": "待补充"}}
        g5, a03, unb = self._flags(ev)
        self.assertTrue(g5 and a03 and unb)

    def test_p1a_dict_with_chinese_channel_key_still_valid(self):
        ev = {"id": "E1", "kind": "absence", "claim": "未查到诉讼", "contradicts": ["H1"],
              "coverage": {"渠道": "裁判文书网", "范围": "2015-2026 当事人名称"}}
        g5, a03, unb = self._flags(ev)
        self.assertFalse(g5 or a03 or unb)

    def test_p1b_search_failure_stated_in_claim(self):
        for claim, cov in (("检索失败，未查到", "裁判文书网"), ("法院网查询超时，未查到记录", "法院网 2015-2026")):
            ev = {"id": "E1", "kind": "absence", "claim": claim, "contradicts": ["H1"], "coverage": cov}
            g5, a03, unb = self._flags(ev)
            self.assertTrue(g5 and a03 and unb, claim)
            self.assertEqual(gaps.coverage_state(ev), "failed", claim)

    def test_p1b_failure_as_topic_not_search_failure(self):
        ev = {"id": "E1", "kind": "absence", "claim": "未查到融资失败的报道", "contradicts": ["H1"],
              "coverage": "百度新闻 2024-2026 公司全称"}
        self.assertEqual(gaps.coverage_state(ev), "valid")

    def test_p1c_mislabeled_with_ach_dict(self):
        c = G5CoverageTests._case(self, {"id": "E1", "kind": "fact", "claim": "裁判文书网查不到诉讼",
                                        "ach": {"H1": "II", "H2": "N"}})
        g5 = [r for r in gaps.check(c) if r["code"] == "G5"]
        self.assertTrue(g5 and "需核实" in g5[0]["detail"], g5)

    def test_p1d_sub_questions_without_id_keep_all_indicators(self):
        c = {"requirement": _req({"text": "a", "indicators": [{"id": "I1", "text": "参保人数"}]},
                                 {"text": "b", "indicators": [{"id": "I2", "text": "纳税记录"}]}), "evidence": []}
        issues, rows = gaps.indicator_status(c)
        got = sorted((r.get("question"), r.get("indicator_id") or r.get("id")) for r in rows)
        details = " ".join(r["detail"] for r in _g3(issues))
        self.assertIn("参保人数", details)
        self.assertIn("纳税记录", details)
        self.assertEqual(len(rows), 2, rows)

    def test_p1d_duplicate_sub_question_id_reported(self):
        c = {"requirement": _req({"id": "Q1", "text": "a", "indicators": [{"id": "I1", "text": "参保人数"}]},
                                 {"id": "Q1", "text": "b", "indicators": [{"id": "I2", "text": "纳税记录"}]}), "evidence": []}
        issues, rows = gaps.indicator_status(c)
        details = " ".join(r["detail"] for r in _g3(issues))
        self.assertIn("参保人数", details)
        self.assertIn("纳税记录", details)
        self.assertIn("子问题 id 重复", details)


class ThirdReviewFindingsTests(unittest.TestCase):
    """Re-check of candidate three: legitimate channel dicts judged placeholder (false alarm); "result" unit exclusion."""
    H = ReviewFindingsTests.H

    def _case(self, ev):
        return G5CoverageTests._case(self, ev)

    def test_channel_key_variants_are_valid(self):
        for cov in ({"检索渠道": "裁判文书网", "时间范围": "2015-2026"}, {"数据源": "企查查"},
                    {"data_source": "court portal", "period": "2015-2026"},
                    {"url": "https://court.example.invalid", "period": "2015-2026"},
                    {"channels": [{"name": "裁判文书网"}]}):
            ev = {"id": "E1", "kind": "absence", "claim": "未查到诉讼", "contradicts": ["H1"], "coverage": cov}
            self.assertEqual(gaps.coverage_state(ev), "valid", cov)

    def test_http_code_followed_by_word_result_still_failed(self):
        ev = {"id": "E1", "kind": "absence", "claim": "未查到", "coverage": "court site http 503 result page"}
        self.assertEqual(gaps.coverage_state(ev), "failed")


class FinalReviewFindingsTests(unittest.TestCase):
    """Final review of f5f2938: non-channel keys counted as channels (P1-1); "not found" used to support (P2-1)."""
    H = ReviewFindingsTests.H

    def _case(self, ev):
        return G5CoverageTests._case(self, ev)

    def _flags(self, ev):
        return G5CoverageTests._flags(self, ev)

    def test_date_time_cost_keys_are_not_channels(self):
        for cov in ({"query_date": "2026-01-01"}, {"system_time": "2026-01-01"}, {"source_date": "2026-01"},
                    {"resource_cost": "100元"}, {"site_visit_time": "上午"}, {"curl_note": "x"},
                    {"source": {"date": "2026"}}):
            ev = {"id": "E1", "kind": "absence", "claim": "未查到诉讼", "contradicts": ["H1"], "coverage": cov}
            g5, a03, unb = self._flags(ev)
            self.assertTrue(g5 and a03 and unb, cov)

    def test_search_absence_used_to_support_is_mislabeled(self):
        c = self._case({"id": "E1", "kind": "fact", "claim": "裁判文书网未查到该公司诉讼", "supports": ["H2"]})
        g5 = [r for r in gaps.check(c) if r["code"] == "G5"]
        self.assertTrue(g5 and "需核实" in g5[0]["detail"], g5)

    def test_inspection_finding_supporting_is_not_absence(self):
        c = self._case({"id": "E1", "kind": "fact", "claim": "检测报告载明：未发现泡水、火烧痕迹", "supports": ["H2"]})
        self.assertEqual([r for r in gaps.check(c) if r["code"] == "G5"], [])


class M023RequirementMetTests(unittest.TestCase):
    """M-023: an explicit link says the evidence is about the indicator; it does not say the indicator's requirement
    is met. Three separate dimensions: link / requirement met / reliability."""

    def _run(self, ind, ev):
        c = _rated({"requirement": _req({"id": "Q1", "text": "主管部门怎么说", "indicators": [ind]}),
                    "evidence": [dict(e, question="Q1") for e in ev]})
        issues, rows = gaps.indicator_status(c)
        return _g3(issues), {r["indicator"]: r for r in rows}

    I = {"id": "I1", "text": "主管部门书面答复"}

    def test_01_inquiry_sent_no_reply_with_status(self):
        g3, rows = self._run(self.I, [{"id": "E1", "kind": "fact", "status": "pending", "indicators": ["I1"],
                                       "claim": "已向主管部门发出书面询问"}])
        self.assertNotEqual(rows["I1"].get("met"), "是")
        self.assertTrue(g3)

    def test_01b_m023_repro_pending_text_fact_kind(self):
        g3, rows = self._run(self.I, [{"id": "E1", "kind": "fact", "indicators": ["I1"],
                                       "claim": "向州采购部门书面询问A包是否须认证，截至2026-12-09未答复（处理中）"}])
        self.assertEqual(rows["I1"].get("met"), "需核实")
        self.assertTrue(g3)

    def test_02_formal_reply_received(self):
        g3, rows = self._run(self.I, [{"id": "E1", "kind": "fact", "indicators": ["I1"],
                                       "claim": "收到主管部门书面答复：A 包无需认证"}])
        self.assertEqual((rows["I1"]["status"], rows["I1"].get("met")), ("已关联", "是"))
        self.assertEqual(g3, [])

    def test_03_applied_not_approved(self):
        ind = {"id": "I1", "text": "二级认证", "requires_stage": "approved"}
        g3, rows = self._run(ind, [{"id": "E1", "kind": "fact", "status": "applied", "indicators": ["I1"],
                                    "claim": "公司已提交二级认证申请"}])
        self.assertEqual(rows["I1"].get("met"), "否")
        self.assertTrue(g3)

    def test_04_valid_approval_document(self):
        ind = {"id": "I1", "text": "二级认证", "requires_stage": "approved"}
        g3, rows = self._run(ind, [{"id": "E1", "kind": "fact", "stage": "approved", "indicators": ["I1"],
                                    "claim": "认证机构签发二级认证证书，编号 X-1，有效期至 2029 年"}])
        self.assertEqual(rows["I1"].get("met"), "是")
        self.assertEqual(g3, [])

    def test_04b_plan_published_is_not_construction_started(self):
        ind = {"id": "I1", "text": "工程开工", "requires_stage": "under_construction"}
        g3, rows = self._run(ind, [{"id": "E1", "kind": "fact", "stage": "announced", "indicators": ["I1"],
                                    "claim": "市政公布工程规划"}])
        self.assertEqual(rows["I1"].get("met"), "否")
        self.assertTrue(g3)

    def test_05_link_covers_part_of_requirement(self):
        g3, rows = self._run(self.I, [{"id": "E1", "kind": "fact", "indicators": [{"id": "I1", "met": "partial"}],
                                       "claim": "主管部门书面答复只回答了 A 包，没有回答聚合条款"}])
        self.assertEqual(rows["I1"].get("met"), "部分")
        self.assertTrue(g3)

    def test_06_field_says_met_but_text_says_pending(self):
        g3, rows = self._run(self.I, [{"id": "E1", "kind": "fact", "indicators": [{"id": "I1", "met": "yes"}],
                                       "claim": "已发出询问，尚未收到答复"}])
        self.assertEqual(rows["I1"].get("met"), "需核实")
        self.assertTrue(g3)

    def test_06b_listing_price_linked_to_sale_price(self):
        ind = {"id": "I1", "text": "同街实际成交价"}
        g3, rows = self._run(ind, [{"id": "E1", "kind": "fact", "indicators": ["I1"], "claim": "中介挂牌指导价 135–140 万"}])
        self.assertEqual(rows["I1"].get("met"), "需核实")
        self.assertTrue(g3)

    def test_07_unknown_status_not_passed(self):
        g3, rows = self._run(self.I, [{"id": "E1", "kind": "fact", "status": "unknown", "indicators": ["I1"],
                                       "claim": "主管部门答复情况"}])
        self.assertEqual(rows["I1"].get("met"), "未知")
        self.assertTrue(g3)
        ind = {"id": "I1", "text": "二级认证", "requires_stage": "approved"}
        g3, rows = self._run(ind, [{"id": "E1", "kind": "fact", "indicators": ["I1"], "claim": "二级认证相关材料"}])
        self.assertEqual(rows["I1"].get("met"), "未知")
        self.assertTrue(g3)

    def test_08_retracted(self):
        g3, rows = self._run(self.I, [{"id": "E1", "kind": "fact", "status": "retracted", "indicators": ["I1"],
                                       "claim": "收到主管部门书面答复"}])
        self.assertEqual(rows["I1"]["status"], "已撤回或无效")
        self.assertTrue(g3)

    def test_09_met_evidence_no_false_alarm_and_unchanged_elsewhere(self):
        c = _rated({"requirement": _req({"id": "Q1", "text": "a", "indicators": [self.I]}),
                    "hypotheses": [{"id": "H1", "text": "须认证"}, {"id": "H2", "text": "无需认证"}],
                    "evidence": [{"id": "E1", "question": "Q1", "kind": "fact", "indicators": [{"id": "I1", "met": "yes"}],
                                  "claim": "收到主管部门书面答复：A 包无需认证", "supports": ["H2"]}]})
        self.assertEqual(_g3(gaps.check(c)), [])
        import copy
        base = copy.deepcopy(c); del base["evidence"][0]["indicators"]
        self.assertEqual(ach.analyse(copy.deepcopy(c))["scores"], ach.analyse(base)["scores"])

    def test_10_legacy_case_unchanged(self):
        c = {"requirement": _req({"id": "Q1", "text": "a", "indicators": ["主管部门书面答复"]}),
             "evidence": [{"id": "E1", "source": "S1", "question": "Q1", "kind": "fact", "claim": "主管部门书面答复：无需认证"}]}
        issues, rows = gaps.indicator_status(c)
        self.assertEqual(_g3(issues), [])
        self.assertEqual(rows[0]["status"], "关联不明确")


class CloseoutReviewTests(unittest.TestCase):
    """Independent review of e6bc629: unrecognised values must not pass (P1-1); "检索未发现" used to support (P1-2)."""
    H = ReviewFindingsTests.H

    def _run(self, ind, ev):
        return M023RequirementMetTests._run(self, ind, ev)

    def _case(self, ev):
        return G5CoverageTests._case(self, ev)

    def _flags(self, ev):
        return G5CoverageTests._flags(self, ev)

    I = {"id": "I1", "text": "主管部门书面答复"}

    def test_p1_1_rejected_is_not_met(self):
        for st in ("rejected", "驳回", "未答复"):
            g3, rows = self._run(self.I, [{"id": "E1", "kind": "fact", "indicators": ["I1"], "claim": "x", "status": st}])
            self.assertEqual(rows["I1"]["met"], "否", st)

    def test_p1_1_unrecognised_status_needs_checking(self):
        for st in ("under review", "weird_value"):
            g3, rows = self._run(self.I, [{"id": "E1", "kind": "fact", "indicators": ["I1"], "claim": "x", "status": st}])
            self.assertNotEqual(rows["I1"]["met"], "是", st)
            self.assertTrue(g3, st)

    def test_p1_1_recognised_ok_status_still_passes(self):
        g3, rows = self._run(self.I, [{"id": "E1", "kind": "fact", "indicators": ["I1"], "claim": "收到书面答复", "status": "valid"}])
        self.assertEqual(rows["I1"]["met"], "是")

    def test_p1_1_unrecognised_met_or_stage_is_unknown(self):
        for link in ({"id": "I1", "met": "maybe"}, {"id": "I1", "met": 0}, {"id": "I1", "met": ""}):
            g3, rows = self._run(self.I, [{"id": "E1", "kind": "fact", "indicators": [link], "claim": "x"}])
            self.assertEqual(rows["I1"]["met"], "未知", link)
        ind = {"id": "I1", "text": "认证", "requires_stage": "获批"}
        g3, rows = self._run(ind, [{"id": "E1", "kind": "fact", "indicators": ["I1"], "claim": "x", "stage": "approved"}])
        self.assertEqual(rows["I1"]["met"], "未知")

    def test_p1_2_search_found_nothing_used_to_support(self):
        for ev in ({"id": "E1", "kind": "fact", "claim": "裁判文书网检索未发现该公司诉讼", "supports": ["H2"]},
                   {"id": "E1", "kind": "fact", "claim": "搜索后未发现该公司诉讼", "ach": {"H1": "I", "H2": "CC"}}):
            g5 = [r for r in gaps.check(self._case(ev)) if r["code"] == "G5"]
            self.assertTrue(g5, ev)

    def test_p2_1_feed_or_timeline_keys_are_channels(self):
        for cov in ({"rss_feeds": "某行业新闻源"}, {"candidate_sites": "法院网"}, {"timeline_db": "裁判文书网"}):
            ev = {"id": "E1", "kind": "absence", "claim": "未查到诉讼", "contradicts": ["H1"], "coverage": cov}
            self.assertEqual(gaps.coverage_state(ev), "valid", cov)

    def test_p2_5_evidence_without_id_not_merged(self):
        g3, rows = self._run(self.I, [{"kind": "fact", "indicators": ["I1"], "claim": "x", "status": "pending"},
                                      {"kind": "fact", "indicators": ["I1"], "claim": "y", "status": "rejected"}])
        self.assertEqual(rows["I1"]["met"], "否")

    def test_p2_2_more_pending_wordings_need_checking(self):
        for claim in ("尚在审核中，未出结果", "还没有回复", "Application under review, no reply yet"):
            g3, rows = self._run(self.I, [{"id": "E1", "kind": "fact", "indicators": ["I1"], "claim": claim}])
            self.assertEqual(rows["I1"]["met"], "需核实", claim)


class M026DateOnlyCoverageTests(unittest.TestCase):
    """M-026: a value that is only a date or time says when, not where; it never makes coverage valid."""
    H = ReviewFindingsTests.H

    def _case(self, ev):
        return G5CoverageTests._case(self, ev)

    def _flags(self, ev):
        return G5CoverageTests._flags(self, ev)

    def _ev(self, cov):
        return {"id": "E1", "kind": "absence", "claim": "未查到诉讼", "contradicts": ["H1"], "coverage": cov}

    def test_known_date_only_keys_flagged(self):
        for cov in ({"sources_updated": "2026-12-01"}, {"news_datetime": "2026-12"}, {"db_last_update": "2026-12-01"},
                    {"channel_checked_at": "2026-12-01"}):
            g5, a03, unb = self._flags(self._ev(cov))
            self.assertTrue(g5 and a03 and unb, cov)

    def test_other_date_or_time_values_flagged(self):
        for cov in ({"source": "2026年12月1日"}, {"channels": "2026-12-01 10:30"}, {"platform": "2026/12/01–2026/12/05"},
                    "2026-12-01", {"db": "20261201"}):
            self.assertNotEqual(gaps.coverage_state(self._ev(cov)), "valid", cov)

    def test_nested_date_only_flagged(self):
        for cov in ({"channels": [{"name": "2026-12-01"}]}, {"sources": {"checked": "2026-12-01T10:00Z"}}):
            self.assertNotEqual(gaps.coverage_state(self._ev(cov)), "valid", cov)

    def test_channel_name_with_date_valid(self):
        for cov in ({"sources_updated": "裁判文书网（2026-12-01 更新）"}, {"channels": "裁判文书网 2015-2026"},
                    "裁判文书网，2026-12-01 检索", {"channels": [{"name": "court portal", "date": "2026-12-01"}]}):
            self.assertEqual(gaps.coverage_state(self._ev(cov)), "valid", cov)

    def test_channel_plus_period_valid(self):
        g5, a03, unb = self._flags(self._ev({"channels": "裁判文书网、地方法院网", "period": "2015-01-01 至 2026-12-01"}))
        self.assertFalse(g5 or a03 or unb)

    def test_empty_placeholder_failed_unchanged(self):
        self.assertEqual(gaps.coverage_state(self._ev("")), "missing")
        self.assertEqual(gaps.coverage_state(self._ev({"channels": "待补充"})), "placeholder")
        self.assertEqual(gaps.coverage_state(self._ev({"channels": "法院网", "status": "failed"})), "failed")

    def test_m023_unaffected(self):
        g3, rows = M023RequirementMetTests._run(self, {"id": "I1", "text": "主管部门书面答复"},
                                                [{"id": "E1", "kind": "fact", "indicators": ["I1"],
                                                  "claim": "书面询问截至2026-12-09未答复（处理中）"}])
        self.assertEqual(rows["I1"]["met"], "需核实")
