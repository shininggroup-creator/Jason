"""Offline only. No endpoint calls, secrets or actual recordings."""
import csv
import hashlib
import io
import json
import sqlite3
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import voice_run as runner


def jobs(n):
    return [dict(path=None, sha256=hashlib.sha256(str(i).encode()).hexdigest(),
                 ms=15000, refs=[('p', str(i+1))]) for i in range(n)]


class Runner(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:', isolation_level=None)
        self.addCleanup(self.db.close)
        runner.initialize(self.db)
        self.calls = []
        self.files = patch.object(runner, 'verified_bytes', side_effect=lambda root, job: job['sha256'].encode())
        self.files.start()
        self.addCleanup(self.files.stop)

    def send(self, blob):
        self.calls.append(blob)
        return 'ok', '合成文字', 0

    def run_set(self, data, mode='trial', sender=None, workers=4):
        return runner.process(None, data, self.db, mode, sender or self.send,
                              workers=workers, wait=lambda t: None, progress=lambda d: None)

    def test_pilot_stop_reuse_and_review(self):
        items=jobs(24)
        items[0]['refs'].append(('q', 'M3'))
        self.assertEqual(self.run_set(items,'continue')['stop'], 'pilot_required')
        self.assertEqual(self.run_set(items)['complete'],20)
        self.assertEqual(len(self.calls),20)
        self.run_set(items)
        self.assertEqual(len(self.calls),20)
        outcome=self.run_set(items,'continue')
        self.assertEqual((len(set(self.calls)),outcome['complete']),(24,24))
        self.assertNotIn('合成',json.dumps(outcome,ensure_ascii=False))
        output=io.StringIO()
        runner.export_rows(self.db,items,output)
        rows=list(csv.reader(io.StringIO(output.getvalue())))
        self.assertEqual(rows[0],['conv_id','msg_id','transcript'])
        self.assertEqual(len(rows),26)
        self.assertIn(['q','M3','合成文字'],rows)
        self.assertEqual(self.run_set(items[10:]+jobs(31)[24:],'continue')['stop'],'pilot_required')

    def test_pilot_cannot_be_bypassed_by_reordering(self):
        data=jobs(45)
        self.assertEqual(self.run_set(data)['stop'],'review_pilot')
        self.assertEqual(self.run_set(data[::-1])['stop'],'pilot_held')
        self.assertEqual(len(self.calls),20)
        changed=jobs(20)
        changed[0]['refs']=[('Z','different')]
        with self.assertRaises(ValueError):
            runner.export_rows(self.db,changed,io.StringIO())
        self.assertEqual(self.run_set(data,'continue')['complete'],45)
        self.assertEqual(self.run_set(data[::-1])['stop'],'review_pilot')
        self.assertEqual(len(self.calls),45)

    def test_sensitive_answer_refused_before_storage(self):
        info=self.run_set(jobs(1),sender=lambda b: ('ok','验证码测试',0))
        self.assertEqual(info['stop'],'review')
        self.assertFalse(self.db.execute("SELECT transcript FROM request").fetchone()[0])

    def test_no_short_confirmation_switches(self):
        with patch('sys.argv',['run','--root','.','--manifest','x.csv','--mode','continue','--s','--p']), patch.object(runner,'plan') as method:
            with self.assertRaises(ValueError):
                runner.main()
            method.assert_not_called()

    def test_changed_file_not_sent(self):
        with patch.object(runner, 'verified_bytes', side_effect=ValueError('private name')):
            out=self.run_set(jobs(2))
        self.assertEqual(out['stop'],'changed')
        self.assertEqual(out['reserved_micro_usd'],0)
        self.assertFalse(self.calls)

    def test_cost_bound_even_with_inflight(self):
        with patch.object(runner,'CAP',runner.cost(15000)*2):
            out=self.run_set(jobs(9))
            self.assertEqual(out['stop'],'budget')
            self.assertEqual(len(self.calls),2)
            self.assertEqual(out['reserved_micro_usd'],runner.CAP)
            self.run_set(jobs(9))
            self.assertEqual(len(self.calls),2)

    def test_uncertain_is_not_automatically_resent(self):
        def lost(blob):
            self.calls.append(blob)
            raise OSError('not for display')
        info=self.run_set(jobs(1),sender=lost)
        self.assertEqual(info['stop'],'uncertain')
        self.assertEqual(self.run_set(jobs(1))['complete'],0)
        self.assertEqual(len(self.calls),1)
        self.assertNotIn('not for display',str(info))
        self.assertEqual(info['reserved_micro_usd'],runner.cost(15000))

    def test_rate_retry_counts_against_budget(self):
        def throttle(blob):
            self.calls.append(blob)
            if len(self.calls)==1:
                return 'rate','',2
            return 'ok','合成试验',0
        result=self.run_set(jobs(1),sender=throttle)
        self.assertEqual(len(self.calls),2)
        self.assertEqual(result['complete'],1)
        self.assertEqual(result['reserved_micro_usd'],2*runner.cost(15000))

    def test_denied_stops_and_bad_sample_cannot_pass(self):
        for failure in ('auth','quota','model'):
            out=self.run_set(jobs(20),sender=lambda b: (failure,'',0),workers=1)
            self.assertEqual(out['stop'],failure)
            self.assertEqual(out['complete'],0)
        out=self.run_set(jobs(20),sender=lambda b: ('ok','  ',0),workers=1)
        self.assertEqual(out['stop'],'review')
        self.assertEqual(self.run_set(jobs(20),'continue')['stop'],'pilot_required')
        self.assertFalse(self.calls)

    def test_after_loss_no_second_budget_or_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory=Path(tmp)
            with (directory/'owner.lock').open('a+b') as handle:
                with runner.local_ledger(directory, handle) as db:
                    runner.process(None,jobs(1),db,'trial',self.send)
                with runner.local_ledger(directory, handle) as db:
                    self.assertEqual(runner.reserved(db),runner.cost(15000))
                    self.assertEqual(runner.observe(db)[jobs(1)[0]['sha256']],'done')
                self.assertEqual(len(self.calls),1)
            for marker in (b'VOICE1',b'unknown'):
                with tempfile.TemporaryDirectory() as altered:
                    target=Path(altered)
                    with (target/'owner.lock').open('a+b') as handle:
                        handle.write(marker)
                        handle.flush()
                        with self.assertRaises(ValueError), runner.local_ledger(target,handle):
                            self.fail('Missing ledger reopened')
                        self.assertFalse((target/'voice.sqlite').exists())

    def test_no_partial_export(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'out.csv'
            data=jobs(1)
            self.run_set(data)
            with patch.object(runner,'export_rows',side_effect=OSError('full')):
                with self.assertRaises(OSError):
                    runner.write_results(self.db,data,path)
                self.assertFalse(path.exists())
                self.assertTrue(path.with_suffix('.csv.partial').exists())
            path=Path(temp)/'new.csv'
            self.assertEqual(runner.write_results(self.db,data,path),1)
            self.assertIn('合成文字',path.read_text(encoding='utf-8-sig'))

    def test_wire_and_no_redirect(self):
        data,typ=runner.multipart(b'RIFF demo')
        self.assertIn(b'filename="voice.wav"',data)
        self.assertIn(b'gpt-transcribe',data)
        self.assertIn(b'RIFF demo',data)
        self.assertIn('boundary=',typ)
        self.assertEqual(data.count(b'Content-Disposition:'),2)
        with patch.object(runner.http.client, 'HTTPSConnection') as h:
            h.return_value.getresponse.return_value.status=307
            result=runner.transcribe(b'RIFF demo', 'test-only')
            self.assertEqual(result[0],'uncertain')
            self.assertEqual(h.call_count,1)
            self.assertEqual(h.call_args.args[0],'api.openai.com')
            self.assertEqual(h.return_value.request.call_args.args[:2],('POST','/v1/audio/transcriptions'))


if __name__=='__main__':
    unittest.main()
