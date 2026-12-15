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
import time
from voice_merge import safe_text, _publish

from voice_plan import plan, verified_bytes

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


def transcribe(audio, token):
    """Fixed HTTPS destination. No SDK retries, redirects or filenames from disk."""
    body, content_type = multipart(audio)
    with closing(http.client.HTTPSConnection('api.openai.com', timeout=90,
                                              context=ssl.create_default_context())) as conn:
        conn.request('POST', '/v1/audio/transcriptions', body=body,
                     headers={'Authorization': 'Bearer ' + token, 'Content-Type': content_type})
        res = conn.getresponse()
        if res.status in (401, 403):
            return 'auth', '', 0
        if res.status in (400, 404, 413, 415, 422):
            return 'model', '', 0
        if res.status == 429:
            # Only retry an explicit throttling response, never a billing block.
            error = json.loads(res.read(65536)).get('error', {})
            if error.get('code') != 'rate_limit_exceeded':
                return 'quota', '', 0
            delay = res.getheader('retry-after', '10')
            return 'rate', '', max(2, int(delay) if delay.isdigit() else 10)
        if res.status != 200:
            return 'uncertain', '', 0
        result = json.loads(res.read(262144))
        return 'ok', result.get('text'), 0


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


def process(root, items, db, mode, send, workers=4, wait=time.sleep, progress=lambda x: None):
    if mode not in ('trial','continue') or not 1 <= workers <= 8:
        raise ValueError('mode')
    statuses = observe(db)
    spent = reserved(db)
    def result(reason):
        return dict(measure(items, statuses, spent), stop=reason)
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
    if mode=='trial':
        db.execute("INSERT OR IGNORE INTO pilot(batch) VALUES (?)", (batch,))
    else:
        db.execute("UPDATE pilot SET held=0 WHERE batch=?", (batch,))
    selected = trial if mode=='trial' else items
    queue = [j for j in selected if statuses.get(j['sha256']) in (None,'auth','rate','model','quota')]
    queue.reverse()
    inflight = {}
    retries = {}
    stop = ''
    pause = 0
    last = time.monotonic()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while inflight or (queue and not stop):
            if not stop and pause and not inflight:
                wait(pause)
                pause = 0
            while queue and not stop and not pause and len(inflight) < workers:
                job = queue.pop()
                digest = job['sha256']
                fee = cost(job['ms'])
                if spent + fee > CAP:
                    stop = 'budget'
                    break
                try:
                    payload = verified_bytes(root,job)
                except (ValueError,OSError):
                    stop = 'changed'
                    break
                reserve(db,job)
                spent += fee
                statuses[digest] = 'uncertain'
                inflight[pool.submit(send,payload)] = job
            if not inflight:
                break
            for task in completed(inflight,return_when=FIRST_COMPLETED)[0]:
                job = inflight.pop(task)
                digest = job['sha256']
                try:
                    state, text, delay = task.result()
                except Exception:
                    state, text, delay = 'uncertain', '', 0
                if state == 'ok':
                    state = 'done' if safe_text(text) else 'review'
                elif state not in ('auth','quota','rate','model'):
                    state = 'uncertain'
                db.execute("UPDATE request SET state=?,transcript=? WHERE digest=?",
                           (state,text.strip() if state=='done' else '',digest))
                statuses[digest] = state
                if state == 'rate' and retries.get(digest,0) < 2 and delay <= 90:
                    retries[digest] = retries.get(digest,0)+1
                    pause = max(pause, delay, 2**retries[digest])
                    queue.append(job)
                elif state!='done' and not (state=='review' and mode=='continue'):
                    stop = stop or state
            if time.monotonic()-last>10:
                progress(result('working'))
                last=time.monotonic()
    if not stop and mode=='trial':
        if all(statuses.get(j['sha256'])=='done' for j in trial):
            db.execute('UPDATE pilot SET passed=1 WHERE batch=?',(batch,))
            stop='review_pilot'
        else:
            stop='review'
    return result(stop or ('check' if result('')['check'] else 'finished'))


@contextmanager
def locked_state(path):
    # All copies of this tool on the PC use the same ledger and advisory lock.
    if os.name != 'nt':
        raise ValueError('Windows required')
    import msvcrt
    if __import__('ctypes').windll.kernel32.GetDriveTypeW(str(path.anchor)) != 3:
        raise ValueError('fixed drive required')
    for folder in [*reversed(path.parents), path]:
        if folder != Path(path.anchor):
            folder.mkdir(exist_ok=True)
        if folder.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError('state path link')
    for item in path.iterdir():
        if (item.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT or
                item.stat().st_nlink!=1 or not item.is_file()):
            raise ValueError('state link')
    mutex = path/'owner.lock'
    if not mutex.exists() and any(path.iterdir()):
        raise ValueError('ledger unavailable')
    with mutex.open('a+b') as lock:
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
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--manifest',type=Path,required=True)
    parser.add_argument('--groups',type=Path)
    parser.add_argument('--mode',choices=['check','trial','continue','export','close-pilot'],default='check')
    parser.add_argument('--workers',type=int,choices=range(1,9),default=4)
    parser.add_argument('--send-approved-audio',action='store_true')
    parser.add_argument('--pilot-reviewed',action='store_true')
    opt = parser.parse_args()
    paid = opt.mode in ('trial','continue')
    if paid!=opt.send_approved_audio or opt.pilot_reviewed!=(opt.mode in ('continue','close-pilot')):
        announce({'stop':'explicit_confirmation_required'})
        return 2
    if opt.mode=='close-pilot':
        # Deliberate local review to retire an incomplete pilot. Never sends audio.
        with locked_state(STATE) as db:
            db.execute("UPDATE pilot SET held=0 WHERE held=1")
            announce({'stop':'pilot_closed'})
        return 0
    items, counts = plan(opt.root,opt.manifest,opt.groups)
    gross = sum(cost(j['ms']) for j in items)
    announce({'scan':counts,'initial_estimate_micro_usd':gross,
              'initial_estimate_usd':round(gross / 1_000_000, 6),
              'cap_micro_usd':CAP})
    if not items:
        announce({'stop':'empty'})
        return 3
    if opt.mode=='check':
        return 0
    with locked_state(STATE) as db:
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
                         workers=opt.workers,progress=announce)
        announce(result)
        return 0 if result['stop'] in ('review_pilot','finished') else 3


if __name__=='__main__':
    try:
        raise SystemExit(main())
    except (Exception,KeyboardInterrupt):
        announce({'stop':'check_files_state_or_lock'})
        raise SystemExit(2) from None
