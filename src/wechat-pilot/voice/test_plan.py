"""Synthetic inputs only. Run with python -B -m unittest test_plan."""
import csv
import ctypes
import hashlib
import io
import os
import stat
from pathlib import Path, PureWindowsPath
import tempfile
import unittest
from unittest.mock import Mock, patch
import wave

import voice_plan
from voice_plan import plan, verified_bytes


HEADER = ("conv_id", "msg_id", "chat_type", "audio_file", "approved")


def wav(frames=801, sample=b"\1\0"):
    output = io.BytesIO()
    with wave.open(output, "wb") as writer:
        writer.setparams((1, len(sample), 8000, 0, "NONE", ""))
        writer.writeframes(sample * frames)
    return output.getvalue()


def row(conv="P", msg="M", kind="private", file="one.wav", approved="yes"):
    return conv, msg, kind, file, approved


class PlanTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.root = self.base / "audio"
        self.root.mkdir()
        self.audio = self.root / "one.wav"
        self.data = wav()
        self.audio.write_bytes(self.data)
        self.manifest = self.base / "manifest.csv"
        self.groups = self.base / "groups.csv"

    def manifest_for(self, *rows, header=HEADER):
        with self.manifest.open("w", encoding="utf-8-sig", newline="") as output:
            writer = csv.writer(output)
            writer.writerow(header)
            writer.writerows(rows)
        return self.manifest

    def test_exact_approval_group_allowlist_and_byte_deduplication(self):
        (self.root / "nested").mkdir()
        (self.root / "nested" / "copy.WAV").write_bytes(self.data)
        (self.root / "other.wav").write_bytes(wav(800, b"\2\0"))
        self.manifest_for(row(), row("G@chatroom", "M", "group", r"nested\copy.WAV"),
                          row("G", "M", "group", "skip.wav"), row("P", "N", file="other.wav"),
                          row("X", file="skip.wav", approved="YES"), row("Y", file="skip.wav", approved=" yes"))
        self.groups.write_text("conv_id\nG@chatroom\n", encoding="utf-8-sig")
        jobs, counts = plan(self.root, self.manifest, self.groups)
        self.assertEqual(len(jobs), 2)
        self.assertEqual(jobs[0]["path"], self.audio.absolute())
        self.assertEqual(jobs[0]["sha256"], hashlib.sha256(self.data).hexdigest())
        self.assertEqual(jobs[0]["ms"], 101)
        self.assertEqual(jobs[0]["refs"], [("P", "M"), ("G@chatroom", "M")])
        self.assertEqual(jobs[1]["refs"], [("P", "N")])
        self.assertEqual(verified_bytes(self.root, jobs[0]), self.data)
        self.assertTrue(all(type(value) is int for value in counts.values()))
        self.assertLessEqual(dict(rows=6, jobs=2, selected_rows=3, private_rows=2,
                                  group_rows=1, skipped_rows=3, ms=201).items(), counts.items())

    def test_no_audio_access_for_rejected_rows(self):
        self.manifest_for(
            row("X", "1"), row("X", "2", "group", approved="no"),
            row("Y", "1"), row("Y", "2", "unknown"),
            row("A@chatroom"), row("B@CHATROOM"), row("C＠chatroom"),
            row("allowlisted"), row("other", "1", "group"), row("Z", approved="no"),
            row("dup"), row("dup", approved="no"),
            row("twice"), row("twice", file="other.wav"))
        self.groups.write_text("conv_id\nallowlisted\nA@chatroom\n", encoding="utf-8")
        original = os.stat

        def guard(path, *args, **kwargs):
            if str(path).startswith(str(self.root)):
                self.fail("Accessed an unauthorized audio path")
            return original(path, *args, **kwargs)

        with patch("os.stat", guard), patch("voice_plan._read_audio", side_effect=AssertionError):
            jobs, counts = plan(self.root, self.manifest, self.groups)
        self.assertEqual(jobs, [])
        self.assertEqual(counts["skipped_rows"], 14)
        self.assertEqual(counts["duplicate_key"], 4)

    def test_any_denied_reference_blocks_the_entire_path(self):
        self.manifest_for(row(), row("G", kind="group", file="ONE.wav"),
                          row("r", file="a/two.wav"), row("s", file=r"A\Two.WAV", approved="no"),
                          row("u", file="three.wav"), row("", file="./THREE.wav"),
                          row("v", file="four.wav"), row("dup", file="four.wav"), row("dup", file="five.wav"))
        with patch("voice_plan._read_audio", side_effect=AssertionError):
            jobs, counts = plan(self.root, self.manifest)
        self.assertEqual(jobs, [])
        self.assertEqual(counts["blocked_path"], 4)
        self.assertEqual(counts["skipped_rows"], 9)

    def test_only_approved_references_can_share_one_file(self):
        self.manifest_for(row(), row("G", kind="group"), row("P", msg="N"))
        self.groups.write_text("conv_id\nG\n", encoding="utf-8")
        jobs, counts = plan(self.root, self.manifest, self.groups)
        self.assertEqual(counts["selected_rows"], 3)
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["refs"], [("P", "M"), ("G", "M"), ("P", "N")])

    def test_groups_default_to_none(self):
        self.manifest_for(row("G", kind="group"))
        self.assertEqual(plan(self.root, self.manifest)[0], [])
        for value in ("", "conv_id\n", "conv_id\nGG\n"):
            self.groups.write_text(value, encoding="utf-8")
            self.assertEqual(plan(self.root, self.manifest, self.groups)[0], [])

    def test_group_totals_count_ids_not_rows_or_uploads(self):
        self.manifest_for(
            row("GA", kind="group"), row("GA", "N", "group"), row("GB", kind="group"),
            row("GC", kind="group", file="absent.wav"),
            row("GD", kind="group", file="not-approved.wav", approved="no"),
            row("GE", kind="private", file="wrong-type.wav"),
            row("GX", kind="group", file="not-selected.wav"))
        self.groups.write_text("conv_id\nGA\nGB\nGB\nGC\nGD\nGE\nGU\n", encoding="utf-8-sig")
        jobs, counts = plan(self.root, self.manifest, self.groups)
        self.assertEqual(len(jobs), 1)
        self.assertEqual(counts["group_rows"], 3)
        self.assertEqual(counts["requested_groups"], 6)
        self.assertEqual(counts["ready_groups"], 2)
        self.assertEqual(counts["unavailable_groups"], 3)
        self.assertEqual(counts["missing_groups"], 1)
        self.assertEqual(counts["unselected_group"], 1)
        self.assertTrue(all(type(value) is int for value in counts.values()))

    def test_group_totals_when_nothing_can_be_read(self):
        self.manifest_for(row("GA", kind="group", approved="no"), row("GX", kind="group"))
        with patch("voice_plan._read_audio", side_effect=AssertionError):
            for path, body, expected in (
                    (None, "", (0, 0, 0, 0)), (self.groups, "conv_id\n", (0, 0, 0, 0)),
                    (self.groups, "conv_id\nGA\nGU\n", (2, 0, 1, 1))):
                self.groups.write_text(body, encoding="utf-8")
                jobs, counts = plan(self.root, self.manifest, path)
                self.assertEqual(jobs, [])
                self.assertEqual(tuple(counts[k] for k in ("requested_groups", "ready_groups",
                                                           "unavailable_groups", "missing_groups")), expected)

    def test_group_report_uses_one_inventory_pass_and_list_order(self):
        self.groups.write_text("conv_id\nLate\nAbsent\nEarly\nHeld\n", encoding="utf-8-sig")
        self.manifest_for(
            row("Early", kind="group"), row("Early", "B", "group"),
            row("Held", kind="group", file="restricted.wav", approved="no"),
            row("Late", "C", "group"), row("Late", "D", "group", "unknown.wav"),
            row("Outside", kind="group", file="unknown.wav"))
        expected = plan(self.root, self.manifest, self.groups)[1]
        with patch("voice_plan._rows", wraps=voice_plan._rows) as tables, patch(
                "voice_plan._read_audio", wraps=voice_plan._read_audio) as audio:
            counts, rows = voice_plan.group_report(self.root, self.manifest, self.groups)
        self.assertEqual([call.args[0] for call in tables.call_args_list], [self.groups, self.manifest])
        self.assertEqual([call.args[0] for call in audio.call_args_list], [self.audio] * 3)
        self.assertEqual(counts, expected)
        self.assertEqual(counts["jobs"], 1)
        self.assertEqual(counts["unselected_group"], 1)
        self.assertEqual(rows, [
            dict(ordinal=1, rows=2, ready=1, reasons={"blocked_path": 1}),
            dict(ordinal=2, rows=0, ready=0, reasons={}),
            dict(ordinal=3, rows=2, ready=2, reasons={}),
            dict(ordinal=4, rows=1, ready=0, reasons={"unapproved": 1}),
        ])

    def test_group_report_every_row_has_one_outcome(self):
        self.groups.write_text("conv_id\nGA\nGB\n", encoding="utf-8")
        (self.root / "empty.wav").write_bytes(b"")
        (self.root / "bad.wav").write_bytes(b"invalid")
        (self.root / "short.wav").write_bytes(wav(799))
        with (self.root / "large.wav").open("wb") as output:
            output.truncate(24000001)
        self.manifest_for(
            row("GA", "", "group", "invalid-id.wav"),
            row("GA", "Dup", "group", "a.wav"), row("GA", "Dup", "group", "b.wav", "no"),
            row("GA", "Dup", "group", "c.wav"), row("GA", "Blocked", "group", "C.wav"),
            row("GA", "No", "group", "d.wav", "no"), row("GA", "Ready", "group"),
            row("GB", "One", "group", "conflict.wav"), row("GB", "Two", "unknown", "x.wav"),
            *(row("GA", f"Id{i}", "group", name) for i, name in enumerate((
                "../outside.wav", "empty.wav", "bad.wav", "short.wav", "large.wav",
                "missing.wav", "locked.wav"))))
        read = voice_plan._read_audio

        def simulated_access(path):
            if path.name == "locked.wav":
                raise PermissionError("private detail")
            return read(path)

        with patch("voice_plan._read_audio", simulated_access):
            counts, rows = voice_plan.group_report(self.root, self.manifest, self.groups)
            self.assertEqual(counts, plan(self.root, self.manifest, self.groups)[1])
        self.assertEqual(rows, [
            dict(ordinal=1, rows=14, ready=1, reasons=dict(
                invalid_id=1, duplicate_key=3, blocked_path=1, unapproved=1, unsafe_path=1,
                empty=1, invalid_wav=1, duration=1, too_large=1, missing=1, unreadable=1)),
            dict(ordinal=2, rows=2, ready=0, reasons={"uncertain_chat": 2}),
        ])
        for item in rows:
            self.assertEqual(item["rows"], item["ready"] + sum(item["reasons"].values()))
            self.assertTrue(all(type(n) is int and n > 0 for n in item["reasons"].values()))

    def test_group_report_refuses_private_rows_before_audio(self):
        self.groups.write_text("conv_id\nGA\n", encoding="utf-8")
        for entry in (row("Other"), row("GA", "N", "private", approved="no"), row("", ""),
                      row("Other",kind="Private"), row("Other",kind="private ")):
            self.manifest_for(row("GA", kind="group"), entry)
            with patch("voice_plan._audio_path", side_effect=AssertionError):
                with self.assertRaises(voice_plan.MixedManifest) as caught:
                    voice_plan.group_report(self.root, self.manifest, self.groups)
            self.assertIsInstance(caught.exception, ValueError)
            self.assertNotIn("Other", str(caught.exception))
            self.assertNotIn("GA", str(caught.exception))

    def test_group_report_requires_distinct_bounded_list_only_in_report_mode(self):
        self.manifest_for(row("G1", kind="group"))
        full = "conv_id\n" + "".join(f"G{i}\n" for i in range(5000))
        with patch("voice_plan._read_audio", side_effect=AssertionError):
            with self.assertRaises(ValueError):
                voice_plan.group_report(self.root, self.manifest, None)
            for value in ("", "conv_id\n", "conv_id\nG1\nG1\n", full + "G5000\n"):
                self.groups.write_text(value, encoding="utf-8")
                with self.assertRaises(ValueError):
                    voice_plan.group_report(self.root, self.manifest, self.groups)
        self.assertEqual(plan(self.root, self.manifest, self.groups)[1]["requested_groups"], 5001)
        self.groups.write_text(full, encoding="utf-8")
        counts, rows = voice_plan.group_report(self.root, self.manifest, self.groups)
        self.assertEqual(len(rows), 5000)
        self.assertEqual(counts["missing_groups"], 4999)
        self.assertEqual(rows[-1], dict(ordinal=5000, rows=0, ready=0, reasons={}))

    def test_ambiguous_identifiers(self):
        invalid = ["", "unknown", "0", "我", "un\u200bknown", " X", "X ", "X\n", "A" * 101,
                   "X@fake", "=X", "password", "0" * 10, "N/A", "null", "a/b", "bank", "passport", "令牌", "账户"]
        self.manifest_for(*(row(value, str(i + 1)) for i, value in enumerate(invalid)),
                          *(row("ok", value) for value in invalid))
        self.assertEqual(plan(self.root, self.manifest)[0], [])

    def test_bad_tables_abort_without_exposing_paths(self):
        for bad in (self.manifest_for(row(), header=HEADER[::-1]).read_bytes(),
                    b"\xff", b"", self.manifest_for(row(), ("x",)).read_bytes()):
            self.manifest.write_bytes(bad)
            with self.assertRaises(ValueError) as caught:
                plan(self.root, self.manifest)
            self.assertNotIn(str(self.manifest), str(caught.exception))
        self.manifest_for(row())
        for bad in ("id\nG", "conv_id\nG,extra", "conv_id\n*"):
            self.groups.write_text(bad, encoding="utf-8")
            with self.assertRaises(ValueError):
                plan(self.root, self.manifest, self.groups)

    def test_paths_rejected_before_file_lookup(self):
        (self.base / "outside.wav").write_bytes(self.data)
        names = ["", "../outside.wav", r"..\outside.wav", str(self.audio),
                 "//host/share/one.wav", r"\\host\share\one.wav", "C:/one.wav",
                 "C:one.wav", "./one.wav", "one.wav:stream", "NUL.wav", "one.wav.",
                 "one.mp3", "hidden\u202e.wav", ".one.wav", "password.wav", "证件.wav", "pass word.wav", "COM¹.wav"]
        self.manifest_for(*(row(msg=str(i + 1), file=name) for i, name in enumerate(names)))
        jobs, counts = plan(self.root, self.manifest)
        self.assertEqual(jobs, [])
        self.assertEqual(counts["unsafe_path"], len(names))

    def test_links_and_replaced_files(self):
        job = plan(self.root, self.manifest_for(row()))[0][0]
        (self.root / "copy.wav").write_bytes(self.data)
        for changes in (dict(ms=100), dict(sha256=""), dict(path=self.root / "copy.wav")):
            with self.assertRaises(ValueError):
                verified_bytes(self.root, job | changes)
        self.audio.write_bytes(wav(sample=b"\2\0"))
        with self.assertRaises(ValueError):
            verified_bytes(self.root, job)
        try:
            (self.root / "link.wav").symlink_to(self.audio)
            (self.root / "alias").symlink_to(self.root, target_is_directory=True)
            (self.root / "hard.wav").hardlink_to(self.audio)
            linked = self.base / "alias.csv"
            linked.symlink_to(self.manifest)
        except OSError:
            self.skipTest("Link creation unavailable")
        self.manifest_for(row(file="link.wav"), row(msg="2", file="alias/copy.wav"),
                          row(msg="3", file="hard.wav"))
        self.assertEqual(plan(self.root, self.manifest)[0], [])
        with self.assertRaises(ValueError):
            plan(self.root, linked)

    def test_mapped_drives_are_rejected_before_stat(self):
        local = PureWindowsPath("Q:/demo/audio")
        windows = Mock()
        windows.name = "nt"
        with patch("voice_plan.os", windows), patch.object(
                ctypes, "windll", create=True) as windll, patch("voice_plan._regular") as check:
            drive_type = windll.kernel32.GetDriveTypeW
            for code in (0, 1, 2, 4, 5, 6):
                drive_type.return_value = code
                with self.assertRaises(ValueError):
                    voice_plan._absolute(local)
            drive_type.return_value = 3
            self.assertEqual(voice_plan._absolute(local), local)
            drive_type.assert_called_with(local.anchor)
            for path in (r"Q:file", r"Q:\file:stream", r"\\host\share\file"):
                with self.assertRaises(ValueError):
                    voice_plan._absolute(PureWindowsPath(path))
            self.assertEqual(drive_type.call_count, 7)
            check.assert_not_called()

    def test_reparse_ancestor_and_handle_swap(self):
        self.manifest_for(row())
        original = Path.lstat

        def reparse(path):
            info = original(path)
            if path == self.root:
                return Mock(st_mode=info.st_mode, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
            return info

        with patch.object(Path, "lstat", reparse):
            self.assertEqual(plan(self.root, self.manifest)[1]["unsafe_path"], 1)

        other = self.root / "other.wav"
        other.write_bytes(self.data)
        native_open = os.open

        def swap(path, flags):
            return native_open(other if path == str(self.audio) else path, flags)

        with patch("voice_plan._open_file", swap):
            self.assertEqual(plan(self.root, self.manifest)[1]["unsafe_path"], 1)

    def test_metadata_chunk_rejected_even_when_lengths_match(self):
        # Structurally valid RIFF with an extra LIST chunk before the PCM data.
        chunk = b"LIST" + (4).to_bytes(4, "little") + b"INFO"
        data = self.data[:36] + chunk + self.data[36:]
        self.audio.write_bytes(b"RIFF" + (len(data) - 8).to_bytes(4, "little") + data[8:])
        self.assertEqual(plan(self.root, self.manifest_for(row()))[1]["invalid_wav"], 1)

    def test_wav_validation_and_boundaries(self):
        bad = [b"", b"invalid", wav(0), wav(799), wav(960001), self.data[:-1],
               self.data + b"trailing", self.data[:20] + b"\3\0" + self.data[22:],
               self.data[:28] + bytes(4) + self.data[32:],
               self.data[:40] + bytes(4) + self.data[44:]]
        for i, data in enumerate(bad):
            (self.root / f"bad{i}.wav").write_bytes(data)
        with (self.root / "big.wav").open("wb") as output:
            output.truncate(24000001)
        (self.root / "max.wav").write_bytes(wav(960000))
        self.manifest_for(*(row(msg=f"bad{i}", file=f"bad{i}.wav") for i in range(len(bad))),
                          row(msg="large", file="big.wav"), row(msg="missing", file="missing.wav"),
                          row(msg="max", file="max.wav"))
        jobs, counts = plan(self.root, self.manifest)
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["ms"], 120000)
        self.assertEqual(counts["skipped_rows"], len(bad) + 2)
        self.assertEqual(counts["too_large"], 1)
        self.assertEqual(counts["missing"], 1)


if __name__ == "__main__":
    unittest.main()
