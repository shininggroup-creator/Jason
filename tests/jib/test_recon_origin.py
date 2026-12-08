import unittest

from tools.jib.recon import consistency, model, review


def case():
    return {
        "question": "虚构公司 Nimbus Cold 是否有 40 辆冷链车", "as_of": "2026-12-01",
        "subject_names": ["Nimbus Cold"],
        "sources": [
            {"id": "S1", "publisher": "Nimbus Cold 官网", "url": "https://nimbus.example/about", "reliability": "C",
             "text": "We operate a fleet of 40 refrigerated trucks across Victoria."},
            {"id": "S2", "publisher": "Trade Weekly", "url": "https://tw.example/a", "reliability": "B",
             "text": "Nimbus Cold said in a statement that its refrigerated fleet has grown to forty trucks, rewritten coverage."},
            {"id": "S3", "publisher": "State vehicle register", "url": "https://reg.example/q", "reliability": "A",
             "text": "Registered heavy vehicles for operator: 12."},
        ],
        "evidence": [
            {"id": "E1", "source": "S1", "claim": "有 40 辆冷链车", "kind": "reported", "subject": "fleet", "value": 40},
            {"id": "E2", "source": "S2", "claim": "车队增至 40 辆", "kind": "reported", "subject": "fleet", "value": 40},
        ],
        "conclusions": [{"id": "C1", "text": "D 有 40 辆冷链车", "confidence": "高", "evidence": ["E1", "E2"]}],
    }


class OriginTests(unittest.TestCase):
    def test_origin_detection(self):
        c = case()
        self.assertEqual(model.source_origin(c["sources"][0], c), "subject")
        self.assertEqual(model.source_origin(c["sources"][1], c), "subject_relay")
        self.assertEqual(model.source_origin(c["sources"][2], c), "")

    def test_rewritten_relay_merged_into_one_group(self):
        c = case()
        g = model.independence_groups(c)
        self.assertEqual(g["S1"], g["S2"])          # text is NOT similar; merged by origin
        self.assertNotEqual(g["S1"], g["S3"])

    def test_conclusion_flags(self):
        c = case()
        model.register(c)
        types = {i["type"] for i in consistency.check(c)}
        self.assertIn("依据全为对方自述", types)
        self.assertIn("虚假确定性", types)
        self.assertIn("依据全为对方自述", review.run_all(case())["summary"])

    def test_explicit_origin_and_no_names(self):
        c = case()
        c.pop("subject_names")
        c["sources"][0]["origin"] = "subject"
        self.assertEqual(model.source_origin(c["sources"][1], c), "subject_relay")
        self.assertIn("S2", model.subject_family(c))


if __name__ == "__main__":
    unittest.main()
