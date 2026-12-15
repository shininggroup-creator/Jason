"""Synthetic CSV tests only. No recordings, external tools or network."""
import codecs
import csv
from itertools import permutations
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

if __package__:
    from . import voice_merge
    from .voice_merge import merge, safe_text
else:
    import voice_merge
    from voice_merge import merge, safe_text


EVIDENCE = ["conv_id", "msg_id", "原文"]
TRANSCRIPTS = ["conv_id", "msg_id", "transcript"]


def write_csv(path, rows, encoding="utf-8"):
    with path.open("w", encoding=encoding, newline="") as stream:
        csv.writer(stream).writerows(rows)


class MergeTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.source = self.root / "synthetic-evidence.csv"
        self.result = self.root / "synthetic-results.csv"
        self.output = self.root / "synthetic-copy.csv"
        write_csv(self.source, [EVIDENCE, ["C", "m", "[语音]"]])
        write_csv(self.result, [TRANSCRIPTS, ["C", "m", "合成示例"]])

    def read_copy(self):
        self.assertTrue(self.output.read_bytes().startswith(codecs.BOM_UTF8))
        with self.output.open(encoding="utf-8-sig", newline="") as stream:
            return list(csv.reader(stream, strict=True))

    def test_priority_whole_markers_exact_keys_and_multiline(self):
        source = [
            ["消息ID", "摘要", "会话编号", "text", "原文", "extra"],
            ["m", "x", "C", "other", " ［语音消息］ ", 'a,"b"\r\nc'],
            ["m", "", "D", "【 语音 】", " ", ""],
            ["n", "[语音]", "C", "", "", ""],
            ["o", "[语音]", "C", "[语音]", "提到[语音]", ""],
            ["p", "[语音]", "C", "普通文字", "", ""],
            ["q", "", "C", "[语音】", "", ""],
            ["r", "[语音]", "C", "", "\u200b", ""],
            ["s", "", "C", "", "[图片]", ""],
            ["t", "", "C", "", "[语音]", ""],
        ]
        text = '合成,第一行\n第二行"示例"'
        answers = [["C", k, text] for k in "mnopqrs"] + [
            ["D", "m", "另一个会话"], ["D", "t", "同消息异会话"],
        ]
        write_csv(self.source, source, "utf-8-sig")
        write_csv(self.result, [TRANSCRIPTS, *answers], "utf-8-sig")
        before = self.source.read_bytes(), self.result.read_bytes()
        stats = merge(self.source, self.result, self.output)
        self.assertEqual(before, (self.source.read_bytes(), self.result.read_bytes()))
        copied = self.read_copy()
        self.assertFalse(Path(str(self.output) + ".partial").exists())
        self.assertEqual([r[:-1] for r in copied], source)
        self.assertEqual([r[-1] for r in copied],
                         ["voice_transcript", text, "另一个会话", text] + [""] * 6)
        self.assertEqual(stats["rows"], 9)
        self.assertEqual(stats["voice_rows"], 4)
        self.assertEqual(stats["matched_rows"], 3)
        self.assertEqual(stats["unmatched_rows"], 1)
        self.assertEqual(stats["transcript_rows"], len(answers))
        self.assertTrue(all(type(v) is int for v in stats.values()))

    def test_duplicates_on_either_side_block_even_nonvoice_or_empty(self):
        rows = [["A", k, "[语音]"] for k in "abcdefg"]
        rows.insert(0, ["A", "a", "先出现文本"])
        rows.extend([["A", "b", "后出现文本"], ["A", "c", "[语音消息]"]])
        answers = [["A", k, "示例"] for k in "abcdefg"]
        answers.insert(0, ["A", "e", ""])
        answers.extend([["A", "d", "示例"], ["A", "f", ""]])
        write_csv(self.source, [["conversation_id", "message_id", "text"], *rows])
        write_csv(self.result, [TRANSCRIPTS, *answers])
        merge(self.source, self.result, self.output)
        self.assertEqual([r[:2] for r in self.read_copy()[1:] if r[-1]], [["A", "g"]])

    def test_restricted_results_and_unstable_ids(self):
        rejected = ["", " \n ", "密码", "密 钥", "验证码", "护照号", "API_KEY", "token",
                    "示\u200b例", "=1+1", " \t+1", "\n-3", "＠测试", "＝示例", "[语音]"]
        keys = [("A", f"m{i}") for i in range(len(rejected))]
        bad_keys = [("", "t"), ("unknown", "m"), ("NA@chatroom", "m"), ("A", " m"), ("A", "0"),
                    ("NA", "m"), ("Ａ", "m"), ("B", "n/a"), ("A", "x" * 101)]
        rows = [[c, m, "[语音]"] for c, m in keys + bad_keys]
        answers = [[c, m, t] for (c, m), t in zip(keys, rejected)]
        answers.extend([c, m, "示例"] for c, m in bad_keys)
        write_csv(self.source, [EVIDENCE, *rows])
        write_csv(self.result, [TRANSCRIPTS, *answers])
        stats = merge(self.source, self.result, self.output)
        self.assertEqual(stats["matched_rows"], 0)
        self.assertTrue(all(not r[-1] for r in self.read_copy()[1:]))

    def test_multiple_results_are_order_independent_and_explain_every_gap(self):
        text = '合成第一行,\n第二行"示例"'
        keys = ["same", "new", "other", "dup", "conflict", "spaces", "unsafe",
                "empty", "missing", "mixed", "doubled", "doubled", "unknown"]
        records = [["C", k, "[语音]"] for k in keys] + [["C", "mixed", "普通行"]]
        write_csv(self.source, [EVIDENCE, *records])
        first = self.result
        second = self.root / "second.csv"
        third = self.root / "third.csv"
        write_csv(first, [TRANSCRIPTS, ["C", "same", text], ["C", "dup", "x"],
                          ["C", "conflict", "a"], ["C", "unsafe", "ok"],
                          ["C", "spaces", "trim"], ["C", "empty", "ok"],
                          ["C", "mixed", "x"], ["C", "doubled", "x"]])
        write_csv(second, [TRANSCRIPTS, ["C", "same", text], ["C", "new", "b"],
                           ["C", "dup", "x"], ["C", "dup", "x"], ["C", "conflict", "b"],
                           ["C", "unsafe", "＝1"], ["C", "spaces", "trim "],
                           ["C", "empty", ""]], "utf-8-sig")
        write_csv(third, [TRANSCRIPTS, ["C", "same", text], ["C", "other", "c"],
                          ["C", "conflict", "a"], ["C", "dup", "y"],
                          ["C", "unsafe", "contradiction"], ["D", "missing", "unrelated"]])
        files = [first, second, third]
        before = [p.read_bytes() for p in [self.source, *files]]
        counts = None
        for i, paths in enumerate(permutations(files)):
            self.output = self.root / f"copy-{i}.csv"
            stats = merge(self.source, paths, self.output)
            if counts is None:
                counts = stats
            self.assertEqual(stats, counts)
            self.assertEqual([r[-1] for r in self.read_copy()[1:]], [text, "b", "c"] + [""] * 11)
        self.assertEqual(before, [p.read_bytes() for p in [self.source, *files]])
        self.assertEqual(counts["transcript_files"], 3)
        self.assertEqual(counts["transcript_rows"], 22)
        self.assertEqual(counts["deduplicated_rows"], 2)
        self.assertEqual(counts["matched_rows"], 3)
        self.assertEqual(counts["orphan_result_rows"],1)
        self.assertEqual(counts["ambiguous_result_rows"],2)
        self.assertEqual(counts["rejected_result_rows"],14)
        self.assertEqual(counts["transcript_rows"],sum(counts[k] for k in (
            "matched_rows","deduplicated_rows","orphan_result_rows",
            "ambiguous_result_rows","rejected_result_rows")))
        self.assertEqual(counts["unmatched_rows"], 10)
        reasons = dict(invalid_id_rows=1, duplicate_evidence_rows=3, missing_transcript_rows=1,
                       duplicate_transcript_rows=1, unsafe_transcript_rows=2,
                       conflicting_transcript_rows=2)
        for name, n in reasons.items():
            self.assertEqual(counts[name], n)
        self.assertEqual(sum(reasons.values()), counts["unmatched_rows"])
        self.assertTrue(all(type(v) is int for v in counts.values()))

    def test_repeat_selection_limits_and_single_path_compatibility(self):
        for invalid in ([], [self.result] * 33, [self.result, None], str(self.result)):
            with self.assertRaises(ValueError):
                merge(self.source, invalid, self.output)
            self.assertFalse(self.output.exists())
        old = merge(self.source, self.result, self.output)
        single = self.root / "one.csv"
        self.assertEqual(old, merge(self.source, [self.result], single))
        repeated = self.root / "many.csv"
        stats = merge(self.source, [self.result] * 32, repeated)
        self.assertEqual(stats["transcript_files"], 32)
        self.assertEqual(stats["transcript_rows"], 32)
        self.assertEqual(stats["matched_rows"], 1)
        self.assertEqual(stats["deduplicated_rows"], 31)
        self.assertEqual(self.output.read_bytes(), single.read_bytes())
        self.assertEqual(self.output.read_bytes(), repeated.read_bytes())

    def test_no_partial_is_valid_input_even_if_last_line_is_complete(self):
        for i,(original,suffix) in enumerate(((self.result,'.PARTIAL'),(self.source,'.partial'))):
            unfinished=self.root/f"unfinished-{i}.csv{suffix}"
            unfinished.write_bytes(original.read_bytes())
            with self.assertRaises(ValueError):
                if original==self.result:
                    merge(self.source,[self.result,unfinished],self.output)
                else:
                    merge(unfinished,self.result,self.output)
            self.assertFalse(self.output.exists())

    def test_cli_repeated_flags_and_earlier_bad_file(self):
        other = self.root / "synthetic-other.csv"
        write_csv(self.source, [EVIDENCE, ["C", "m", "[语音]"], ["C", "s", "[语音]"]])
        write_csv(other, [TRANSCRIPTS, ["C", "s", "第二份"]], "utf-8-sig")
        cmd = [sys.executable, "-BS", str(Path(__file__).with_name("voice_merge.py")),
               "--evidence", str(self.source), "--output", str(self.output)]
        args = ["--transcripts", str(self.result), "--transcripts", str(other)]
        failed = subprocess.run(cmd + args * 17, capture_output=True)
        self.assertEqual(failed.returncode, 2)
        self.assertFalse(self.output.exists())
        for data in (b"conv_id,msg_id,transcript\nC,m,\xff\n",
                     b"conv_id,msg_id,wrong\nC,m,private-example\n",
                     b"conv_id,msg_id,transcript\nC,m,extra,private-example\n"):
            self.result.write_bytes(data)
            failed = subprocess.run(cmd + args, capture_output=True)
            self.assertEqual(failed.returncode, 2)
            self.assertFalse(self.output.exists())
            self.assertEqual(failed.stdout, b"")
            for denied in [b"synthetic", b"private-example", b"Traceback"]:
                self.assertNotIn(denied, failed.stderr)
        write_csv(self.result, [TRANSCRIPTS, ["C", "m", "第一份"]])
        ok = subprocess.run(cmd + args, capture_output=True)
        self.assertEqual(ok.returncode, 0)
        self.assertEqual(ok.stderr, b"")
        self.assertEqual(json.loads(ok.stdout)["matched_rows"], 2)
        self.assertEqual([r[-1] for r in self.read_copy()[1:]], ["第一份", "第二份"])

    def test_no_last_value_wins_for_source_or_output(self):
        command = [sys.executable, "-B", str(Path(__file__).with_name("voice_merge.py")),
                   "--evidence", str(self.source), "--output", str(self.output),
                   "--transcripts", str(self.result)]
        for key, value in [("--evidence",self.source),("--output",self.output)]:
            attempt = subprocess.run(command+[key+"="+str(value)], capture_output=True)
            self.assertEqual(attempt.returncode, 2)
            self.assertFalse(self.output.exists())
            self.assertNotIn(b"synthetic",attempt.stderr)

    def test_each_result_is_rechecked_after_output_flush(self):
        other = self.root / "second.csv"
        files = [self.result, other]
        for i, changed in enumerate(files):
            for path in files:
                write_csv(path, [TRANSCRIPTS, ["C", "m", "示例"]])
            self.output = self.root / f"changed-{i}.csv"

            def change_at_flush(fd):
                with changed.open("a", encoding="utf-8") as stream:
                    stream.write("C,m,changed\n")

            with patch.object(voice_merge.os, "fsync", change_at_flush), self.assertRaises(ValueError):
                merge(self.source, files, self.output)
            self.assertFalse(self.output.exists())
            self.assertTrue(Path(str(self.output) + ".partial").exists())

    def test_text_policy_before_storage(self):
        for value in [None, 3, [], "私密", "敏 感", "机密", "证件", "家人", "财务", "日记",
                      "健康", "sensitive", "confidential", "x" * 4001, "😀" * 2001,
                      "\ud800", "\ntext", "a\x00b", "示例\ufffd", "【图片】"]:
            self.assertFalse(safe_text(value))
        self.assertTrue(safe_text("😀" * 2000))
        self.assertTrue(safe_text("合成\n测试"))

    def test_invalid_csv_never_creates_copy(self):
        invalid = [
            (self.source, b""),
            (self.source, b"conv_id,msg_id,text,voice_transcript\n"),
            (self.source, b"conv_id,msg_id,text,Voice Transcript\n"),
            (self.source, b"conv_id,msg_id,text,chat_id\n"),
            (self.source, b"conv_id,msg_id,text,content\n"),
            (self.source, b"conv_id,msg_id,text,extra,Extra\n"),
            (self.source, b"conv_id,msg_id,text,\n"),
            (self.source, b"conv_id,msg_id,text,=1\n"),
            (self.source, b"conv_id,text\n"),
            (self.source, b"conv_id,msg_id,extra\n"),
            (self.source, b"conv_id,msg_id,text\na,b,c\na,b,c,d\n"),
            (self.source, b'conv_id,msg_id,text\na,b,"unfinished'),
            (self.result, b"msg_id,conv_id,transcript\n"),
            (self.result, b"conv_id,msg_id,transcript,extra\n"),
            (self.result, b"conv_id,msg_id,transcript\na,b\n"),
            (self.result, b"conv_id,msg_id,transcript\na,b,\xff\n"),
        ]
        for path, data in invalid:
            with self.subTest(index=invalid.index((path, data))):
                previous = path.read_bytes()
                path.write_bytes(data)
                with self.assertRaises(ValueError):
                    merge(self.source, self.result, self.output)
                self.assertFalse(self.output.exists())
                path.write_bytes(previous)

    def test_no_overwrite_or_links(self):
        self.output.write_bytes(b"untouched")
        for path in (self.output, self.source, self.result):
            before = path.read_bytes()
            with self.assertRaises(ValueError):
                merge(self.source, self.result, path)
            self.assertEqual(path.read_bytes(), before)
        link = self.root / "alias"
        try:
            link.symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        new = self.root / "new.csv"
        alias = self.root / "file-link"
        alias.symlink_to(self.result)
        for paths in [(self.source, alias, new), (link / self.source.name, self.result, new),
                      (self.source, self.result, link / new.name)]:
            with self.assertRaises(ValueError):
                merge(*paths)
        self.assertFalse(new.exists())

    def test_third_pass_change_leaves_only_partial(self):
        original = voice_merge._rows
        passes = 0

        def changed(stream, header):
            nonlocal passes
            if header == EVIDENCE:
                passes += 1
            for row in original(stream, header):
                yield row
                if passes == 3 and row[2] != "changed":
                    with self.source.open("a", encoding="utf-8") as synthetic:
                        synthetic.write("C,m,changed\n")

        with patch.object(voice_merge, "_rows", changed), self.assertRaises(ValueError):
            merge(self.source, self.result, self.output)
        self.assertFalse(self.output.exists())
        self.assertTrue(Path(str(self.output) + ".partial").exists())

    def test_write_interruption_and_stale_partial_do_not_publish(self):
        with patch.object(csv, "writer") as writer:
            writer.return_value.writerow.side_effect = [None, OSError("simulated")]
            with self.assertRaises(ValueError):
                merge(self.source, self.result, self.output)
        partial = Path(str(self.output) + ".partial")
        self.assertFalse(self.output.exists())
        self.assertTrue(partial.exists())
        before = partial.read_bytes()
        with self.assertRaises(ValueError):
            merge(self.source, self.result, self.output)
        self.assertEqual(before, partial.read_bytes())
        self.assertFalse(self.output.exists())

    def test_publication_itself_never_overwrites(self):
        partial = Path(str(self.output) + ".partial")
        partial.write_bytes(b"synthetic new copy")
        self.output.write_bytes(b"pre-existing")
        with self.assertRaises((OSError, ValueError)):
            voice_merge._publish(partial, self.output)
        self.assertEqual(self.output.read_bytes(), b"pre-existing")
        self.assertEqual(partial.read_bytes(), b"synthetic new copy")

    def test_only_windows_fixed_drive_accepted(self):
        path = self.root.absolute()
        with (patch("ctypes.windll", create=True) as api, patch.object(sys, "platform", "win32")):
            drive_type = api.kernel32.GetDriveTypeW
            for kind in range(7):
                drive_type.return_value = kind
                self.assertEqual(voice_merge._fixed_drive(path), kind == 3)
                drive_type.assert_called_with(path.anchor)

    def test_nonfixed_drive_rejected_before_file_access(self):
        for path in [self.source, self.result, self.output]:
            with (patch.object(voice_merge, "_fixed_drive", return_value=False),
                  patch.object(Path, "lstat", side_effect=AssertionError("unexpected access")),
                  self.assertRaises(ValueError)):
                voice_merge._checked_path(path, destination=path == self.output)

    def test_reparse_points_and_destination_recheck(self):
        original = Path.lstat
        late = self.root / "new-dir"
        late.mkdir()
        target = late / "out.csv"
        for blocked in [self.source, self.result, late]:
            visits = 0

            def lstat(path):
                nonlocal visits
                info = original(path)
                if path == blocked:
                    visits += 1
                    if blocked != late or visits > 1:
                        return SimpleNamespace(st_mode=info.st_mode,
                                               st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
                return info

            with patch.object(Path, "lstat", lstat), self.assertRaises(ValueError):
                merge(self.source, self.result, target)
            self.assertFalse(target.exists())

    def test_cli_counts_and_errors_exclude_paths_and_cells(self):
        cmd = [sys.executable, "-B", str(Path(__file__).with_name("voice_merge.py")),
               "--evidence", str(self.source), "--transcripts", str(self.result),
               "--output", str(self.output)]
        first = subprocess.run(cmd, capture_output=True)
        self.assertEqual(first.returncode, 0)
        self.assertEqual(json.loads(first.stdout)["matched_rows"], 1)
        self.assertEqual(first.stderr, b"")
        original = self.source.read_bytes(), self.result.read_bytes()
        for args in [cmd, cmd + ["--unexpected", str(self.result)],
                     [*cmd[:-1], str(self.source)], [*cmd[:-1], str(self.result)]]:
            failed = subprocess.run(args, capture_output=True)
            self.assertEqual(failed.returncode, 2)
            self.assertEqual(failed.stdout, b"")
            self.assertNotIn(b"synthetic", failed.stderr)
            self.assertNotIn(b"Traceback", failed.stderr)
            self.assertNotIn("合成示例".encode(), failed.stderr)
            self.assertEqual(original, (self.source.read_bytes(), self.result.read_bytes()))


if __name__ == "__main__":
    unittest.main()
