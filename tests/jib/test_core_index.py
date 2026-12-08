"""Unified index (separate counts, SK vs SK-JHS, versions, full-index flag) and dedup."""
import csv
import io
import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout

from _core_fixtures import EXPORT
from tools.jib.core import dedup, importer
from tools.jib.core import unified_index as ui


def rec(key, content, title="", cc=True, topics=("KB_FORMAL_FAKE",)):
    return {"record_key": key, "note_id": key.split(":")[-1], "title": title, "content": content,
            "content_complete": cc, "topics": list(topics), "topic_status": "ok" if topics else "unknown"}


def card(sk, name="示例", body="【核心原理】\n内容"):
    return "%s｜%s｜Sample\n领域：S01｜证据等级：B｜审核：候选｜版本：v1.0\n检索关键词：示例; sample\n%s" % (sk, name, body)


class TestCounts(unittest.TestCase):
    def test_counts_are_separate(self):
        records = [rec("note:1", card("SK-001")), rec("note:2", card("SK-005", "另一张")),
                   rec("note:3", card("SK-005", "重复编号的第三张")), rec("note:4", "普通笔记"),
                   rec("note:5", card("SK-JHS-002", "姜卡")), rec("note:6", card("SK-JHS-002", "姜卡二")),
                   rec("note:7", "【技能卡 SK-010】旧卡 | Old\n英文名：Old｜英文检索词：a; b; c; d; e\n类型：方法｜来源：x｜提炼：Kimi｜核对状态：未核对｜可信度：低\n【什么时候用】\n示例")]
        idx = ui.build_index(records)
        st = idx["stats"]
        self.assertEqual(st["notes_total"], 7)
        self.assertEqual((st["cards_total"], st["cards_new"], st["cards_old"]), (6, 5, 1))
        sk = st["series"]["SK"]
        self.assertEqual((sk["cards_total"], sk["unique_ids"], sk["max_id"]), (4, 3, 10))
        self.assertEqual(sk["coverage"], 0.3)
        self.assertEqual([d["id"] for d in sk["duplicate_ids"]], ["SK-005"])
        self.assertEqual(sk["missing_ids"], [2, 3, 4, 6, 7, 8, 9])
        jhs = st["series"]["SK-JHS"]
        self.assertEqual((jhs["cards_total"], jhs["unique_ids"], jhs["max_id"]), (2, 1, 2))
        self.assertEqual(jhs["missing_ids"], [1])
        self.assertEqual([d["id"] for d in jhs["duplicate_ids"]], ["SK-JHS-002"])
        self.assertNotEqual(sk["max_id"], sk["cards_total"])

    def test_empty(self):
        idx = ui.build_index([])
        self.assertIsNone(idx["stats"]["series"]["SK"]["coverage"])
        self.assertFalse(idx["is_full_index"])

    def test_compress_ranges(self):
        self.assertEqual(ui.compress_ranges([1, 2, 3, 5, 7, 8]), ["1-3", "5", "7-8"])


class TestFullIndex(unittest.TestCase):
    def base(self):
        return [rec("note:1", "a"), rec("note:2", "b")]

    def test_full_only_when_all_conditions_hold(self):
        ok = ui.build_index(self.base(), {"expected_count": 2, "failures": [], "pending_changes": []}, {"issues": []})
        self.assertTrue(ok["is_full_index"])
        self.assertEqual(ok["full_index_check"]["reasons"], [])
        cases = [
            (self.base(), None, None, "没有备份清单"),
            (self.base(), {"expected_count": 3}, None, "清单数"),
            ([rec("note:1", "a"), rec("note:2", "b", cc=False)], {"expected_count": 2}, None, "content_complete=false"),
            ([rec("note:1", "a"), rec("note:2", "  ")], {"expected_count": 2}, None, "正文完整数"),
            (self.base(), {"expected_count": 2, "failures": ["x"]}, None, "失败项"),
            (self.base(), {"expected_count": 2, "pending_changes": ["x"]}, None, "未处理变更"),
            (self.base(), {"expected_count": 2}, {"issues": [{"severity": "error", "code": "encoding_error"}]}, "导入错误"),
        ]
        for records, backup, report, needle in cases:
            idx = ui.build_index(records, backup, report)
            self.assertFalse(idx["is_full_index"], needle)
            self.assertTrue(any(needle in r for r in idx["full_index_check"]["reasons"]), (needle, idx["full_index_check"]["reasons"]))

    def test_warnings_do_not_block(self):
        idx = ui.build_index(self.base(), {"expected_count": 2}, {"issues": [{"severity": "warning", "code": "note_id_type"}]})
        self.assertTrue(idx["is_full_index"])


