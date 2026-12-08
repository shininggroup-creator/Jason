"""Incremental automation: snapshot diff, rebuild on change, bench hook, disabled write stub."""
import json
import os
import shutil
import tempfile
import unittest

from _core_fixtures import EXPORT
from tools.jib.core import importer
from tools.jib.core import incremental as inc


class TestDiff(unittest.TestCase):
    def test_diff(self):
        old = {"notes": {"a": {"sha256": "1", "updated_at": "t1"}, "b": {"sha256": "2", "updated_at": "t1"},
                         "c": {"sha256": "3", "updated_at": "t1"}, "d": {"sha256": "4", "updated_at": "t1"}}}
        new = {"notes": {"a": {"sha256": "1", "updated_at": "t1"}, "b": {"sha256": "9", "updated_at": "t2"},
                         "c": {"sha256": "3", "updated_at": "t2"}, "d": {"sha256": "8", "updated_at": "t1"},
                         "e": {"sha256": "5", "updated_at": "t1"}}}
        d = inc.diff_snapshots(old, {"notes": {k: v for k, v in new["notes"].items()}})
        self.assertEqual(d["added"], ["e"])
        self.assertEqual(d["removed"], [])
        ch = {c["key"]: c for c in d["changed"]}
        self.assertEqual(set(ch), {"b", "c", "d"})
        self.assertTrue(ch["c"]["updated_at_changed"] and not ch["c"]["sha256_changed"])
        self.assertTrue(ch["d"]["suspicious"])  # content changed without updated_at
        self.assertEqual(d["unchanged"], 1)
        d2 = inc.diff_snapshots(new, {"notes": {"a": new["notes"]["a"]}})
        self.assertEqual(d2["removed"], ["b", "c", "d", "e"])
        self.assertTrue(inc.diff_snapshots(None, new)["first_run"])
        self.assertFalse(inc.diff_snapshots(new, new)["has_changes"])


class TestWriterStub(unittest.TestCase):
    def test_all_writes_refused(self):
        w = inc.FormalKnowledgeBaseWriter()
        self.assertFalse(w.enabled)
        for m in ("save_note", "update_note", "add_notes_to_topic", "remove_note_from_topic",
                  "add_note_tags", "delete_note", "anything_else"):
            with self.assertRaises(inc.NotEnabled):
                getattr(w, m)("N-1", content="x")
        w.enabled = True  # flipping the flag does not enable anything: it is a stub
        with self.assertRaises(inc.NotEnabled):
            w.save_note("x")


class TestPipeline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.src = os.path.join(self.tmp, "export")
        shutil.copytree(EXPORT, self.src)
        self.store = os.path.join(self.tmp, "store")
        self.index = os.path.join(self.tmp, "index", "v1.0")
        self.bench_calls = []

    def tearDown(self):
        for d, _, files in os.walk(self.tmp):
            for f in files:
                os.chmod(os.path.join(d, f), 0o644)
        shutil.rmtree(self.tmp)

    def hook(self, idx, diff):
        self.bench_calls.append((idx["version"], diff["has_changes"] or diff["first_run"]))
        return {"queued": True}

    def run_once(self, **kw):
        return inc.run_incremental(self.src, self.store, self.index, bench_hook=self.hook, **kw)

    def test_rebuild_only_on_change(self):
        s1 = self.run_once()
        self.assertTrue(s1["rebuilt"])
        self.assertEqual(s1["diff"]["added"], 10)
        self.assertFalse(s1["is_full_index"])
        self.assertEqual(s1["bench"], {"queued": True})
        self.assertIn("exact_duplicate_groups", s1["quality"])
        self.assertTrue(os.path.exists(os.path.join(self.index, "skill_index.json")))

        s2 = self.run_once()
        self.assertFalse(s2["rebuilt"])
        self.assertFalse(s2["diff"]["has_changes"])
        self.assertEqual(len(self.bench_calls), 1)

        # content change + new note
        p = os.path.join(self.src, "misc", "notes.csv")
        with open(p, "a", encoding="utf-8") as fh:
            fh.write("N-FAKE-603,新增笔记,新增的虚构正文。,KB_FORMAL_FAKE,2026-12-05\n")
        s3 = self.run_once()
        self.assertTrue(s3["rebuilt"])
        self.assertEqual(s3["diff"]["added"], 1)
        self.assertEqual(len(self.bench_calls), 2)

        # a note disappears from the export: reported as removed, nothing deleted from the store
        os.remove(os.path.join(self.src, "knowledge_bases", "KB_FORMAL_FAKE", "card_old_090.md"))
        s4 = self.run_once()
        self.assertEqual(s4["diff"]["removed"], 1)
        keys = {r["record_key"] for r in importer.load_records(self.store)}
        self.assertIn("note:N-FAKE-090", keys)

        # forced rebuild without changes
        self.assertTrue(self.run_once(force=True)["rebuilt"])
        with open(os.path.join(self.store, "incremental_runs.jsonl"), encoding="utf-8") as fh:
            self.assertEqual(len(fh.read().splitlines()), 5)

    def test_updated_at_only_change_detected(self):
        self.run_once()
        p = os.path.join(self.src, "misc", "notes.json")
        with open(p, encoding="utf-8") as fh:
            data = json.load(fh)
        data["notes"][0]["updated_at"] = "2026-12-09"
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False)
        s = self.run_once()
        self.assertEqual(s["diff"]["changed"], 1)
        self.assertTrue(s["rebuilt"])
        self.assertEqual(s["import"]["records_unchanged"], 2)  # same content: no new card version


if __name__ == "__main__":
    unittest.main()
