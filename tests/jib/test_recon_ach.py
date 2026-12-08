import unittest

from tools.jib.recon import ach


def _case():
    S = lambda i, pub, rel="B", **k: dict(id=i, publisher=pub, url=f"https://{pub}.example/{i}", text=f"{pub} 独立报道 {i}", reliability=rel, **k)
    return {
        "question": "供应商是否仍在正常经营",
        "subject_names": ["Acme"],
        "sources": [S("S1", "registry", "A"), S("S2", "court", "A"), S("S3", "customs", "B"), S("S4", "forum", "E")],
        "hypotheses": [{"id": "H1", "text": "正常经营"}, {"id": "H2", "text": "已停业"},
                       {"id": "H3", "text": "对方伪装正常（欺骗）", "deception": True, "indicators": []}],
        "evidence": [
            {"id": "E1", "source": "S1", "claim": "登记状态存续", "supports": ["H1", "H3"], "contradicts": ["H2"]},
            {"id": "E2", "source": "S3", "claim": "上月仍有出口记录", "supports": ["H1", "H3"], "contradicts": ["H2"]},
            {"id": "E3", "source": "S2", "claim": "无破产案件", "supports": ["H1", "H2", "H3"]},
        ],
    }


def _id(case, claim):
    return next(e["id"] for e in case["evidence"] if e["claim"] == claim)


class T(unittest.TestCase):
    def test_least_inconsistent_leads_and_nondiag(self):
        c = _case()
        r = ach.analyse(c)
        self.assertGreater(r["scores"]["H2"], r["scores"]["H1"])
        self.assertEqual(r["leader"], "H1")
        self.assertIn(_id(c, "无破产案件"), r["non_diagnostic"])
        self.assertIn("A01", [f["code"] for f in r["flags"]])  # 欺骗假设无指标

    def test_one_vote_per_group(self):
        c = _case()
        c["sources"].append(dict(id="S5", publisher="registry", url="https://registry.example/S1", text="registry 独立报道 S1", reliability="A"))
        c["evidence"].append({"id": "E4", "source": "S5", "claim": "登记状态存续", "supports": ["H1"], "contradicts": ["H2"]})
        self.assertEqual(ach.analyse(c)["scores"]["H2"], ach.analyse(_case())["scores"]["H2"])

    def test_stop_when_enough(self):
        r = ach.analyse(_case())
        self.assertIn("A04", [f["code"] for f in r["flags"]])  # H2 有两组反证，H1 无反证 -> 可停止

    def test_linchpin_weak_source(self):
        c = _case()
        c["evidence"] = [{"id": "E9", "source": "S4", "claim": "网友称已关门", "supports": ["H2"], "contradicts": ["H1"]}]
        r = ach.analyse(c)
        self.assertIn(_id(c, "网友称已关门"), r["linchpins"])
        self.assertIn("A02", [f["code"] for f in r["flags"]])
        self.assertNotIn("A04", [f["code"] for f in r["flags"]])

    def test_render_chinese(self):
        self.assertIn("竞争性假设矩阵", ach.render(ach.analyse(_case())))


if __name__ == "__main__":
    unittest.main()
