"""Exercise the complete offline workflow with synthesized PCM and fake responses."""
import csv
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import wave
import voice_run as runner
from voice_merge import merge


class Workflow(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.manifest = self.root / 'jobs.csv'
        self.groups = self.root / 'groups.csv'
        self.groups.write_text('conv_id\nG1@chatroom\n')
        self.evidence = self.root / 'evidence.csv'
        self.ledger = self.root/'synthetic.sqlite'
        self.result = self.root/'transcripts.csv'
        with self.manifest.open('w', encoding='utf-8-sig',newline='') as batch, \
             self.evidence.open('w',encoding='utf-8-sig',newline='') as records:
            jobs, rows = csv.writer(batch), csv.writer(records)
            jobs.writerow(['conv_id','msg_id','chat_type','audio_file','approved'])
            rows.writerow(['conv_id','msg_id','时间','is_me','chat_type','原文'])
            for n in range(28):
                kind, who = ('private','P') if n<25 else ('group','G'+str(n-24)+'@chatroom')
                file = 'sound-'+str(n)+'.wav'
                with wave.open(str(self.root/file),'wb') as out:
                    out.setparams((1,2,8000,0,'NONE',''))
                    out.writeframes(bytes([n if n!=24 else 1,0])*8000)
                jobs.writerow([who,'m'+str(n),kind,file,'yes' if n!=23 else 'no'])
                rows.writerow([who,'m'+str(n),'2025-05-01',0,kind,'[语音消息]'])
        self.sent=[]
        self.original=self.evidence.read_bytes()

    def stub(self, data):
        self.assertTrue(data.startswith(b'RIFF'))
        self.sent.append(data[44])
        return 'ok', '合成测试第'+str(data[44])+'段', 0

    def memory_ledger(self):
        db = sqlite3.connect(':memory:', isolation_level=None)
        self.addCleanup(db.close)
        runner.initialize(db)
        return db

    def paid_cli(self, db, mode, *, groups=False, after_first=None, before_lock=False):
        # One worker leaves every subsequent clip undispatched at the edit.
        args = ['voice_run', '--root', str(self.root), '--manifest', str(self.manifest),
                '--workers', '1', '--mode', mode, '--send-approved-audio']
        if groups:
            args.extend(['--groups', str(self.groups)])
        if mode == 'continue':
            args.append('--pilot-reviewed')
        before = len(self.sent)

        def send(data, _):
            response = self.stub(data)
            if after_first is not None and len(self.sent) == before + 1:
                after_first()
            return response

        with (patch('sys.argv', args), patch.object(runner, 'locked_state') as writer,
              patch.object(runner.os, 'environ', {'OPENAI_API_KEY': 'mock'}),
              patch.object(runner, 'transcribe', side_effect=send),
              patch.object(runner.http.client, 'HTTPSConnection', side_effect=AssertionError) as network,
              patch('sys.stdout', new_callable=io.StringIO) as log):
            writer.return_value.__enter__.return_value = db
            code = runner.main()
            network.assert_not_called()
            if before_lock:
                writer.assert_not_called()
        output = log.getvalue()
        for private in (str(self.root), 'jobs.csv', 'groups.csv', 'sound-', 'chatroom', '合成测试'):
            self.assertNotIn(private, output)
        return code, json.loads(output.splitlines()[-1])['stop']

    def test_trial_stops_when_another_group_is_deselected(self):
        lines = self.manifest.read_text(encoding='utf-8-sig').splitlines()
        self.manifest.write_text('\n'.join([lines[0], *lines[-3:]]) + '\n', encoding='utf-8')
        original = 'conv_id\nG1@chatroom\nG2@chatroom\nG3@chatroom\n'
        self.groups.write_text(original, encoding='utf-8')
        db = self.memory_ledger()

        def deselect_second():
            self.groups.write_text('conv_id\nG1@chatroom\nG3@chatroom\n', encoding='utf-8')

        result = self.paid_cli(db, 'trial', groups=True, after_first=deselect_second)
        self.assertEqual((result, self.sent), ((3, 'selection_changed'), [25]))
        self.assertEqual(runner.reserved(db), runner.cost(1000))
        self.assertEqual(runner.ledger_totals(db)['complete'], 1)
        # Restore the original selection. The completed clip must be reused.
        self.groups.write_text(original, encoding='utf-8')
        self.assertEqual(self.paid_cli(db, 'trial', groups=True), (0, 'review_pilot'))
        self.assertEqual(self.paid_cli(db, 'trial', groups=True), (0, 'review_pilot'))
        self.assertEqual(self.sent, [25, 26, 27])
        self.assertEqual(runner.reserved(db), 3 * runner.cost(1000))

    def test_continue_stops_when_private_approval_is_revoked(self):
        db = self.memory_ledger()
        self.assertEqual(self.paid_cli(db, 'trial'), (0, 'review_pilot'))
        self.assertEqual(self.sent, list(range(20)))
        original = self.manifest.read_bytes()
        revoked = original.replace(b'sound-21.wav,yes', b'sound-21.wav,no')
        self.assertNotEqual(original, revoked)
        result = self.paid_cli(db, 'continue', after_first=lambda: self.manifest.write_bytes(revoked))
        self.assertEqual((result, self.sent[20:]), ((3, 'selection_changed'), [20]))
        self.assertEqual(runner.reserved(db), 21 * runner.cost(1000))
        self.assertEqual(runner.ledger_totals(db)['complete'], 21)
        self.manifest.write_bytes(original)
        self.assertEqual(self.paid_cli(db, 'continue'), (0, 'finished'))
        self.assertEqual(self.sent, list(range(23)))
        self.assertEqual(runner.reserved(db), 23 * runner.cost(1000))

    def test_group_list_changed_during_plan_stops_before_ledger_lock(self):
        lines = self.manifest.read_text(encoding='utf-8-sig').splitlines()
        self.manifest.write_text('\n'.join([lines[0], *lines[-3:]]) + '\n', encoding='utf-8')
        db = self.memory_ledger()
        plan = runner.plan

        def change_selection(*args, **kwargs):
            planned = plan(*args, **kwargs)
            # Keep the same path and size, but choose a different group.
            self.groups.write_text('conv_id\nG2@chatroom\n', encoding='utf-8')
            return planned

        with patch.object(runner, 'plan', side_effect=change_selection) as scan:
            result = self.paid_cli(db, 'trial', groups=True, before_lock=True)
        scan.assert_called_once()
        self.assertEqual((result, self.sent), ((3, 'selection_changed'), []))
        self.assertEqual(runner.reserved(db), 0)

    def test_manifest_changed_during_wav_verification_stops_before_reservation(self):
        db = self.memory_ledger()
        original = self.manifest.read_bytes()
        revoked = original.replace(b'sound-0.wav,yes', b'sound-0.wav,no')
        self.assertNotEqual(original, revoked)
        verify = runner.verified_bytes

        def revoke_during_verification(*args, **kwargs):
            data = verify(*args, **kwargs)
            self.assertEqual(data[:4], b'RIFF')
            self.manifest.write_bytes(revoked)
            return data

        with patch.object(runner, 'verified_bytes', side_effect=revoke_during_verification) as read:
            result = self.paid_cli(db, 'trial')
        self.assertEqual((result, self.sent), ((3, 'selection_changed'), []))
        read.assert_called_once()
        self.assertEqual(runner.ledger_totals(db)['attempts'], 0)
        self.assertEqual(runner.reserved(db), 0)

    def test_trial_restart_group_selection_and_merge(self):
        private, first = runner.plan(self.root,self.manifest)
        self.assertEqual(first['group_rows'],0)
        self.assertEqual(first['private_rows'],24)
        self.assertEqual(len(private),23)
        tasks, stats = runner.plan(self.root,self.manifest,self.groups)
        self.assertEqual((stats['group_rows'], stats['jobs']),(1,24))
        with sqlite3.connect(self.ledger,isolation_level=None) as storage:
            runner.initialize(storage)
            summary=runner.process(self.root,tasks,storage,'trial',self.stub)
            self.assertEqual(summary['stop'],'review_pilot')
            self.assertEqual(len(self.sent),20)
        storage.close()
        with sqlite3.connect(self.ledger,isolation_level=None) as storage:
            report=runner.process(self.root,tasks,storage,'continue',self.stub)
            self.assertEqual(report['complete'],24)
            self.assertCountEqual(self.sent,[*range(23),25])
            self.assertEqual(report['reserved_micro_usd'],24*runner.cost(1000))
            with self.result.open('x', encoding='utf-8-sig',newline='') as handle:
                self.assertEqual(runner.export_rows(storage,tasks,handle),25)
        storage.close()
        output = self.root/'output.csv'
        report=merge(self.evidence,self.result,output)
        self.assertEqual(report['matched_rows'],25)
        self.assertEqual(self.evidence.read_bytes(),self.original)
        with output.open(encoding='utf-8-sig',newline='') as file:
            for i,row in enumerate(csv.DictReader(file)):
                self.assertEqual(row['原文'],'[语音消息]')
                expected='' if i in (23,26,27) else '合成测试第'+str(i if i!=24 else 1)+'段'
                self.assertEqual(row['voice_transcript'],expected)

    def test_split_batches_progress_and_merge_without_resubmitting(self):
        private, _ = runner.plan(self.root, self.manifest)
        lines = self.manifest.read_text(encoding='utf-8-sig').splitlines()
        group_manifest = self.root / 'group-jobs.csv'
        group_manifest.write_text('\n'.join([lines[0], *lines[-3:]]) + '\n', encoding='utf-8')
        self.assertEqual(runner.plan(self.root, group_manifest)[0], [])
        group, _ = runner.plan(self.root, group_manifest, self.groups)
        self.assertEqual(len(group), 1)
        first, final, chosen = [self.root / (k + '.csv') for k in ('first', 'final', 'chosen')]
        (self.root / 'owner.lock').write_bytes(b'VOICE1')
        db = sqlite3.connect(self.root / 'voice.sqlite', isolation_level=None)
        self.addCleanup(db.close)
        runner.initialize(db)

        def save(path, items):
            with path.open('x', encoding='utf-8-sig', newline='') as handle:
                return runner.export_rows(db, items, handle)

        runner.process(self.root, private, db, 'trial', self.stub)
        count = save(first, private)
        self.assertGreaterEqual(count, 20)
        self.assertTrue(runner.status_report(self.root, group)['batch']['other_pilot_held'])
        self.assertEqual(runner.process(self.root, group, db, 'trial', self.stub)['stop'], 'pilot_held')
        self.assertEqual(len(self.sent), 20)
        runner.process(self.root, private, db, 'continue', self.stub)
        self.assertEqual(save(final, private), 24)
        runner.process(self.root, group, db, 'trial', self.stub)
        self.assertEqual(save(chosen, group), 1)
        self.assertTrue(runner.close_pilot(db, group))
        self.assertCountEqual(self.sent, [*range(23), 25])
        take = runner.status_report(self.root, private)
        self.assertEqual(take['ledger']['complete'], 24)
        self.assertEqual(take['ledger']['attempts'], 24)
        self.assertEqual(take['ledger']['held_pilots'], 0)
        self.assertEqual(take['batch']['complete_rows'], 24)
        self.assertEqual(take['batch']['remaining_estimate_micro_usd'], 0)
        self.assertEqual(take['ledger']['reserved_micro_usd'], 24 * runner.cost(1000))
        out = self.root / 'result.csv'
        stats = merge(self.evidence, [chosen, first, final], out)
        self.assertEqual(stats['matched_rows'], 25)
        self.assertEqual(stats['deduplicated_rows'], count)
        self.assertEqual(stats['missing_transcript_rows'], 3)
        self.assertEqual(stats['unmatched_rows'], 3)
        self.assertEqual(self.evidence.read_bytes(), self.original)
        with out.open(encoding='utf-8-sig', newline='') as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual([i for i, row in enumerate(rows) if not row['voice_transcript']], [23, 26, 27])
        self.assertEqual(rows[25]['voice_transcript'], '合成测试第25段')

    def test_group_selector_cannot_submit_private_audio_by_mistake(self):
        # A private file with the wrong --groups and a mixed manifest
        # must both be stopped before even opening the shared ledger.
        lines = self.manifest.read_text(encoding='utf-8-sig').splitlines()
        private = self.root / 'private.csv'
        private.write_text('\n'.join(lines[:-3]) + '\n', encoding='utf-8')
        for manifest in (self.manifest, private):
            args = ['voice_run', '--root', str(self.root), '--manifest', str(manifest),
                    '--groups', str(self.groups)]
            for mode, extra in [('check', []), ('trial', ['--send-approved-audio']),
                                ('continue', ['--send-approved-audio', '--pilot-reviewed'])]:
                with self.subTest(mode=mode, mixed=manifest==self.manifest), \
                     patch('sys.argv', args + ['--mode', mode, *extra]), \
                     patch.object(runner, 'locked_state') as writer, \
                     patch.object(runner, 'transcribe') as send, \
                     patch('sys.stdout', new_callable=io.StringIO) as log, \
                     patch.object(runner.os, 'environ', {}):
                    self.assertEqual(runner.main(), 3)
                    self.assertIn('separate_group_manifest', log.getvalue())
                    writer.assert_not_called()
                    send.assert_not_called()

    def test_group_only_trial_sends_only_selected_group(self):
        lines = self.manifest.read_text(encoding='utf-8-sig').splitlines()
        chosen = self.root / 'groups-only.csv'
        chosen.write_text('\n'.join([lines[0], *lines[-3:]]) + '\n', encoding='utf-8')
        args = ['voice_run', '--root', str(self.root), '--manifest', str(chosen),
                '--groups', str(self.groups), '--mode', 'trial', '--send-approved-audio']
        db = sqlite3.connect(self.ledger, isolation_level=None)
        self.addCleanup(db.close)
        runner.initialize(db)
        with patch('sys.argv', args), patch.object(runner, 'locked_state') as writer, \
             patch.object(runner, 'transcribe', side_effect=lambda data, _:self.stub(data)), \
             patch('sys.stdout', new_callable=io.StringIO) as log, \
             patch.object(runner.os, 'environ', {'OPENAI_API_KEY':'mock'}):
            writer.return_value.__enter__.return_value = db
            self.assertEqual(runner.main(), 0)
            self.assertIn('review_pilot', log.getvalue())
            self.assertEqual(self.sent, [25])

    def test_status_with_group_selection_reports_coverage_without_names(self):
        lines = self.manifest.read_text(encoding='utf-8-sig').splitlines()
        group = self.root / 'selected-group-tasks.csv'
        group.write_text('\n'.join([lines[0], lines[-3], lines[-2][:-3] + 'no', lines[-1]]),
                         encoding='utf-8-sig')
        self.groups.write_text('conv_id\nG1@chatroom\nG2@chatroom\nG4@chatroom\n')
        (self.root / 'owner.lock').write_bytes(b'VOICE1')
        db = sqlite3.connect(self.root / 'voice.sqlite')
        runner.initialize(db)
        db.close()
        args = ['voice_run', '--root', str(self.root), '--manifest', str(group),
                '--groups', str(self.groups), '--mode', 'status', '--summary']
        with patch('sys.argv', args), patch.object(runner, 'STATE', self.root), \
             patch.object(runner, 'transcribe') as api, patch.object(runner, 'locked_state') as lock, \
             patch('sys.stdout', new_callable=io.StringIO) as log:
            self.assertEqual(runner.main(), 0)
            api.assert_not_called()
            lock.assert_not_called()
            output = log.getvalue()
            self.assertIn('已选 3 个群', output)
            self.assertIn('1 个群有可用录音', output)
            self.assertIn('1 个群暂无可用录音', output)
            self.assertIn('1 个群未在任务表中找到', output)
            self.assertNotIn('chatroom', output)
            self.assertNotIn(str(self.root), output)
            # An explicit empty selection must not look like a private batch.
            self.groups.write_text('conv_id\n')
            args[args.index('--manifest') + 1] = str(self.manifest)
            log.seek(0)
            log.truncate()
            self.assertEqual(runner.main(), 0)
            self.assertIn('已选 0 个群', log.getvalue())
            self.assertIn('私聊录音', log.getvalue())
            lock.assert_not_called()
            api.assert_not_called()

    def test_no_permission_or_key_access_during_default_check(self):
        argv=['test','--root',str(self.root),'--manifest',str(self.manifest)]
        with patch('sys.argv',argv), patch.object(runner,'locked_state') as locks, \
             patch.object(runner,'transcribe') as send, patch('sys.stdout',new_callable=io.StringIO) as seen:
            self.assertEqual(runner.main(),0)
            self.assertNotIn('sound-',seen.getvalue())
            self.assertNotIn('chatroom',seen.getvalue())
            self.assertNotIn('合成测试',seen.getvalue())
            self.assertNotIn(str(self.root),seen.getvalue())
            locks.assert_not_called()
            send.assert_not_called()


if __name__=='__main__':
    unittest.main()
