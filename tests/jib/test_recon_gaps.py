import unittest

from tools.jib.recon import gaps


def case():
    return {
        "requirement": {"question": "是否与虚构供应商签独家代理", "sub_questions": [
            {"id": "Q1", "text": "主体是否真实存续", "indicators": ["登记存续", "参保人数"]},
            {"id": "Q2", "text": "产品是否取得澳洲认证", "indicators": ["清单在列"]}]},
        "hypotheses": [{"id": "H1"}, {"id": "H2"}],
        "evidence": [
            {"id": "E1", "question": "Q1", "claim": "公示系统显示登记存续", "supports": ["H1", "H2"]},
            {"id": "E2", "question": "Q1", "claim": "裁判文书网查不到诉讼", "supports": ["H1", "H2"]},
        ],
    }


class GapTests(unittest.TestCase):
    def test_core_gaps(self):
        res = gaps.check(case())
        got = {(r["code"], r["target"]) for r in res}
        self.assertIn(("G1", "Q2"), got)
        self.assertIn(("G2", "H1,H2"), got)
        self.assertIn(("G5", "E2"), got)
        self.assertTrue(any(r["code"] == "G3" and "参保" in r["detail"] for r in res))
        self.assertFalse(any(r["code"] == "G3" and "登记存续" in r["detail"] for r in res))

    def test_absence_with_limit_ok_and_discriminating_evidence(self):
        c = case()
        c["evidence"][1]["claim"] = "裁判文书网查不到诉讼（该网只收录公开文书，查不到不等于没有）"
        c["evidence"][0]["supports"] = ["H1"]
        codes = {r["code"] for r in gaps.check(c)}
        self.assertNotIn("G5", codes)
        self.assertNotIn("G2", codes)

    def test_domain_coverage(self):
        res = gaps.check(case(), "import_supplier")
        ids = {r["target"] for r in res if r["code"] == "G4"}
        self.assertIn("D07", ids)          # importer product liability not asked
        self.assertNotIn("D01", ids)       # entity existence covered
        self.assertGreater(len(gaps.domain_items("import_supplier")), 10)


if __name__ == "__main__":
    unittest.main()
