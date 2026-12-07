import unittest

import _helpers  # noqa: F401
from tools.jib.common import find_quantities, normalize_quantity, parse_cn_small, split_sentences, find_tables


class TestNormalize(unittest.TestCase):
    def test_cn_units(self):
        self.assertEqual(normalize_quantity("3.5亿"), 3.5e8)
        self.assertEqual(normalize_quantity("120万"), 1.2e6)
        self.assertEqual(normalize_quantity("3千"), 3000)
        self.assertEqual(normalize_quantity("2百万"), 2e6)
        self.assertEqual(normalize_quantity("1.5万亿"), 1.5e12)

    def test_en_units(self):
        self.assertEqual(normalize_quantity("1.2 billion"), 1.2e9)
        self.assertEqual(normalize_quantity("3 million"), 3e6)
        self.assertEqual(normalize_quantity("5k"), 5000)
        self.assertEqual(normalize_quantity("$3M"), 3e6)
        self.assertEqual(normalize_quantity("US$2B"), 2e9)
        self.assertEqual(normalize_quantity("1,234.5"), 1234.5)

    def test_kinds(self):
        kinds = [q.kind for q in find_quantities("3% 2 个百分点 25 个基点 4 pp 5 percent")]
        self.assertEqual(kinds, ["pct", "pp", "bp", "pp", "pct"])

    def test_year_and_ids_skipped(self):
        qs = find_quantities("2026年12月 SK-123 Q3 FY2026")
        self.assertTrue(all(not q.comparable for q in qs))

    def test_cn_small(self):
        self.assertEqual(parse_cn_small("三"), 3)
        self.assertEqual(parse_cn_small("十二"), 12)
        self.assertEqual(parse_cn_small("二十"), 20)
        self.assertEqual(parse_cn_small("两"), 2)
        self.assertIsNone(parse_cn_small("abc"))

    def test_split_sentences(self):
        s = split_sentences("第一句。第二句；Third one. Value 3.5 here")
        self.assertEqual(len(s), 4)

    def test_tables(self):
        t = find_tables("| a | b |\n|---|---|\n| x | 1 |\n| y | 2 |\n")
        self.assertEqual(len(t), 1)
        self.assertEqual(len(t[0].rows), 2)


if __name__ == "__main__":
    unittest.main()
