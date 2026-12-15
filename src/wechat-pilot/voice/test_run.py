"""Offline only. No endpoint calls, secrets or actual recordings."""
import csv
import hashlib
import io
import json
import sqlite3
import tempfile
import threading
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
import voice_run as runner


def jobs(n):
    return [dict(path=None, sha256=hashlib.sha256(str(i).encode()).hexdigest(),
                 ms=15000, refs=[('p', str(i+1))]) for i in range(n)]


def reply(body=b'{"text":"synthetic"}', status=200, headers=b'', length=None):
    """Run a synthetic response through the same framing code as HTTPS."""
    if length is None:
        length = len(body)
    return wire_response(status, b'Content-Length: %d\r\n' % length + headers, body)


def wire_response(status, headers, body):
    stream = io.BytesIO(b'HTTP/1.1 %d Test\r\n' % status + headers + b'\r\n' + body)
    sock = Mock()
    sock.makefile.return_value = stream
    response = runner.http.client.HTTPResponse(sock)
    response.begin()
    return response


def synthetic_send(blob):
    return runner.transcribe(blob, 'test-only')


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

    def test_transport_reuses_one_worker(self):
        conn = Mock()
        conn.getresponse.side_effect = reply
        with patch.object(runner.http.client, 'HTTPSConnection', return_value=conn) as construct, \
                patch.object(runner.ssl, 'create_default_context') as context:
            report = self.run_set(jobs(3), sender=synthetic_send, workers=1)
        self.assertEqual(report['complete'], 3)
        self.assertEqual((construct.call_count, context.call_count), (1, 1))
        self.assertEqual((conn.request.call_count, conn.close.call_count), (3, 1))
        self.assertEqual(construct.call_args.kwargs['timeout'], 90)
        self.assertEqual(report['performance']['connections_reused'], 2)

    def test_standalone_calls_and_separate_runs_close(self):
        conns = [Mock() for _ in range(4)]
        for conn in conns:
            conn.getresponse.side_effect = reply
        with patch.object(runner.http.client, 'HTTPSConnection', side_effect=conns), \
                patch.object(runner.ssl, 'create_default_context') as context:
            for _ in range(2):
                self.assertEqual(synthetic_send(b'x'), ('ok', 'synthetic', 0))
            for count in (1, 2):
                report = self.run_set(jobs(count), sender=synthetic_send, workers=1)
                self.assertEqual(report['performance']['completed'], 1)
                self.assertTrue(runner.close_pilot(self.db, jobs(count)))
        self.assertEqual(context.call_count, 4)
        for conn in conns:
            conn.close.assert_called_once()

    def test_each_worker_owns_its_tls_connection(self):
        barrier = threading.Barrier(2, timeout=3)
        owners = {}
        def connect(*args, **kwargs):
            conn = Mock()
            threads = []
            owners[conn] = (kwargs['context'], threads)
            def request(*args, **kwargs):
                threads.append(threading.get_ident())
                barrier.wait()
            conn.request.side_effect = request
            conn.getresponse.side_effect = reply
            return conn
        with patch.object(runner.http.client, 'HTTPSConnection', side_effect=connect), \
                patch.object(runner.ssl, 'create_default_context', side_effect=object):
            report = self.run_set(jobs(4), sender=synthetic_send, workers=2)
        self.assertEqual(report['complete'], 4)
        self.assertEqual(len(owners), 2)
        self.assertEqual(len({ctx for ctx, threads in owners.values()}), 2)
        self.assertEqual(len({threads[0] for ctx, threads in owners.values()}), 2)
        for conn, (context, threads) in owners.items():
            self.assertEqual(threads, [threads[0]] * 2)
            conn.close.assert_called_once()

    def test_server_close_and_expired_connection(self):
        clock = Mock()
        clock.monotonic.return_value = 0.
        def read_audio(root, job):
            if job == jobs(3)[2]:
                clock.monotonic.return_value = 60.
            return b'clip'
        conns = [Mock() for _ in range(3)]
        for conn in conns:
            conn.getresponse.side_effect = reply
        conns[0].getresponse.side_effect = [reply(headers=b'Connection: close\r\n')]
        with patch.object(runner, 'time', clock), \
                patch.object(runner, 'verified_bytes', side_effect=read_audio), \
                patch.object(runner.http.client, 'HTTPSConnection', side_effect=conns), \
                patch.object(runner.ssl, 'create_default_context') as context:
            report = self.run_set(jobs(3), sender=synthetic_send, workers=1)
        self.assertEqual(report['complete'], 3)
        self.assertEqual(report['performance']['connections_created'], 3)
        context.assert_called_once()
        for conn in conns:
            conn.close.assert_called_once()

    def test_stale_connection_never_replays_a_request(self):
        for phase in ('send', 'getresponse', 'read'):
            with self.subTest(phase=phase), sqlite3.connect(':memory:', isolation_level=None) as db:
                self.addCleanup(db.close)
                runner.initialize(db)
                conn = Mock()
                failed = TimeoutError()
                if phase == 'send':
                    conn.request.side_effect = [None, BrokenPipeError()]
                if phase == 'read':
                    failed = reply()
                    failed.read = Mock(side_effect=TimeoutError())
                conn.getresponse.side_effect = [reply(), failed]
                with patch.object(runner.http.client, 'HTTPSConnection', return_value=conn) as create, \
                        patch.object(runner.ssl, 'create_default_context'):
                    report = runner.process(None, jobs(2), db, 'trial', synthetic_send, workers=1)
                    runner.process(None, jobs(2), db, 'trial', synthetic_send, workers=1)
                self.assertEqual(report['stop'], 'uncertain')
                self.assertEqual(report['reserved_micro_usd'], 2 * runner.cost(15000))
                self.assertEqual(conn.request.call_count, 2)
                create.assert_called_once()
                conn.close.assert_called_once()

    def test_truncated_or_oversized_reply_never_authorizes_retry(self):
        body = b'{"error":{"code":"rate_limit_exceeded"}}'
        for res in (reply(body, 429, length=len(body)+1), reply(body.ljust(65537), 429),
                    reply(body, 429, headers=b'Content-Length: 999\r\n'),
                    wire_response(429, b'Content-Length: invalid\r\n', body),
                    wire_response(429, b'Connection: close\r\n', body),
                    reply(length=1000), reply(length=262145), reply(b'{')):
            with self.subTest(length=res.length, status=res.status), \
                    patch.object(runner.http.client, 'HTTPSConnection') as create, \
                    patch.object(runner.ssl, 'create_default_context'):
                conn = create.return_value
                conn.getresponse.return_value = res
                with self.assertRaises(ValueError):
                    synthetic_send(b'x')
                conn.request.assert_called_once()
                conn.close.assert_called_once()
                self.assertTrue(res.isclosed())

    def test_chunked_response_must_finish_before_reuse(self):
        header = b'Transfer-Encoding: chunked\r\n'
        body = b'{"text":"synthetic"}'
        chunk = b'%x\r\n' % len(body) + body + b'\r\n'
        with patch.object(runner.http.client, 'HTTPSConnection') as create, \
                patch.object(runner.ssl, 'create_default_context'):
            conn = create.return_value
            conn.getresponse.side_effect = [wire_response(200, header, chunk + b'0\r\n\r\n'),
                                            wire_response(200, header, chunk)]
            report = self.run_set(jobs(2), sender=synthetic_send, workers=1)
        self.assertEqual((report['complete'], report['stop']), (1, 'uncertain'))
        create.assert_called_once()
        self.assertEqual(conn.request.call_count, 2)
        conn.close.assert_called_once()

    def test_progress_and_rate_counters_are_per_run_only(self):
        clock = Mock()
        clock.monotonic.return_value = 0.
        def advance(seconds):
            clock.monotonic.return_value += seconds
        def local(*args):
            advance(0.5)
            return b'synthetic-audio'
        responses = iter([reply(b'{"error":{"code":"rate_limit_exceeded"}}', 429,
                                b'Retry-After: 3\r\n'), reply()])
        def answer():
            advance(11)
            return next(responses)
        conn = Mock()
        conn.request.side_effect = lambda *a, **kw: advance(1)
        conn.getresponse.side_effect = answer
        progress = []
        with patch.object(runner, 'time', clock), \
                patch.object(runner, 'verified_bytes', side_effect=local), \
                patch.object(runner.http.client, 'HTTPSConnection', return_value=conn), \
                patch.object(runner.ssl, 'create_default_context'):
            report = runner.process(None, jobs(1), self.db, 'trial', synthetic_send,
                                    workers=1, wait=advance, progress=progress.append)
        self.assertEqual(report['stop'], 'review_pilot')
        self.assertEqual(progress[0]['performance']['requests'], 1)
        self.assertEqual(report['performance'], dict(
            requests=2, connections_created=2, connections_reused=0,
            local_check_seconds=1, send_seconds=2, response_seconds=22,
            rate_limits=1, rate_wait_seconds=3, completed=1,
            elapsed_seconds=28, completed_per_minute=round(60/28, 3)))
        for info in progress + [report]:
            self.assertTrue(all(isinstance(v, (int, float)) for v in info['performance'].values()))
            self.assertNotIn('synthetic', str(info))
            self.assertNotIn('test-only', str(info))
        self.assertEqual(self.run_set(jobs(1))['performance']['completed'], 0)
        self.assertNotIn('performance', str(runner.ledger_totals(self.db)))

    def test_warm_connection_cannot_bypass_worker_authorization(self):
        checks = Mock()
        def current(metadata_only=False):
            return metadata_only or checks.accepted()
        checks.accepted.side_effect = [True, True, False, False]
        checks.current.side_effect = current
        with patch.object(runner.http.client, 'HTTPSConnection') as create, \
                patch.object(runner.ssl, 'create_default_context'):
            conn = create.return_value
            conn.getresponse.side_effect = reply
            report = runner.process(None, jobs(2), self.db, 'trial', synthetic_send,
                                    workers=1, selection=checks)
        self.assertEqual(report['stop'], 'selection_changed')
        self.assertEqual(report['reserved_micro_usd'], runner.cost(15000))
        conn.request.assert_called_once()
        conn.close.assert_called_once()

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

    def test_ambiguous_modes_are_not_charged(self):
        basic=['test','--root','d','--manifest','m','--mode','trial','--send-approved-audio']
        for values in [['--mode','status']+basic[1:], basic[1:]+['--mode=trial'],
                       basic[1:]+['--root=r'], basic[1:]+['--manifest','a'],
                       basic[1:]+['--groups','a','--groups=b']]:
            with patch('sys.argv',['r']+values),patch.object(runner,'plan') as load, \
                 patch.object(runner,'locked_state') as lock,patch.object(runner.os.environ,'get') as key:
                with self.assertRaises(ValueError):
                    runner.main()
                load.assert_not_called()
                lock.assert_not_called()
                self.assertNotIn('OPENAI_API_KEY',[c.args[0] for c in key.call_args_list])

    def test_close_and_retry_hold_exact_batch_only(self):
        active=jobs(27)
        other=active[::-1]
        out=self.run_set(active,sender=lambda blob:('auth','',0),workers=1)
        self.assertEqual(out['stop'],'auth')
        self.assertFalse(runner.close_pilot(self.db,other))
        self.assertEqual(self.run_set(other)['stop'],'pilot_held')
        self.assertTrue(runner.close_pilot(self.db,active))
        self.assertFalse(runner.close_pilot(self.db,active))
        self.assertEqual(self.run_set(active)['stop'],'review_pilot')
        self.assertEqual(self.run_set(other)['stop'],'pilot_held')
        self.assertEqual(len(self.calls),20)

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

    def selection(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        base = Path(folder.name).resolve()
        manifest, groups = base/'jobs.csv', base/'groups.csv'
        manifest.write_bytes(b'conv_id,msg_id,chat_type,audio_file,approved\nG,m,group,X.wav,yes\n')
        groups.write_bytes(b'conv_id\nG\n')
        return runner.Selection(manifest, groups), manifest, groups

    def test_selection_revoked_while_reading_clip(self):
        guard, _, groups = self.selection()
        def changed(root, job):
            groups.write_bytes(b'conv_id\nH\n')
            return b'synthetic'
        with patch.object(runner, 'verified_bytes', side_effect=changed):
            report = runner.process(None,jobs(2),self.db,'trial',self.send,selection=guard)
        self.assertEqual(report['stop'],'selection_changed')
        self.assertEqual(report['reserved_micro_usd'],0)
        self.assertFalse(self.calls)
        self.assertFalse(runner.observe(self.db))
        self.assertFalse(self.db.execute("SELECT 1 FROM pilot WHERE held=1").fetchone())

    def test_selection_must_be_checked_after_rate_wait(self):
        guard, manifest, _ = self.selection()
        def limited(payload):
            self.calls.append(payload)
            return 'rate','',1
        def revoke(_):
            manifest.write_bytes(b'')
        report=runner.process(None,jobs(1),self.db,'trial',limited,wait=revoke,selection=guard)
        self.assertEqual(report['stop'],'selection_changed')
        self.assertEqual(len(self.calls),1)
        self.assertEqual(report['reserved_micro_usd'],runner.cost(15000))
        self.assertFalse(self.run_set(jobs(1),'continue')['complete'])

    def test_selection_content_checked_even_with_reused_metadata(self):
        guard, manifest, groups = self.selection()
        self.assertTrue(guard.current())
        with patch.object(runner.Selection,'stamp',return_value=(1,2,3,4,5)):
            for file in (groups,manifest):
                same = runner.Selection(manifest,groups)
                original=file.read_bytes()
                file.write_bytes(original.replace(b'G',b'H'))
                self.assertFalse(same.current())
                file.write_bytes(original)
                self.assertFalse(same.current())

    def test_selection_becomes_unreadable_without_revealing_a_path(self):
        guard, _, _ = self.selection()
        with patch.object(runner,'_regular',side_effect=OSError('private file name')):
            result=runner.process(None,jobs(5),self.db,'trial',self.send,selection=guard)
        self.assertEqual(result['stop'],'selection_changed')
        self.assertNotIn('private',str(result))
        self.assertFalse(self.calls)
        self.assertEqual(result['reserved_micro_usd'],0)

    def test_selection_revoked_during_final_inflight_request(self):
        guard, _, groups = self.selection()
        def returning(payload):
            groups.write_bytes(b'conv_id\n')
            return self.send(payload)
        report = runner.process(None,jobs(1),self.db,'trial',returning,selection=guard)
        self.assertEqual(report['stop'],'selection_changed')
        self.assertEqual(report['complete'],1)
        self.assertEqual(report['reserved_micro_usd'],runner.cost(15000))
        self.assertEqual(self.run_set(jobs(1),'continue')['stop'],'pilot_required')

    def test_edit_at_reservation_stops_new_dispatch(self):
        for when in ('first','concurrent','retry'):
            with self.subTest(when=when):
                db=sqlite3.connect(':memory:',isolation_level=None)
                self.addCleanup(db.close)
                runner.initialize(db)
                guard, manifest, _=self.selection()
                calls, bookings=[],[]
                real=runner.reserve
                def change(connection,job):
                    real(connection,job)
                    bookings.append(job)
                    if len(bookings)==(1 if when=='first' else 2):
                        manifest.write_bytes(b'updated')
                def sender(blob):
                    calls.append(blob)
                    return ('rate','',1) if when=='retry' else ('ok','合成文字',0)
                with patch.object(runner,'reserve',side_effect=change):
                    info=runner.process(None,jobs(2 if when=='concurrent' else 1),db,'trial',
                                        sender,workers=2,wait=lambda _:None,selection=guard)
                self.assertEqual(info['stop'],'selection_changed')
                expected=0 if when=='first' else 1
                self.assertLessEqual(len(calls),expected)
                if when=='retry':
                    self.assertEqual(len(calls),1)
                    self.assertEqual(set(runner.observe(db).values()),{'rate'})
                self.assertEqual(info['reserved_micro_usd'],len(calls)*runner.cost(15000))
                self.assertEqual(runner.ledger_totals(db)['attempts'],len(calls))
                self.assertEqual(runner.ledger_totals(db)['held_pilots'],int(bool(calls)))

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
            h.return_value.getresponse.return_value=reply(status=307)
            result=runner.transcribe(b'RIFF demo', 'test-only')
            self.assertEqual(result[0],'uncertain')
            self.assertEqual(h.call_count,1)
            self.assertEqual(h.call_args.args[0],'api.openai.com')
            self.assertEqual(h.return_value.request.call_args.args[:2],('POST','/v1/audio/transcriptions'))



class ReadOnlyStatus(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.location = self.folder/'voice.sqlite'
        self.marker = self.folder/'owner.lock'
        self.data = jobs(3)
        self.data[0]['refs'].append(('q', 'also-private'))
        self.cli = ['test','--mode','status']
        self.batch = self.cli + ['--root','dummy','--manifest','dummy.csv']

    def setup_ledger(self):
        self.marker.write_bytes(b'VOICE1')
        db=sqlite3.connect(self.location, isolation_level=None)
        runner.initialize(db)
        self.addCleanup(db.close)
        return db

    def command(self, argv, rc=0):
        with (patch.object(runner,'STATE',self.folder),patch('sys.argv',argv),
              patch.object(runner,'transcribe') as send,patch.object(runner,'locked_state') as writer,
              patch.object(runner,'plan',return_value=(self.data,{'rows':4})) as audio,
              patch('sys.stdout', new_callable=io.StringIO) as log):
            self.assertEqual(runner.main(),rc)
            writer.assert_not_called()
            send.assert_not_called()
            if argv==self.cli or rc==2:
                audio.assert_not_called()
            raw=log.getvalue()
            for item in ['dummy','合成','also-private',str(self.location),self.data[0]['sha256']]:
                self.assertNotIn(item, raw)
            return json.loads(raw)

    def test_no_state_is_not_a_new_budget(self):
        report=self.command(self.cli,3)
        self.assertEqual(report,{'stop':'ledger_unavailable'})
        self.assertEqual(list(self.folder.iterdir()),[])
        self.marker.write_bytes(b'VOICE1')
        self.command(self.cli,3)
        self.assertFalse(self.location.exists())
        self.location.write_bytes(b'not a ledger')
        self.command(self.batch,3)
        self.assertEqual(self.location.read_bytes(),b'not a ledger')

    def test_wal_snapshot_never_creates_side_files(self):
        connection=self.setup_ledger()
        self.assertEqual(connection.execute('PRAGMA journal_mode=WAL').fetchone(),('wal',))
        connection.close()
        before=list(self.folder.iterdir())
        self.command(self.cli,3)
        self.assertEqual(before,list(self.folder.iterdir()))

    def test_status_never_accepts_paid_or_incomplete_selectors(self):
        for tail in (['--send-approved-audio'],['--pilot-reviewed'],['--groups','g.csv'],
                     ['--root','root'],['--manifest','m.csv']):
            self.command(self.cli+tail,2)
        self.assertEqual(list(self.folder.iterdir()),[])

    def test_active_ledger_snapshot_does_not_read_transcripts(self):
        db=self.setup_ledger()
        runner.reserve(db,self.data[0])
        db.execute("UPDATE request SET state='done',transcript='合成内容'")
        runner.reserve(db,self.data[1])
        db.execute('INSERT INTO pilot(batch) VALUES (?)',(runner.batch_id(self.data),))
        db.execute('BEGIN IMMEDIATE')
        db.execute("UPDATE request SET state='done' WHERE state='uncertain'")
        before={p.name:p.read_bytes() for p in self.folder.iterdir()}
        full=self.command(self.cli)
        self.assertEqual(full['ledger']['complete'],1)
        self.assertEqual(full['ledger']['unconfirmed'],1)
        self.assertNotIn('batch',full)
        selected=self.command(self.batch)
        self.assertTrue(selected['batch']['registered'])
        self.assertEqual(selected['batch']['complete'],1)
        self.assertEqual(selected['batch']['complete_rows'],2)
        self.assertEqual(selected['batch']['check'],1)
        self.assertEqual(selected['batch']['pending'],1)
        self.assertEqual(selected['batch']['remaining_estimate_micro_usd'],runner.cost(15000))
        self.assertEqual(selected['ledger']['reserved_micro_usd'],2*runner.cost(15000))
        self.assertEqual({p.name:p.read_bytes() for p in self.folder.iterdir()},before)
        db.execute('ROLLBACK')
        # Verify the reporting SELECTs never ask SQLite for the transcript column.
        db.set_authorizer(lambda op,table,col,*rest: sqlite3.SQLITE_DENY if
                          op==sqlite3.SQLITE_READ and col=='transcript' else sqlite3.SQLITE_OK)
        self.assertEqual(runner.ledger_totals(db)['complete'],1)

    def test_retry_budget_and_held_other_pilot(self):
        db=self.setup_ledger()
        runner.reserve(db,self.data[0])
        db.execute("UPDATE request SET state='rate'")
        runner.reserve(db,self.data[0])
        db.execute("UPDATE request SET state='quota'")
        db.execute('INSERT INTO pilot(batch) VALUES (?)',(runner.batch_id(self.data[::-1]),))
        with patch.object(runner,'CAP',runner.cost(15000)*4):
            report=self.command(self.batch)
        self.assertEqual(report['ledger']['attempts'],2)
        self.assertEqual(report['ledger']['retryable'],1)
        self.assertEqual(report['ledger']['available_micro_usd'],2*runner.cost(15000))
        self.assertEqual(report['batch']['pending'],3)
        self.assertFalse(report['batch']['fits_estimate'])
        self.assertTrue(report['batch']['other_pilot_held'])
        self.assertFalse(report['batch']['registered'])

    def test_progress_launcher_never_relays_pay_arguments(self):
        script=Path(__file__).with_name('Progress.cmd').read_text(encoding='ascii')
        self.assertIn('--mode status --summary',script)
        self.assertNotIn('--send-approved-audio',script)
        self.assertNotIn('%*',script)
        self.setup_ledger()
        with (patch('sys.argv',self.cli+['--summary']),patch.object(runner,'STATE',self.folder),
              patch.object(runner,'plan') as scan,patch.object(runner,'transcribe') as api,
              patch('sys.stdout',new_callable=io.StringIO) as out):
            self.assertEqual(runner.main(),0)
            self.assertIn('已完成 0 段',out.getvalue())
            self.assertIn('预留',out.getvalue())
            self.assertNotIn('voice.sqlite',out.getvalue())
            scan.assert_not_called()
            api.assert_not_called()
        with (patch('sys.argv',['t','--mode','trial','--root','r','--manifest','j','--send-approved-audio','--summary']),
              patch.object(runner,'plan') as scan,patch.object(runner,'transcribe') as api,
              patch('sys.stdout',new_callable=io.StringIO)):
            self.assertEqual(runner.main(),2)
            scan.assert_not_called()
            api.assert_not_called()

    def test_human_summary_never_labels_reservation_as_charged(self):
        db=self.setup_ledger()
        runner.reserve(db,self.data[0])
        report=runner.status_report(self.folder,self.data)
        text=runner.progress_text(report)
        for piece in ('发送中或结果待核 1 段','尚待提交 2 段','0.001125','0.002250','以服务商账单为准'):
            self.assertIn(piece,text)
        self.assertNotIn('已扣费',text)
        self.assertNotIn(self.data[0]['sha256'],text)

    def test_observe_older_sender_read_only(self):
        db=self.setup_ledger()
        runner.reserve(db,self.data[0])
        argv=self.cli+['--summary','--speed']
        def settle(seconds):
            self.assertEqual(seconds,30)
            db.execute("UPDATE request SET state='done',transcript='合成内容'")
        with (patch('sys.argv',argv),patch.object(runner,'STATE',self.folder),
              patch.object(runner,'plan') as scan,patch.object(runner,'transcribe') as api,
              patch.object(runner,'locked_state') as writer,patch('sys.stdout',new_callable=io.StringIO) as output,
              patch.object(runner.time,'sleep',side_effect=settle),
              patch.object(runner.time,'monotonic',side_effect=[10.,42.])):
            self.assertEqual(runner.main(),0)
            text=output.getvalue()
            for part in ('已完成 0 段','32 秒','新增完成 1 段','1.9 段'):
                self.assertIn(part,text)
            for part in ('合成内容',self.data[0]['sha256'],str(self.location)):
                self.assertNotIn(part,text)
            for fn in (writer,scan,api):
                fn.assert_not_called()
            self.assertEqual(runner.status_report(self.folder)['ledger']['attempts'],1)

    def test_speed_excludes_paid_modes_and_audio(self):
        for args in [self.batch+['--summary'],self.cli,
                     ['test','--mode','trial','--root','x','--manifest','y','--send-approved-audio']]:
            self.assertEqual(self.command(args+['--speed'],2)['stop'],'speed_requires_summary_only')
        self.assertIn('--mode status --summary --speed',Path(__file__).with_name('Progress.cmd').read_text())

    def test_speed_no_change_and_bad_samples(self):
        self.setup_ledger()
        prior=runner.status_report(self.folder)['ledger']
        self.assertIn('不能判断',runner.speed_text(prior,prior,30))
        self.assertIn('待核',runner.speed_text(prior,dict(prior,unconfirmed=2),30))
        with self.assertRaises(ValueError):
            runner.speed_text(dict(prior,complete=2),prior,30)
        with self.assertRaises(ValueError):
            runner.speed_text(prior,prior,0)

    def test_speed_refuses_replaced_ledger(self):
        self.setup_ledger()
        with (patch('sys.argv',self.cli+['--summary','--speed']),patch.object(runner,'STATE',self.folder),
              patch.object(runner,'ledger_identity',side_effect=[(1,2),(1,3)]),
              patch.object(runner.time,'sleep'),patch('sys.stdout',new_callable=io.StringIO) as output):
            self.assertEqual(runner.main(),3)
            self.assertNotIn('每分钟',output.getvalue())

    def test_invalid_or_unexpected_state_not_echoed(self):
        db=self.setup_ledger()
        runner.reserve(db,self.data[0])
        db.execute("UPDATE request SET state='合成状态'")
        self.command(self.cli,3)
        db.execute("UPDATE request SET state='done', attempts=-1")
        self.command(self.cli,3)

    def test_inconsistent_budget_or_pilot_is_not_reported(self):
        db=self.setup_ledger()
        runner.reserve(db,self.data[0])
        for tries,amount in [(100,1),(1,901),(1,9075),(2,750),(0,750)]:
            db.execute('UPDATE request SET attempts=?,reserved=?',(tries,amount))
            self.command(self.cli,3)
        db.execute('UPDATE request SET attempts=1,reserved=900')
        with patch.object(runner,'CAP',800):
            self.command(self.cli,3)
        db.execute('INSERT INTO pilot(batch,held,passed) VALUES (?,2,3)',(runner.batch_id(self.data),))
        self.command(self.cli,3)
        db.execute('UPDATE pilot SET held=1,passed=1')
        db.execute('INSERT INTO pilot(batch) VALUES (?)',(runner.batch_id(self.data[::-1]),))
        self.command(self.cli,3)

    def test_corrupt_ledger_cannot_be_opened_for_writing(self):
        db=self.setup_ledger()
        runner.reserve(db,self.data[0])
        db.execute("UPDATE request SET attempts=4,reserved=1")
        db.close()
        with self.marker.open('r+b') as lock:
            with self.assertRaises(ValueError), runner.local_ledger(self.folder,lock):
                self.fail('corrupt ledger')

    def test_changed_manifest_is_not_eligible_for_export(self):
        db=self.setup_ledger()
        runner.reserve(db,self.data[0])
        db.execute("UPDATE request SET state='done',transcript='合成内容'")
        db.execute('INSERT INTO pilot(batch) VALUES (?)',(runner.batch_id(self.data),))
        self.data[0]['refs']=[('wrong', 'different')]
        result=self.command(self.batch)
        self.assertFalse(result['batch']['registered'])
        self.assertEqual(result['batch']['complete_rows'],0)



if __name__=='__main__':
    unittest.main()