class TestWriteAndVersions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        for d, _, files in os.walk(self.tmp):
            for f in files:
                os.chmod(os.path.join(d, f), 0o644)
        shutil.rmtree(self.tmp)

    def test_fixture_pipeline_outputs(self):
        store = os.path.join(self.tmp, "store")
        out = os.path.join(self.tmp, "v1.0")
        importer.import_dir(EXPORT, store)
        idx = ui.build_from_store(store)
        paths = ui.write_index(idx, out)
        self.assertEqual(sorted(os.path.basename(p) for p in paths), sorted(ui.OUTPUT_FILES))
        with open(os.path.join(out, "skill_index.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["version"], "v1.0")
        self.assertFalse(data["is_full_index"])  # fixture has one content_complete=false note
        self.assertEqual(data["stats"]["series"]["SK"]["max_id"], 203)
        self.assertEqual(data["stats"]["series"]["SK"]["unique_ids"], 3)
        self.assertEqual(data["stats"]["series"]["SK-JHS"]["unique_ids"], 2)
        with open(os.path.join(out, "skill_index.csv"), encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        self.assertEqual(len(rows), data["stats"]["cards_total"])
        self.assertIn("skill_id", rows[0])
        for name in ("duplicate_report.md", "missing_ids.md", "source_quality_report.md"):
            with open(os.path.join(out, name), encoding="utf-8") as fh:
                text = fh.read()
            self.assertIn("全量索引：**否**", text)
        with open(os.path.join(out, "missing_ids.md"), encoding="utf-8") as fh:
            self.assertIn("SK-JHS 系列", fh.read())
        with open(os.path.join(out, "duplicate_report.md"), encoding="utf-8") as fh:
            dup = fh.read()
        self.assertIn("SK-201：2 条", dup)
        self.assertIn("N-FAKE-501 ~ note:N-FAKE-502", dup)

    def test_frozen_history_not_overwritten(self):
        old = os.path.join(self.tmp, "v0.1")
        ui.write_index(ui.build_index([rec("note:1", "a")], version="v0.1"), old, frozen=())
        with open(os.path.join(old, "skill_index.json"), encoding="utf-8") as fh:
            before = fh.read()
        with self.assertRaises(ui.IndexVersionError):
            ui.write_index(ui.build_index([rec("note:1", "b")], version="v1.0"), old)
        with self.assertRaises(ui.IndexVersionError):
            ui.write_index(ui.build_index([rec("note:1", "b")], version="v0.1"), old)
        with open(os.path.join(old, "skill_index.json"), encoding="utf-8") as fh:
            self.assertEqual(before, fh.read())
        new = os.path.join(self.tmp, "v1.0")
        ui.write_index(ui.build_index([rec("note:1", "b")]), new)
        ui.write_index(ui.build_index([rec("note:1", "c")]), new)  # same version: rebuild allowed
        with self.assertRaises(ui.IndexVersionError):
            ui.write_index(ui.build_index([rec("note:1", "c")], version="v1.1"), new)

    def test_cli(self):
        store = os.path.join(self.tmp, "store")
        importer.import_dir(EXPORT, store)
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(ui.main([store, os.path.join(self.tmp, "out"), "--near-threshold", "0.9"]), 0)
        self.assertIn('"is_full_index": false', buf.getvalue())


class TestDedup(unittest.TestCase):
    def test_normalization(self):
        self.assertEqual(dedup.normalize_text("ＡＢＣ　１２３，你好！"), "abc123,你好!")
        self.assertEqual(dedup.normalize_text("a b\tc", dedup.NormalizeOptions(whitespace=False)), "a b\tc")
        self.assertEqual(dedup.normalize_text("你好，世界！", dedup.NormalizeOptions(punctuation="remove")), "你好世界")
        self.assertEqual(dedup.normalize_text("Ａ，", dedup.NormalizeOptions(nfkc=False, casefold=False, punctuation="keep")), "Ａ，")
        with self.assertRaises(ValueError):
            dedup.normalize_text("x", dedup.NormalizeOptions(punctuation="bogus"))

    def test_exact_duplicates_configurable(self):
        items = [("a", "定价方法，示例。"), ("b", "定价 方法,示例."), ("c", "定价方法示例！"), ("d", ""), ("e", "")]
        groups = dedup.exact_duplicates(items)
        self.assertEqual([g["keys"] for g in groups], [["a", "b"]])
        groups2 = dedup.exact_duplicates(items, dedup.NormalizeOptions(punctuation="remove"))
        self.assertEqual([sorted(g["keys"]) for g in groups2], [["a", "b", "c"]])
        self.assertEqual(dedup.exact_duplicates([("a", "x"), ("b", "x")], dedup.NormalizeOptions(whitespace=False,
                         punctuation="keep"))[0]["keys"], ["a", "b"])

    def test_near_duplicates_threshold(self):
        base = "这是一条关于示例市场定价方法与成本结构的虚构笔记内容"
        items = [("a", base), ("b", base + "补充"), ("c", "完全不同的另一段文字，讨论虚构的沟通技巧"), ("d", base)]
        near = dedup.near_duplicates(items, threshold=0.8)
        self.assertEqual({(p["a"], p["b"]) for p in near}, {("a", "b"), ("b", "d")})  # a~d exact -> excluded
        self.assertEqual(dedup.near_duplicates(items, threshold=0.99), [])
        with_exact = dedup.near_duplicates(items, threshold=0.8, exclude_exact=False)
        self.assertIn(("a", "d"), {(p["a"], p["b"]) for p in with_exact})
        with self.assertRaises(ValueError):
            dedup.near_duplicates(items, threshold=0)

    def test_near_duplicates_large_input_uses_index(self):
        items = [("n%03d" % i, "虚构笔记编号%03d的独特内容%s" % (i, "甲乙丙丁戊己庚辛"[i % 8] * 3)) for i in range(80)]
        items.append(("dup", items[10][1] + "。"))
        near = dedup.near_duplicates(items, threshold=0.8, opts=dedup.NormalizeOptions(punctuation="keep"))
        self.assertIn(("n010", "dup"), {(p["a"], p["b"]) for p in near})

    def test_content_hash_stable(self):
        self.assertEqual(dedup.content_hash("Ａ Ｂ"), dedup.content_hash("ab"))
        self.assertEqual(dedup.ngrams("ab", 3), {"ab"})
        self.assertEqual(dedup.jaccard(set(), {"a"}), 0.0)


if __name__ == "__main__":
    unittest.main()
