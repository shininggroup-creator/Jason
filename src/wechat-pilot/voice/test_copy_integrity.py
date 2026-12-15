"""Independent synthetic fixtures for the read-only eight-file check."""
import codecs
import csv
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

if __package__:
    from . import copy_integrity as integrity
    from .copy_integrity import CopyFault, checked_copy
else:
    import copy_integrity as integrity
    from copy_integrity import CopyFault, checked_copy


FILES = dict(monthly="老C-monthly.csv", people="老C-relations-v2.csv",
             groups="老C-群分类清单.csv", evidence="老C-evidence.csv")
HEADER = ["会话编号", "消息ID", "text", "原文", "摘要", "extra"]


def write_csv(path, rows, bom=False):
    with path.open("w", encoding="utf-8-sig" if bom else "utf-8", newline="") as stream:
        csv.writer(stream).writerows(rows)


class IntegrityTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.original = self.root / "synthetic-source"
        self.copy = self.root / "synthetic-copy"
        for directory in (self.original, self.copy):
            directory.mkdir()
            for table in ("monthly", "people", "groups"):
                write_csv(directory / FILES[table], [["name", "type"], ["示例", table]], True)
        self.rows = [
            ["A", "m", "text", " ［语音消息］ ", "", '合成,第一行\r\n"第二行"'],
            ["B", "m", "【 语音 】", "", "", ""],
            ["C", "q", "", " ", "[语音]", ""],
            ["D", "p", "[语音]", "提到了[语音]", "", ""],
        ]
        self.values = ['测试,第一行\n"第二行"', "", "示例", ""]
        self.source = self.original / FILES["evidence"]
        self.target = self.copy / FILES["evidence"]
        self.fixture()

    def fixture(self):
        write_csv(self.source, [HEADER, *self.rows])
        write_csv(self.target, [[*HEADER, "voice_transcript"],
                                *[r + [v] for r, v in zip(self.rows, self.values)]], True)

    def fault(self, code, table, original=None, copy=None):
        with self.assertRaises(CopyFault) as raised:
            with checked_copy(original or self.original, copy or self.copy):
                self.fail("invalid input reached caller")
        error = raised.exception
        self.assertIsInstance(error, ValueError)
        self.assertEqual((error.code, error.table), (code, table))
        self.assertNotIn("synthetic", repr(error))
        self.assertNotIn("示例", repr(error))
        self.assertNotIn(str(self.root), repr(error))

    def test_counts_only_no_writes_no_directory_discovery(self):
        files = [d / f for d in (self.original, self.copy) for f in FILES.values()]
        before = [(p.read_bytes(), p.stat().st_mtime_ns) for p in files]
        with (patch.object(Path, "iterdir", side_effect=AssertionError("discovery")),
              patch.object(Path, "read_bytes", side_effect=AssertionError("buffering")),
              checked_copy(self.original, self.copy) as counts):
            self.assertEqual(counts, dict(rows=4, voice_rows=3, matched_rows=2))
            self.assertTrue(all(type(v) is int for v in counts.values()))
        self.assertEqual(before, [(p.read_bytes(), p.stat().st_mtime_ns) for p in files])

    def test_zero_transcripts_is_reportable_and_unused_keys_may_repeat(self):
        self.rows.append(self.rows[0])
        self.values = [""] * len(self.rows)
        self.fixture()
        with checked_copy(self.original, self.copy) as counts:
            self.assertEqual(counts, dict(rows=5, voice_rows=4, matched_rows=0))

    def test_duplicate_across_all_evidence_rows_in_both_orders(self):
        for index in (0, len(self.rows)):
            for text, added in [("ordinary", ""), ("[语音]", ""), ("[语音]", "同值")]:
                self.rows.insert(index, ["A", "m", "", text, "", ""])
                self.values.insert(index, added)
                self.fixture()
                self.fault("duplicate", "evidence")
                self.rows.pop(index)
                self.values.pop(index)

    def test_nonvoice_bad_ids_and_unsafe_transcripts(self):
        for value in [" ", "[图片]", "密 钥", " ＝1", "a\u200bb", "😀" * 2001]:
            self.values[0] = value
            self.fixture()
            self.fault("voice", "evidence")
        self.values[0] = "合成示例"
        self.values[-1] = "不应写入"
        self.fixture()
        self.fault("voice", "evidence")
        self.values[-1] = ""
        for key in ["", "unknown", "Ａ", " bad", "0"]:
            self.rows[0][0] = key
            self.fixture()
            self.fault("voice", "evidence")

    def test_changed_cells_order_record_count_and_bad_headers(self):
        rows = [r + [v] for r, v in zip(self.rows, self.values)]
        header = [*HEADER, "voice_transcript"]
        for altered in [rows[::-1], rows[:-1], rows + [rows[-1]],
                        [[*rows[0][:-2], "altered", rows[0][-1]], *rows[1:]]]:
            write_csv(self.target, [header, *altered])
            self.fault("original", "evidence")
        for invalid in [HEADER, [*header, "extra"], [*HEADER, "Voice Transcript"], header[::-1]]:
            write_csv(self.target, [invalid, *rows])
            self.fault("layout", "evidence")
        write_csv(self.target, [header, rows[0][:-1]])
        self.fault("row", "evidence")
        self.fixture()
        write_csv(self.source, [[*HEADER, "conv_id"], *self.rows])
        self.fault("header", "evidence")

    def test_malformed_and_non_utf8_inputs(self):
        self.target.write_bytes(b"conv_id,msg_id,text,voice_transcript\nC,m,\xff,\n")
        self.fault("file", "evidence")
        self.fixture()
        with self.source.open("ab") as stream:
            stream.write(b'"unfinished\n')
        self.fault("row", "evidence")
        self.fixture()
        for name in ("monthly", "people", "groups"):
            files = [d / FILES[name] for d in (self.original, self.copy)]
            original = files[0].read_bytes()
            files[1].write_bytes(original.replace(b"\r\n", b"\n"))
            self.fault("original", name)
            for bad in [b"", codecs.BOM_UTF8, b"header,other\n\xff,invalid\n", b"\0hidden"]:
                for path in files:
                    path.write_bytes(bad)
                self.fault("file", name)
            for path in files:
                path.write_bytes(original)

    def test_malformed_quotes_and_overlong_multiline_records(self):
        header = "conv_id,msg_id,text"
        self.source.write_text(header + '\nA,m,bare"quote\n', encoding="utf-8")
        self.target.write_text(header + ',voice_transcript\nA,m,bare"quote,\n', encoding="utf-8")
        self.fault("row", "evidence")
        self.rows = [["x" * 90000 + "\nnext" for _ in HEADER]]
        self.values = [""]
        self.fixture()
        self.fault("row", "evidence")

    def test_changed_before_yield_and_sanitized_native_error(self):
        original = integrity._same_bytes

        def changed(table, left, right):
            original(table, left, right)
            if table == "monthly":
                with (self.original / FILES["monthly"]).open("ab") as stream:
                    stream.write(b"changed")

        with patch.object(integrity, "_same_bytes", changed):
            self.fault("changed", "monthly")
        with patch("builtins.open", side_effect=OSError("synthetic-example")):
            self.fault("file", "monthly")

    def test_hard_link_even_outside_selected_directories(self):
        alias = self.root / "outside.csv"
        try:
            alias.hardlink_to(self.target)
        except OSError:
            self.skipTest("hardlinks unavailable")
        self.fault("layout", "evidence")

    def test_all_eight_files_rechecked_before_return(self):
        for table, name in FILES.items():
            for folder in (self.original, self.copy):
                path = folder / name
                original = path.read_bytes()
                with self.assertRaises(CopyFault) as error:
                    with checked_copy(self.original, self.copy) as counts:
                        self.assertEqual(counts["matched_rows"], 2)
                        with path.open("ab") as stream:
                            stream.write(b"changed")
                self.assertEqual((error.exception.code, error.exception.table), ("changed", table))
                path.write_bytes(original)

    def test_directory_aliases_and_nondisk_inputs_rejected(self):
        self.fault("layout", "folder", copy=self.original)
        self.fault("layout", "folder", copy=self.copy / ".." / self.copy.name)
        for bad in ["//host/share", r"\\host\share", "C:relative", "folder.", "NUL"]:
            self.fault("layout", "folder", copy=Path(bad))
        with patch.object(integrity.voice_merge, "_fixed_drive", return_value=False):
            self.fault("layout", "folder")

    def test_reparse_and_missing_files(self):
        original_lstat = Path.lstat

        def marked(path):
            info = original_lstat(path)
            if path == self.target:
                return SimpleNamespace(st_mode=info.st_mode,
                                       st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
            return info

        with patch.object(Path, "lstat", marked):
            self.fault("layout", "evidence")
        empty = self.root / "empty"
        empty.mkdir()
        self.fault("file", "monthly", copy=empty)

    def test_symbolic_ancestors(self):
        try:
            link = self.root / "indirect"
            link.symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest("directory symlinks unavailable")
        self.fault("layout", "folder", copy=link / self.copy.name)


if __name__ == "__main__":
    unittest.main()
