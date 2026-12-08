import unittest

from tools.jib.recon import source_map as sm


def req(subs):
    return {"question": "是否代理深圳供应商的产品在澳洲销售", "decision": "是否签约", "sub_questions": subs}


class SourceMapTests(unittest.TestCase):
    def test_registry_loads_and_topics(self):
        self.assertGreaterEqual(len(sm.load()), 20)
        self.assertIn("compliance", sm.topics_of("产品是否符合澳洲安全标准认证"))
        self.assertEqual(sm.jurisdictions_of("在澳洲销售"), ["AU"])

    def test_suggest_official_first(self):
        s = sm.suggest(["litigation"], ["CN"])
        self.assertEqual(s[0]["id"], "CN-WENSHU")
        self.assertNotIn("AU-COURT", [c["id"] for c in s])

    def test_subject_only_and_no_official(self):
        r = req([{"id": "Q1", "text": "产品能否取得澳洲认证准入", "sources": ["对方提供的证书", "对方官网"]}])
        codes = {i["code"] for i in sm.check(r)}
        self.assertIn("S01", codes)
        self.assertIn("S02", codes)

    def test_good_plan_passes(self):
        r = req([{"id": "Q1", "text": "产品能否取得澳洲认证准入", "sources": ["CEC 认可产品清单", "EESS 注册查询", "对方提供的证书"]}])
        self.assertEqual(sm.check(r), [])

    def test_jurisdiction_gap(self):
        r = req([{"id": "Q1", "text": "产品是否符合澳洲安全标准认证", "sources": ["全国认证认可信息公共服务平台"]}])
        codes = {i["code"] for i in sm.check(r)}
        self.assertIn("S04", codes)

    def test_same_family_aggregator_and_media(self):
        r = req([{"id": "Q1", "text": "供应商口碑", "sources": ["新闻与行业媒体", "对方官网新闻稿"]}])
        self.assertIn("S03", {i["code"] for i in sm.check(r)})

    def test_foreign_entity_not_given_au_registry(self):
        # T1 (RECON-002 R3-5 test) found ABN/ASIC suggested for a Vietnamese factory
        s = [c["id"] for c in sm.suggest(sm.topics_of("工厂主体是否存续"), sm.jurisdictions_of("越南平阳的工厂主体是否存续"))]
        self.assertIn("VN-NBR", s)
        self.assertNotIn("AU-ABN", s)
        self.assertFalse([c for c in sm.suggest(["entity_existence"], ["XX"]) if c["kind"] == "official"])

    def test_limits_reported(self):
        r = req([{"id": "Q1", "text": "深圳供应商是否涉诉", "sources": ["中国裁判文书网"]}])
        sm.check(r)
        self.assertTrue(any("查不到" in x or "不公开" in x for x in r["sub_questions"][0]["_source_limits"]))


if __name__ == "__main__":
    unittest.main()
