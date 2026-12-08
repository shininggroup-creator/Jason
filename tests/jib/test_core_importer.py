"""Offline importer: adapters, integrity report, read-only raw store, versions, idempotency."""
import json
import os
import shutil
import stat
import tempfile
import unittest

from _core_fixtures import EXPORT
from tools.jib.core import importer as im


def codes(rep):
    return sorted(i["code"] for i in rep["issues"])


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.src = os.path.join(self.tmp, "src")
        self.store = os.path.join(self.tmp, "store")
        os.makedirs(self.src)

    def tearDown(self):
        for d, _, files in os.walk(self.tmp):
            for f in files:
                os.chmod(os.path.join(d, f), 0o644)
        shutil.rmtree(self.tmp)

    def write(self, rel, data):
        p = os.path.join(self.src, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        mode = "wb" if isinstance(data, bytes) else "w"
        with open(p, mode, **({} if isinstance(data, bytes) else {"encoding": "utf-8"})) as fh:
            fh.write(data)
        return p


class TestFixtureExport(Base):
    def test_all_formats(self):
        shutil.rmtree(self.src)
        shutil.copytree(EXPORT, self.src)
        rep = im.import_dir(self.src, self.store)
        self.assertEqual(rep["error_count"], 0)
        recs = {r["record_key"]: r for r in im.load_records(self.store)}
        self.assertEqual(len(recs), 10)
        self.assertEqual(recs["note:N-FAKE-201"]["topics"], ["KB_FORMAL_FAKE"])     # from directory
        self.assertEqual(recs["note:N-FAKE-501"]["topics"], ["KB_FORMAL_FAKE"])     # topics[{id,name}]
        self.assertEqual(recs["note:N-FAKE-502"]["topics"], ["KB_QUARANTINE_FAKE"])  # topic_id
        self.assertEqual(recs["note:N-FAKE-602"]["topic_status"], "unknown")        # unidentifiable
        self.assertEqual(recs["note:N-FAKE-701"]["format_adapter"], "backup_jsonl")
        self.assertIs(recs["note:N-FAKE-702"]["content_complete"], False)
        self.assertEqual(rep["incomplete_notes"][0]["record_key"], "note:N-FAKE-702")
        self.assertIn("content_incomplete", codes(rep))
        status = im.load_backup_status(self.store)
        self.assertEqual(status["expected_count"], 10)
        with open(os.path.join(self.store, "manifest.json"), encoding="utf-8") as fh:
            man = json.load(fh)
        self.assertEqual(len(man["files"]), 7)
        for f in man["files"]:
            self.assertEqual(set(f) >= {"name", "sha256", "size", "imported_at", "version"}, True)
            self.assertEqual(f["version"], 1)


class TestIntegrity(Base):
    def test_broken_files_reported(self):
        self.write("empty.md", "")
        self.write("blank.json", "   \n")
        self.write("latin1.md", "caf\xe9 note".encode("latin-1"))
        self.write("trunc.json", '{"notes": [{"note_id": "N-1", "content": "abc"}, {"note_id": "N-2", "con')
        self.write("bad.json", '{"a": 1,, }')
        self.write("trunc.jsonl", '{"note_id": "N-3", "content": "ok"}\n{"note_id": "N-4", "content": "cut')
        self.write("midbad.jsonl", '{"note_id": "N-5", "content": "ok"}\nnot json\n{"note_id": "N-6", "content": "ok"}\n')
        self.write("nocontent.json", '[{"note_id": "N-7", "title": "only title"}]')
        self.write("extra.csv", "note_id,content\nN-8,ok,EXTRA\n")
        self.write("image.png", b"\x89PNG fake")
        rep = im.import_dir(self.src, self.store)
        c = codes(rep)
        for code in ("empty_file", "encoding_error", "json_truncated", "json_invalid", "jsonl_line_invalid",
                     "missing_required_field", "csv_error", "unsupported_file"):
            self.assertIn(code, c)
        self.assertEqual(c.count("empty_file"), 2)
        self.assertEqual(c.count("json_truncated"), 2)
        self.assertGreater(rep["error_count"], 0)
        keys = {r["record_key"] for r in im.load_records(self.store)}
        self.assertEqual(keys, {"note:N-3", "note:N-5", "note:N-6", "note:N-8"})
        # every file, even broken ones, is archived in raw/
        with open(os.path.join(self.store, "manifest.json"), encoding="utf-8") as fh:
            self.assertEqual(len(json.load(fh)["files"]), 10)

    def test_backup_jsonl_rules(self):
        rows = [
            {"note_id": 1234567890123456789, "content": "数字 ID", "content_complete": True, "topics": [{"id": "KB_A_FAKE", "name": "a"}]},
            {"note_id": 1.5, "content": "浮点 ID", "content_complete": True},
            {"note_id": "N-OK", "content": "正常", "content_complete": "maybe"},
            {"note_id": "N-NOCC", "content": "缺 content_complete"},
            {"note_id": "N-OK", "content": "重复 ID 不同内容", "content_complete": True},
        ]
        self.write("b.jsonl", "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
        rep = im.import_dir(self.src, self.store)
        c = codes(rep)
        self.assertIn("note_id_type", c)
        self.assertIn("content_complete_type", c)
        self.assertIn("missing_required_field", c)
        self.assertIn("duplicate_note_id_in_batch", c)
        recs = {r["record_key"]: r for r in im.load_records(self.store)}
        self.assertIn("note:1234567890123456789", recs)  # exact digits, as string
        self.assertEqual(recs["note:1234567890123456789"]["note_id"], "1234567890123456789")
        self.assertIs(recs["note:N-OK"]["content_complete"], True)  # later version wins
        self.assertEqual(recs["note:N-OK"]["version"], 2)

    def test_store_inside_src_refused(self):
        with self.assertRaises(ValueError):
            im.import_dir(self.src, os.path.join(self.src, "store"))

    def test_invalid_backup_manifest(self):
        self.write("backup_manifest.json", '{"expected_count": "ten"}')
        rep = im.import_dir(self.src, self.store)
        self.assertIn("backup_manifest_invalid", codes(rep))
        self.assertIsNone(im.load_backup_status(self.store))


class TestVersions(Base):
    def test_same_name_new_sha_is_new_version(self):
        p = self.write("kb/topics/KB_X_FAKE/n.md", "---\nnote_id: N-1\n---\n第一版正文")
        im.import_dir(self.src, self.store)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("---\nnote_id: N-1\n---\n第二版正文")
        rep = im.import_dir(self.src, self.store)
        self.assertEqual(rep["stats"]["new_file_versions"], 1)
        self.assertEqual(rep["stats"]["records_new_version"], 1)
        with open(os.path.join(self.store, "manifest.json"), encoding="utf-8") as fh:
            files = json.load(fh)["files"]
        self.assertEqual(sorted(f["version"] for f in files), [1, 2])
        self.assertEqual([f["current"] for f in sorted(files, key=lambda f: f["version"])], [False, True])
        for f in files:  # old version still on disk
            self.assertTrue(os.path.exists(os.path.join(self.store, f["raw_path"])))
        allr = im.load_records(self.store, current_only=False)
        self.assertEqual(len(allr), 2)
        cur = im.load_records(self.store)
        self.assertEqual(len(cur), 1)
        self.assertIn("第二版", cur[0]["content"])
        self.assertEqual(cur[0]["topics"], ["KB_X_FAKE"])

    def test_same_sha_other_name_skipped(self):
        self.write("a.md", "---\nnote_id: N-1\n---\n相同内容")
        im.import_dir(self.src, self.store)
        self.write("copy/b.md", "---\nnote_id: N-1\n---\n相同内容")
        rep = im.import_dir(self.src, self.store)
        self.assertEqual(rep["stats"]["files_skipped_same_sha"], 2)
        self.assertEqual(rep["stats"]["records_added"], 0)
        with open(os.path.join(self.store, "manifest.json"), encoding="utf-8") as fh:
            files = json.load(fh)["files"]
        self.assertEqual(files[0]["aliases"], ["copy/b.md"])

    def test_whitespace_only_change_is_not_new_card(self):
        self.write("a.jsonl", json.dumps({"note_id": "N-1", "content": "正文 内容", "content_complete": True}) + "\n")
        im.import_dir(self.src, self.store)
        self.write("a.jsonl", json.dumps({"note_id": "N-1", "content": "正文内容 ", "content_complete": True}) + "\n")
        rep = im.import_dir(self.src, self.store)
        self.assertEqual(rep["stats"]["records_unchanged"], 1)
        self.assertEqual(len(im.load_records(self.store, current_only=False)), 1)

    def test_topic_map_and_markers(self):
        self.write("exports/学习库/n.md", "x")
        self.write("knowledge_bases/KB_Y_FAKE/n.md", "y")
        im.import_dir(self.src, self.store, topic_map={"学习库": "KB_MAPPED_FAKE"})
        topics = sorted(r["topics"][0] for r in im.load_records(self.store))
        self.assertEqual(topics, ["KB_MAPPED_FAKE", "KB_Y_FAKE"])

    def test_raw_readonly_and_source_unchanged(self):
        p = self.write("n.md", "原文")
        mtime = os.stat(p).st_mtime_ns
        im.import_dir(self.src, self.store)
        self.assertEqual(os.stat(p).st_mtime_ns, mtime)
        raw = [os.path.join(d, f) for d, _, fs in os.walk(os.path.join(self.store, "raw")) for f in fs]
        self.assertEqual(len(raw), 1)
        self.assertEqual(stat.S_IMODE(os.stat(raw[0]).st_mode), 0o444)
        if os.geteuid() != 0:  # root ignores file modes
            with self.assertRaises(PermissionError):
                open(raw[0], "w").close()

    def test_cli(self):
        import io
        from contextlib import redirect_stdout
        self.write("n.md", "x")
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = im.main([self.src, self.store, "--summary-only"])
        self.assertEqual(code, 0)
        self.assertIn('"records_added": 1', buf.getvalue())


if __name__ == "__main__":
    unittest.main()
