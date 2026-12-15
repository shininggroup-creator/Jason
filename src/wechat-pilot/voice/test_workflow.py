"""Exercise the complete offline workflow with synthesized PCM and fake responses."""
import csv
import io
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
