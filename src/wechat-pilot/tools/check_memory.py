"""Check one bounded, pseudonymised WX1 exchange batch. Never print input."""
import datetime
import json
import re
import sys
from collections import Counter

FIELDS = set("schema msg_id chat_id chat_type sender_id direction time tz seq kind text source_id line".split())
KINDS = {"text", "voice", "image", "video", "file", "system", "other"}
TOKEN = re.compile(r"[a-zA-Z][a-zA-Z0-9_-]{0,79}")

def unique(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError
    return row

def valid(r):
    if not isinstance(r, dict) or set(r) != FIELDS or r['schema'] != 'wx1':
        return False
    if not all(isinstance(r[k], str) for k in FIELDS - {'seq', 'line'}):
        return False
    if not all(TOKEN.fullmatch(r[k]) for k in ('msg_id','chat_id','source_id','sender_id')):
        return False
    if not all(type(r[k]) is int and r[k] > 0 for k in ('seq','line')):
        return False
    if r['chat_type'] not in ('direct','group') or r['kind'] not in KINDS:
        return False
    if r['direction'] not in ('self','other','unknown'):
        return False
    if (r['sender_id']=='self') != (r['direction']=='self') or (r['sender_id']=='unknown') != (r['direction']=='unknown'):
        return False
    if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}',r['time']):
        return False
    datetime.datetime.strptime(r['time'],'%Y-%m-%dT%H:%M:%S')
    if not re.fullmatch(r'unknown|[+-](?:(?:0[0-9]|1[0-3]):[0-5][0-9]|14:00)',r['tz']):
        return False
    r['text'].encode('utf-8')
    return bool(r['text'].strip()) if r['kind']=='text' else r['text']==''

def check(stream):
    counts = Counter()
    ids, positions, chats, peers = set(), set(), {}, {}
    total = 0
    while True:
        raw = stream.readline(1048577)
        if not raw:
            break
        total += len(raw)
        if len(raw)>1048576 or total>32000000 or counts['rows']>=20000:
            counts['oversize'] += 1
            break
        counts['rows'] += 1
        try:
            row = json.loads(raw.decode('utf-8'),object_pairs_hook=unique)
            if not valid(row):
                raise ValueError
        except (ValueError, RecursionError, OverflowError):
            counts['invalid'] += 1
            continue
        chat, kind = row['chat_id'],row['kind']
        pos = (row['source_id'],row['seq'])
        if row['msg_id'] in ids or pos in positions:
            counts['duplicate'] += 1
            continue
        ids.add(row['msg_id'])
        positions.add(pos)
        if chats.setdefault(chat,row['chat_type']) != row['chat_type']:
            counts['conflict'] += 1
            continue
        if row['chat_type']=='direct' and row['direction']=='other' and peers.setdefault(chat,row['sender_id'])!=row['sender_id']:
            counts['conflict'] += 1
            continue
        counts[row['chat_type']] += 1
        counts[kind] += 1
        if row['tz']=='unknown':
            counts['unknown_tz'] += 1
        if row['direction']=='unknown':
            counts['unknown_sender'] += 1
    return counts

if __name__ == '__main__':
    if len(sys.argv)!=2:
        sys.exit('用法 python -I -B tools/check_memory.py batch.jsonl')
    try:
        with open(sys.argv[1],'rb') as f:
            c = check(f)
    except (OSError,ValueError):
        sys.exit('文件读取失败')
    print(json.dumps(dict(c),sort_keys=True))
    sys.exit(int(not c['rows'] or any(c[k] for k in ('invalid','oversize','duplicate','conflict'))))
