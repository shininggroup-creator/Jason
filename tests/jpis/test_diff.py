import unittest
from jpis import diff


def A(addr, gh=1_000_000, tags=None, t="house", **pr):
    p = {"guide_high": gh, "guide_low": gh - 50_000}; p.update(pr)
    return {"address": addr, "prop_type": t, "prices": p, "tags": tags or []}


class TestDiff(unittest.TestCase):
    def test_compare(self):
        prev = [A("a"), A("b"), A("c")]
        cur = [A("c"), A("a"), A("d")]
        r = diff.compare_rankings(prev, cur, top_n=2)["house"]
        self.assertEqual(r["new_listings"], ["d"]); self.assertEqual(r["gone"], ["b"])
        self.assertIn("c", r["entered_top"]); self.assertIn("b", r["left_top"])
        self.assertIn(("a", 1, 2), r["moves"])

    def test_price_change_and_alerts(self):
        ch = diff.price_changes([A("a", 1_000_000)], [A("a", 950_000)])
        self.assertEqual(ch[0]["pct"], -5.0)
        al = diff.major_alerts([A("a", tags=[diff.MAJOR_TAG], comps_value=1.2e6, suggested_max=1.0e6, expected_sale=1.05e6, walk_away=1.1e6),
                                A("v", tags=[diff.MAJOR_TAG], comps_value=1.28e6, suggested_max=1.18e6, expected_sale=1.31e6, walk_away=1.255e6),
                                A("b", tags=["降价 5% 后性价比明显提高"], expected_sale=9e5, suggested_max=9.5e5),
                                A("c", gh=2e6, tags=[diff.MAJOR_TAG], comps_value=3e6, suggested_max=2e6)], 1_250_000)
        self.assertEqual(len(al), 2)

    def test_render_baseline(self):
        self.assertIn("基线", "\n".join(diff.render({}, [], [], None)))


class TestNoChange(unittest.TestCase):
    def test_no_change_line(self):
        cmp_ = diff.compare_rankings([A("a")], [A("a")])
        self.assertIn("没有变化", "\n".join(diff.render(cmp_, [], [], "2026-12-08")))
