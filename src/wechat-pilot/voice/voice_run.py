"""Local, opt-in audio transcription. The default action cannot send anything."""
import argparse
from concurrent.futures import ThreadPoolExecutor, wait as completed, FIRST_COMPLETED
from contextlib import contextmanager, closing
import csv
import hashlib
import http.client
import json
import os
from pathlib import Path
import secrets
import sqlite3
import ssl
import stat
import sys
import threading
import time
from voice_merge import safe_text, _publish

from voice_plan import plan, verified_bytes, _absolute, _regular, _read_only

CAP = 50_000_000  # millionths of a US dollar, across runs, including attempts.
STATE = Path(r'E:\WeChatSecretary\VoiceTranscribe')
PILOT = 20
MODEL = 'gpt-transcribe'


def cost(ms):
    # USD 0.0045/min. Reserve at least 10s per request and round up to seconds.
    return max(10, (ms + 999) // 1000) * 75


def multipart(audio):
    boundary = secrets.token_hex(24)
    form = ('--' + boundary + '\r\nContent-Disposition: form-data; name="model"\r\n\r\n' +
            MODEL + '\r\n--' + boundary +
            '\r\nContent-Disposition: form-data; name="file"; filename="voice.wav"\r\n'
            'Content-Type: audio/wav\r\n\r\n').encode('ascii')
    return form + audio + ('\r\n--' + boundary + '--\r\n').encode('ascii'), \
        'multipart/form-data; boundary=' + boundary


_worker = threading.local()
_IDLE_SECONDS = 15


class _Run:
    """Own the workers' transports and aggregate counters for one process() call."""
    def __init__(self):
        self.started = time.monotonic()
        self.clients = []
        self.lock = threading.Lock()
        self.totals = dict(connections_created=0, connections_reused=0, requests=0,
                           local_check_seconds=0., send_seconds=0., response_seconds=0.,
                           rate_limits=0, rate_wait_seconds=0., completed=0)

    def start_worker(self):
        client = _Client(self)
        with self.lock:
            self.clients.append(client)
        _worker.client = client

    def close(self):
        # The executor has joined its threads, even on interruption.
        for client in self.clients:
            client.close()
        self.clients.clear()

    def add(self, **values):
        with self.lock:
            for name, value in values.items():
                self.totals[name] += value

    @contextmanager
    def timed(self, field):
        start = time.monotonic()
        try:
            yield
        finally:
            self.add(**{field: time.monotonic() - start})

    def snapshot(self):
        with self.lock:
            stats = self.totals.copy()
        elapsed = time.monotonic() - self.started
        stats['elapsed_seconds'] = elapsed
        stats['completed_per_minute'] = stats['completed'] * 60 / elapsed if elapsed else 0.
        return {k: round(v, 3) if isinstance(v, float) else v for k, v in stats.items()}


def _read_response(res):
    # HTTPResponse.read(n) can return a truncated but valid JSON prefix without
    # raising. A partial 429 must never cause another chargeable request.
    limit = 262144 if res.status == 200 else 65536
    expected = res.length
    declared = res.getheader('Content-Length')
    if declared is not None and (not declared.strip().isdigit() or expected is None):
        raise ValueError('ambiguous response length')
    if res.getheader('Transfer-Encoding') is not None and not res.chunked:
        raise ValueError('unsupported response encoding')
    if expected is not None and expected > limit:
        raise ValueError('response too large')
    data = res.read(limit + 1)
    if len(data) > limit or (expected is not None and len(data) != expected):
        raise ValueError('invalid response size')
    if res.status == 429 and not res.isclosed():
        # EOF alone cannot distinguish a complete throttling reply from a
        # disconnect. Require a verified length or a complete chunked message.
        raise ValueError('unconfirmed throttling response')
    return data


def _decode_response(res, data):
    if res.status in (401, 403):
        return 'auth', '', 0
    if res.status in (400, 404, 413, 415, 422):
        return 'model', '', 0
    if res.status == 429:
        # Only retry an explicit throttling response, never a billing block.
        error = json.loads(data).get('error', {})
        if error.get('code') != 'rate_limit_exceeded':
            return 'quota', '', 0
        delay = res.getheader('retry-after', '10')
        return 'rate', '', max(2, int(delay) if delay.isdigit() else 10)
    if res.status != 200:
        return 'uncertain', '', 0
    return 'ok', json.loads(data).get('text'), 0


class _Client:
    """One thread, one verified TLS context, at most one live connection."""
    def __init__(self, run):
        self.run = run
        self.context = self.conn = None
        self.last_used = 0.

    def close(self):
        if self.conn is not None:
            conn, self.conn = self.conn, None
            try:
                conn.close()
            except OSError:
                pass

    def send(self, audio, token):
        body, content_type = multipart(audio)
        reusable = False
        try:
            with self.run.timed('send_seconds'):
                if self.conn is not None and (self.conn.sock is None or
                        time.monotonic() - self.last_used >= _IDLE_SECONDS):
                    self.close()
                if self.conn is None:
                    if self.context is None:
                        self.context = ssl.create_default_context()
                    self.conn = http.client.HTTPSConnection('api.openai.com', timeout=90,
                                                            context=self.context)
                    self.run.add(connections_created=1, requests=1)
                else:
                    self.run.add(connections_reused=1, requests=1)
                # Exactly one POST. A stale socket is an uncertain request,
                # never an invitation to retry with a new connection.
                self.conn.request('POST', '/v1/audio/transcriptions', body=body,
                                  headers={'Authorization': 'Bearer ' + token, 'Content-Type': content_type})
            with self.run.timed('response_seconds'):
                with closing(self.conn.getresponse()) as res:
                    data = _read_response(res)
                    keep_alive = not res.will_close and res.isclosed()
            result = _decode_response(res, data)
            reusable = keep_alive and result[0] == 'ok' and safe_text(result[1])
            self.last_used = time.monotonic()
            return result
        finally:
            if not reusable:
                self.close()


def transcribe(audio, token):
    """Fixed HTTPS destination. Standalone calls close their own transport."""
    client = getattr(_worker, 'client', None)
    if client is not None:
        return client.send(audio, token)
    with closing(_Client(_Run())) as client:
        return client.send(audio, token)


def initialize(db):
    db.executescript("""
      PRAGMA trusted_schema=OFF;
      PRAGMA synchronous=FULL;
      CREATE TABLE IF NOT EXISTS request(
          digest TEXT PRIMARY KEY, state TEXT NOT NULL, transcript TEXT NOT NULL DEFAULT '',
          reserved INTEGER NOT NULL CHECK(reserved>0), attempts INTEGER NOT NULL DEFAULT 1);
      CREATE TABLE IF NOT EXISTS pilot(batch TEXT PRIMARY KEY, passed INTEGER NOT NULL DEFAULT 0,
                                             held INTEGER NOT NULL DEFAULT 1);
      PRAGMA user_version=1;
    """)


def reserved(db):
    return db.execute('SELECT coalesce(sum(reserved),0) FROM request').fetchone()[0]


def observe(db):
    return dict(db.execute('SELECT digest,state FROM request'))


def measure(items, statuses, spent):
    pending = [j for j in items if j['sha256'] not in statuses or
               statuses[j['sha256']] in ('rate', 'auth', 'model', 'quota')]
    done = sum(statuses.get(j['sha256']) == 'done' for j in items)
    return dict(unique=len(items), complete=done, pending=len(pending),
                check=len(items) - done - len(pending), reserved_micro_usd=spent,
                remaining_estimate_micro_usd=sum(cost(j['ms']) for j in pending),
                cap_micro_usd=CAP)


def ledger_totals(db):
    """Read only state and counters. In-flight reservations may still settle."""
    stats = dict(complete=0, retryable=0, unconfirmed=0, review=0,
                 attempts=0, reserved_micro_usd=0, cap_micro_usd=CAP)
    groups = {'done':'complete','review':'review','uncertain':'unconfirmed',
              'rate':'retryable','model':'retryable','quota':'retryable','auth':'retryable'}
    rows = db.execute('SELECT state,reserved,attempts FROM request')
    for state, amount, tries in rows:
        if (state not in groups or type(tries) is not int or tries<1 or
                type(amount) is not int or amount%75 or not 750*tries <= amount <= 9000*tries):
            raise ValueError('ledger counters')
        stats[groups[state]]+=1
        stats['attempts']+=tries
        stats['reserved_micro_usd']+=amount
    spent = stats['reserved_micro_usd']
    if spent>CAP or db.execute("SELECT 1 FROM pilot WHERE held NOT IN (0,1) "
                              "OR passed NOT IN (0,1) LIMIT 1").fetchone():
        raise ValueError('invalid ledger state')
    stats['available_micro_usd']=CAP-spent
    stats['held_pilots']=db.execute('SELECT count(*) FROM pilot WHERE held=1').fetchone()[0]
    if stats['held_pilots']>1:
        raise ValueError('conflicting active batches')
    return stats


def status_report(path, items=None):
    """Read one committed SQLite snapshot without taking the sender's lock."""
    path = _absolute(path)
    # Check each ancestor before stepping into it. Do not open or create the
    # process lock. A running Windows writer locks its first byte exclusively.
    for parent in (*reversed(path.parents),path):
        info=parent.lstat()
        if (not stat.S_ISDIR(info.st_mode) or
                getattr(info,'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError('state directory')
    location = path/'voice.sqlite'
    marker=path/'owner.lock'
    if _regular(marker).st_size!=len(b'VOICE1') or _regular(location).st_size==0:
        raise ValueError('missing ledger')
    for sibling in path.iterdir():
        if sibling.name.casefold() in ('voice.sqlite-wal','voice.sqlite-shm'):
            raise ValueError('unexpected journal')
        if sibling.name.casefold()=='voice.sqlite-journal':
            _regular(sibling)
    # WAL databases can recreate side files even on a read-only connection.
    with _read_only(location) as stream:
        if stream.read(20)[:16]!=b'SQLite format 3\x00':
            raise ValueError('ledger header')
        stream.seek(18)
        if stream.read(2)!=b'\x01\x01':
            raise ValueError('unsupported journal mode')
    with closing(sqlite3.connect(location.as_uri()+'?mode=ro',uri=True,timeout=2,
                                 isolation_level=None)) as db:
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('PRAGMA query_only=ON')
        db.execute('PRAGMA temp_store=MEMORY')
        db.execute('BEGIN')
        if (db.execute('PRAGMA user_version').fetchone()!=(1,) or
                db.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name IN ('request','pilot')").fetchone()!=(2,)):
            raise ValueError('ledger schema')
        totals=ledger_totals(db)
        result={'ledger':totals}
        if items is None:
            return result
        known=observe(db)
        key=batch_id(items)
        entry=db.execute('SELECT passed,held FROM pilot WHERE batch=?',(key,)).fetchone()
        batch=measure(items,known,totals['reserved_micro_usd'])
        for name in ('cap_micro_usd','reserved_micro_usd'):
            batch.pop(name)
        batch.update(registered=bool(entry),
                     pilot_returned=bool(entry and entry[0]),
                     pilot_held=bool(entry and entry[1]),
                     other_pilot_held=totals['held_pilots']>int(bool(entry and entry[1])),
                     fits_estimate=batch['remaining_estimate_micro_usd']<=totals['available_micro_usd'],
                     complete_rows=sum(len(j['refs']) for j in items
                                       if entry and known.get(j['sha256'])=='done'))
        result['batch']=batch
        return result



def ledger_identity(path):
    root = _absolute(path)
    files = [_regular(root/name) for name in ('voice.sqlite', 'owner.lock')]
    if any(not item.st_ino for item in files):
        raise ValueError('ledger identity')
    return tuple((item.st_dev, item.st_ino) for item in files)


def speed_text(before, after, elapsed):
    # A reservation can be cancelled before dispatch. Compare only durable
    # completions, never infer successful uploads from attempts or cost.
    done = after['complete'] - before['complete']
    if elapsed <= 0 or done < 0:
        raise ValueError('cannot compare samples')
    prefix = f"同一账本最近 {elapsed:.0f} 秒，新增完成 {done} 段。"
    if done:
        return prefix + f"这段时间平均每分钟 {done * 60 / elapsed:.1f} 段。仅统计已完成的不同音频。"
    if after['unconfirmed']:
        return prefix + '仍有发送中或结果待核的录音，请核对原窗口，不要重复启动。'
    if after['retryable'] or after['held_pilots']:
        return prefix + '请检查原窗口是否提示限流、服务错误或等待首批复核。不要重复启动。'
    return prefix + '仅凭这段时间不能判断是否卡住。其他工具处理的语音不计入此账本。'


def progress_text(report, *, group_list=False):
    def usd(micro):
        return f'{micro//1_000_000}.{micro%1_000_000:06d}'
    ledger=report['ledger']
    lines=[
        '微信语音转写 · 本机进度',
        '同一账本的全部批次，按不同音频计算。',
        f"已完成 {ledger['complete']} 段，发送中或结果待核 {ledger['unconfirmed']} 段。",
        f"文字待核 {ledger['review']} 段，需排查后再提交 {ledger['retryable']} 段。",
        f"累计尝试 {ledger['attempts']} 次，试转或待复核的批次 {ledger['held_pilots']} 个。",
        f"累计预留 {usd(ledger['reserved_micro_usd'])} 美元，可用预算 {usd(ledger['available_micro_usd'])} 美元。",
        '失败或中断也会保留预留额，实际费用以服务商账单为准。'
    ]
    scan=report.get('scan',{})
    if scan and (group_list or scan.get('requested_groups')):
        lines.extend([
            '',
            f"已选 {scan['requested_groups']} 个群，按群编号核对。",
            f"{scan['ready_groups']} 个群有可用录音，{scan['unavailable_groups']} 个群暂无可用录音，"
            f"{scan['missing_groups']} 个群未在任务表中找到。",
            '可用录音只表示通过本次盘点，转写结果请看下方清单进度。'
        ])
        if scan['private_rows']:
            lines.append('清单还含可提交的私聊录音。请分开私聊与群聊任务表。')
    if 'batch' in report:
        batch=report['batch']
        lines.extend([
            '',
            f"本次清单共 {batch['unique']} 段不同音频。已完成 {batch['complete']} 段，"
            f"尚待提交 {batch['pending']} 段，待核 {batch['check']} 段。",
            f"按每段再提交一次预估，还需 {usd(batch['remaining_estimate_micro_usd'])} 美元。"
        ])
        if not batch['fits_estimate']:
            lines.append('按当前预算不能一次处理完，不要重置账本。')
        if not batch['registered']:
            lines.append('此清单尚未按当前顺序登记。相同音频已完成不代表可以直接导出。')
        else:
            lines.append(f"本批已完成的音频对应 {batch['complete_rows']} 条消息，尚需合并核对。")
        if batch['other_pilot_held']:
            lines.append('另有正在试转或待复核的批次，请先核对原批次。')
        elif batch['pilot_held']:
            lines.append('首批已返回，需在本机核对质量。' if batch['pilot_returned']
                         else '首批结果未齐，请检查正在执行的任务和待核项。')
    return '\n'.join(lines)



def batch_id(items):
    proof = hashlib.sha256()
    for job in items:
        proof.update(json.dumps([job['sha256'], job['refs']], separators=(',',':')).encode())
        proof.update(b'\n')
    return proof.hexdigest()


def export_rows(db, items, handle):
    if not db.execute("SELECT 1 FROM pilot WHERE batch=?", (batch_id(items),)).fetchone():
        raise ValueError('manifest changed')
    writer = csv.writer(handle)
    writer.writerow(['conv_id', 'msg_id', 'transcript'])
    total = 0
    for job in items:
        row = db.execute("SELECT transcript FROM request WHERE digest=? AND state='done'",
                         (job['sha256'],)).fetchone()
        if row and safe_text(row[0]):
            for conv, msg in job['refs']:
                writer.writerow([conv, msg, row[0]])
                total += 1
    return total


def reserve(db, job):
    # Single writer under a process lock. In-flight items stay uncertain after a crash.
    db.execute("""INSERT INTO request(digest,state,reserved) VALUES(?,'uncertain',?)
        ON CONFLICT(digest) DO UPDATE SET state='uncertain', attempts=attempts+1,
        reserved=reserved+excluded.reserved WHERE state IN ('auth','model','quota','rate')""",
               (job['sha256'], cost(job['ms'])))
    if db.execute('SELECT changes()').fetchone() != (1,):
        raise ValueError('duplicate')


def close_pilot(db, items):
    if not items:
        return False
    return db.execute("UPDATE pilot SET held=0 WHERE held=1 AND batch=?",
                      (batch_id(items),)).rowcount==1


class Selection:
    """Freeze the paid run's source files in memory only. Never adopt edits."""

    def __init__(self, manifest, groups):
        self.paths = tuple(_absolute(p) for p in (manifest,groups) if p is not None)
        self.baseline = self.snapshot()
        self.stopped = False

    @staticmethod
    def stamp(info):
        return info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns

    def snapshot(self):
        before = tuple(self.stamp(_regular(p)) for p in self.paths)
        digests = []
        for path, expected in zip(self.paths,before):
            with _read_only(path) as stream:
                if self.stamp(os.fstat(stream.fileno())) != expected:
                    raise ValueError('selection changed')
                digest = hashlib.sha256()
                while block := stream.read(262144):
                    digest.update(block)
                if self.stamp(os.fstat(stream.fileno())) != expected:
                    raise ValueError('selection changed')
                digests.append(digest.digest())
        if before != tuple(self.stamp(_regular(p)) for p in self.paths):
            raise ValueError('selection changed')
        return before,tuple(digests)

    def current(self, *, metadata_only=False):
        if self.stopped:
            return False
        try:
            if metadata_only:
                valid = tuple(self.stamp(_regular(p)) for p in self.paths) == self.baseline[0]
            else:
                valid = self.snapshot() == self.baseline
        except (OSError,ValueError):
            valid = False
        # A concurrent successful read must never clear a prior rejection.
        if not valid:
            self.stopped = True
        return not self.stopped


def process(root, items, db, mode, send, workers=4, wait=time.sleep, progress=lambda x: None,
            *, selection=None):
    if mode not in ('trial','continue') or not 1 <= workers <= 8:
        raise ValueError('mode')
    run = _Run()
    statuses = observe(db)
    spent = reserved(db)
    def result(reason):
        return dict(measure(items, statuses, spent), stop=reason, performance=run.snapshot())
    if selection is not None and not selection.current():
        return result('selection_changed')
    # A changed message-to-file association or selected group requires a new pilot check.
    batch = batch_id(items)
    trial = items[:PILOT]
    if not items:
        return result('empty')
    if mode == 'continue' and (not db.execute('SELECT 1 FROM pilot WHERE passed=1 AND batch=?',(batch,)).fetchone()
                               or any(statuses.get(j['sha256'])!='done' for j in trial)):
        return result('pilot_required')
    if db.execute("SELECT 1 FROM pilot WHERE held=1 AND batch<>?", (batch,)).fetchone():
        return result('pilot_held')
    previous_hold = db.execute("SELECT held FROM pilot WHERE batch=?",(batch,)).fetchone()
    cancelled = object()
    dispatched = False
    def guarded_send(payload):
        # The scheduler may wait for SQLite or a worker. No HTTP operation
        # has been entered when this private sentinel is returned.
        if selection is not None:
            with run.timed('local_check_seconds'):
                if not selection.current():
                    return cancelled
        return send(payload)
    selected = trial if mode=='trial' else items
    queue = [j for j in selected if statuses.get(j['sha256']) in (None,'auth','rate','model','quota')]
    queue.reverse()
    def enter_batch():
        if mode=='trial':
            db.execute("INSERT INTO pilot(batch) VALUES (?) "
                       "ON CONFLICT(batch) DO UPDATE SET held=1 WHERE passed=0", (batch,))
        else:
            db.execute("UPDATE pilot SET held=0 WHERE batch=?", (batch,))
    # Delay a new hold until there is a verified request. An unchanged
    # batch served entirely from the ledger still needs its export record.
    entered = not queue
    if entered:
        enter_batch()
    inflight = {}
    retries = {}
    stop = ''
    pause = 0
    last = time.monotonic()
    with closing(run), ThreadPoolExecutor(max_workers=workers, initializer=run.start_worker) as pool:
        while inflight or (queue and not stop):
            if not stop and selection is not None and not selection.current(metadata_only=True):
                stop = 'selection_changed'
            if not stop and pause and not inflight:
                with run.timed('rate_wait_seconds'):
                    wait(pause)
                pause = 0
            while queue and not stop and not pause and len(inflight) < workers:
                if selection is not None and not selection.current(metadata_only=True):
                    stop = 'selection_changed'
                    break
                job = queue.pop()
                digest = job['sha256']
                fee = cost(job['ms'])
                if spent + fee > CAP:
                    stop = 'budget'
                    break
                try:
                    with run.timed('local_check_seconds'):
                        payload = verified_bytes(root,job)
                except (ValueError,OSError):
                    stop = 'changed'
                    break
                # Recheck both files, including their contents, after reading
                # the WAV and on every retry. Already dispatched work settles
                # normally so its charge and status are never lost.
                if selection is not None and not selection.current(metadata_only=True):
                    stop = 'selection_changed'
                    break
                if not entered:
                    enter_batch()
                    entered = True
                reserve(db,job)
                spent += fee
                prior = statuses.get(digest)
                statuses[digest] = 'uncertain'
                inflight[pool.submit(guarded_send,payload)] = job,prior
            if not inflight:
                break
            for task in completed(inflight,return_when=FIRST_COMPLETED)[0]:
                job,prior = inflight.pop(task)
                digest = job['sha256']
                try:
                    response = task.result()
                    if response is not cancelled:
                        state, text, delay = response
                except Exception:
                    response = None
                    state, text, delay = 'uncertain', '', 0
                if response is cancelled:
                    # Undo only this worker's unsent reservation. A failed
                    # request or a crash never reaches this branch.
                    fee = cost(job['ms'])
                    if prior is None:
                        # A brand-new placeholder owned by this invocation,
                        # never a pre-existing ledger entry or attempted request.
                        changed = db.execute("""DELETE FROM request WHERE digest=? AND
                            state='uncertain' AND attempts=1 AND transcript='' AND reserved=?""",
                            (digest,fee))
                    else:
                        changed = db.execute("""UPDATE request SET state=?,attempts=attempts-1,
                            reserved=reserved-? WHERE digest=? AND state='uncertain' AND transcript=''
                            AND attempts>1 AND reserved>?""",(prior,fee,digest,fee))
                    if changed.rowcount!=1:
                        raise ValueError('reservation mismatch')
                    if prior is None:
                        statuses.pop(digest)
                    else:
                        statuses[digest] = prior
                    spent -= fee
                    stop = 'selection_changed'
                    continue
                dispatched = True
                if state == 'ok':
                    state = 'done' if safe_text(text) else 'review'
                elif state not in ('auth','quota','rate','model'):
                    state = 'uncertain'
                db.execute("UPDATE request SET state=?,transcript=? WHERE digest=?",
                           (state,text.strip() if state=='done' else '',digest))
                statuses[digest] = state
                if state == 'done':
                    run.add(completed=1)
                elif state == 'rate':
                    run.add(rate_limits=1)
                if state == 'rate' and retries.get(digest,0) < 2 and delay <= 90:
                    retries[digest] = retries.get(digest,0)+1
                    pause = max(pause, delay, 2**retries[digest])
                    queue.append(job)
                elif state!='done' and not (state=='review' and mode=='continue'):
                    stop = stop or state
            if time.monotonic()-last>10:
                progress(result('working'))
                last=time.monotonic()
    if selection is not None and not selection.current():
        stop = 'selection_changed'
    if stop=='selection_changed' and entered and not dispatched:
        if previous_hold:
            db.execute("UPDATE pilot SET held=? WHERE batch=?",(previous_hold[0],batch))
        else:
            db.execute("DELETE FROM pilot WHERE batch=? AND held=1 AND passed=0",(batch,))
    if not stop and mode=='trial':
        if all(statuses.get(j['sha256'])=='done' for j in trial):
            db.execute('UPDATE pilot SET passed=1 WHERE batch=?',(batch,))
            stop='review_pilot'
        else:
            stop='review'
    return result(stop or ('check' if result('')['check'] else 'finished'))


@contextmanager
def locked_state(path, *, existing=False):
    # All copies of this tool on the PC use the same ledger and advisory lock.
    if os.name != 'nt':
        raise ValueError('Windows required')
    import msvcrt
    if __import__('ctypes').windll.kernel32.GetDriveTypeW(str(path.anchor)) != 3:
        raise ValueError('fixed drive required')
    for folder in [*reversed(path.parents), path]:
        if not existing and folder != Path(path.anchor):
            folder.mkdir(exist_ok=True)
        if folder.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError('state path link')
    for item in path.iterdir():
        if (item.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT or
                item.stat().st_nlink!=1 or not item.is_file()):
            raise ValueError('state link')
    mutex = path/'owner.lock'
    if existing and (not mutex.is_file() or not (path/'voice.sqlite').is_file() or
                     not mutex.stat().st_size or not (path/'voice.sqlite').stat().st_size):
        raise ValueError('missing ledger')
    if not mutex.exists() and any(path.iterdir()):
        raise ValueError('ledger unavailable')
    with mutex.open('r+b' if existing else 'a+b') as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        try:
            with local_ledger(path, lock) as db:
                yield db
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)


@contextmanager
def local_ledger(path, lock):
    location = path/'voice.sqlite'
    lock.seek(0)
    known = lock.read()
    if not known and not location.exists() and len(list(path.iterdir()))==1:
        with closing(sqlite3.connect(location, isolation_level=None)) as first:
            initialize(first)
        lock.write(b'VOICE1')
        lock.flush()
        os.fsync(lock.fileno())
    elif known != b'VOICE1' or not location.is_file() or location.stat().st_size==0:
        raise ValueError('missing ledger')
    with closing(sqlite3.connect(location.as_uri()+'?mode=rw', uri=True, isolation_level=None)) as db:
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('PRAGMA synchronous=FULL')
        if (db.execute('PRAGMA user_version').fetchone()!=(1,) or
                db.execute('PRAGMA quick_check').fetchone()!=('ok',) or
                db.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name IN ('request','pilot')").fetchone()!=(2,)):
            raise ValueError('bad ledger')
        ledger_totals(db)
        yield db


def write_results(db, items, target):
    partial = target.with_suffix('.csv.partial')
    with partial.open('x',encoding='utf-8-sig',newline='') as dest:
        count = export_rows(db,items,dest)
        dest.flush()
        os.fsync(dest.fileno())
    _publish(partial,target)
    return count


def announce(stats):
    print(json.dumps(stats,ensure_ascii=True),flush=True)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError('invalid input')


def main():
    parser = Parser(allow_abbrev=False,description='Local preflight by default. See README.md before enabling a paid request.')
    parser.add_argument('--root',type=Path)
    parser.add_argument('--manifest',type=Path)
    parser.add_argument('--groups',type=Path)
    parser.add_argument('--mode',choices=['check','status','trial','continue','export','close-pilot'],default='check')
    parser.add_argument('--workers',type=int,choices=range(1,9),default=4)
    parser.add_argument('--send-approved-audio',action='store_true')
    parser.add_argument('--pilot-reviewed',action='store_true')
    parser.add_argument('--summary',action='store_true',help='Chinese read-only status, never used with paid modes')
    parser.add_argument('--speed',action='store_true',help='Compare two read-only ledger snapshots 30 seconds apart')
    # argparse normally uses the last value. Never turn a status query
    # into a submission or change a selected manifest by repeating an option.
    switches=[arg.partition('=')[0] for arg in sys.argv[1:] if arg.startswith('--')]
    if len(switches)!=len(set(switches)):
        raise ValueError('repeated option')
    opt = parser.parse_args()
    if opt.speed and (not opt.summary or opt.mode!='status' or opt.root or opt.manifest or opt.groups):
        announce({'stop':'speed_requires_summary_only'})
        return 2
    if opt.summary and opt.mode!='status':
        announce({'stop':'summary_requires_status'})
        return 2
    paid = opt.mode in ('trial','continue')
    if paid!=opt.send_approved_audio or opt.pilot_reviewed!=(opt.mode in ('continue','close-pilot')):
        announce({'stop':'explicit_confirmation_required'})
        return 2
    if not (opt.root and opt.manifest) and not (
            opt.mode=='status' and not (opt.root or opt.manifest or opt.groups)):
        announce({'stop':'incomplete_inputs'})
        return 2
    if opt.mode=='status':
        try:
            items = counts = None
            if opt.manifest:
                items,counts=plan(opt.root,opt.manifest,opt.groups)
            if opt.speed:
                identity=ledger_identity(STATE)
            report=status_report(STATE,items)
            if counts is not None:
                report['scan']=counts
            if opt.summary:
                print(progress_text(report, group_list=opt.groups is not None),flush=True)
                if opt.speed:
                    start=time.monotonic()
                    print('\n接下来观察 30 秒，只读本工具的账本。可随时关闭这个进度窗口。',flush=True)
                    time.sleep(30)
                    after=status_report(STATE)['ledger']
                    if identity!=ledger_identity(STATE):
                        raise ValueError('ledger changed')
                    print(speed_text(report['ledger'],after,time.monotonic()-start),flush=True)
            else:
                announce(report)
            return 0
        except (OSError,ValueError,sqlite3.Error):
            if opt.summary:
                print('无法读取本机进度。请核实清单、本机固定盘以及账本是否已创建或正忙。请勿重复启动付费任务。')
            else:
                announce({'stop':'ledger_unavailable'})
            return 3
    selection = Selection(opt.manifest,opt.groups) if paid else None
    try:
        items, counts = plan(opt.root,opt.manifest,opt.groups)
    except (OSError,ValueError):
        if selection is None or selection.current():
            raise
        announce({'stop':'selection_changed'})
        return 3
    if selection is not None and not selection.current():
        announce({'stop':'selection_changed'})
        return 3
    gross = sum(cost(j['ms']) for j in items)
    announce({'scan':counts,'initial_estimate_micro_usd':gross,
              'initial_estimate_usd':round(gross / 1_000_000, 6),
              'cap_micro_usd':CAP})
    if not items:
        announce({'stop':'empty'})
        return 3
    # A group picker must not also activate unrelated approved private
    # rows. Keep earlier mixed ledgers readable, but never submit from them.
    if opt.groups is not None and counts['private_rows'] and (paid or opt.mode=='check'):
        announce({'stop':'separate_group_manifest'})
        return 3
    if opt.mode=='check':
        return 0
    with locked_state(STATE, existing=opt.mode!='trial') as db:
        if opt.mode=='close-pilot':
            if not close_pilot(db,items):
                announce({'stop':'pilot_mismatch'})
                return 3
            announce({'stop':'pilot_closed'})
            return 0
        if opt.mode=='export':
            name='transcripts-'+time.strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)+'.csv'
            if not db.execute("SELECT 1 FROM pilot WHERE batch=?", (batch_id(items),)).fetchone():
                announce({'stop':'manifest_changed'})
                return 3
            announce({'exported_rows':write_results(db, items, STATE/name),'file':name})
            return 0
        key = os.environ.get('OPENAI_API_KEY','')
        if not key or not key.isascii() or any(c.isspace() for c in key):
            announce({'stop':'api_configuration'})
            return 2
        result = process(opt.root,items,db,opt.mode,lambda data:transcribe(data,key),
                         workers=opt.workers,progress=announce,selection=selection)
        announce(result)
        return 0 if result['stop'] in ('review_pilot','finished') else 3


if __name__=='__main__':
    try:
        raise SystemExit(main())
    except (Exception,KeyboardInterrupt):
        announce({'stop':'check_files_state_or_lock'})
        raise SystemExit(2) from None
