"""Check first parser schema: equal overall totals can conceal opposing discrepancies."""
import sys
import subprocess
import tempfile
from pathlib import Path
import sqlite3
import json

if sqlite3.sqlite_version_info < (3,37,0):
    sys.exit()
script=Path(__file__).resolve().parent/'tools/memory_schema.py'
with tempfile.TemporaryDirectory() as root:
    file=Path(root)/'memory.sqlite'
    def check(sql,expected):
        db=sqlite3.connect(file)
        db.executescript(sql)
        db.close()
        before=file.read_bytes()
        p=subprocess.run([sys.executable,'-I','-B',script,'--counts',file],capture_output=True)
        assert p.returncode==expected,p.stderr
        assert b'demo_private' not in p.stdout+p.stderr and before==file.read_bytes()
        if expected!=1:
            return json.loads(p.stdout)
    r=check("""
    CREATE TABLE conv(conv_id TEXT PRIMARY KEY, name TEXT, file TEXT, declared INT, parsed INT, first_ts TEXT, last_ts TEXT, is_group INT);
    CREATE TABLE msg(conv_id TEXT, seq INT, speaker TEXT, is_me INT, ts TEXT, kind TEXT, text TEXT);
    CREATE INDEX i1 ON msg(conv_id,seq);
    INSERT INTO conv(conv_id,declared,parsed,is_group) VALUES ('demo_private',2,2,0),('b',1,1,0),('c',0,0,1);
    INSERT INTO msg(conv_id,seq,text) VALUES ('demo_private',1,'demo_private'),('b',1,''),('b',2,'');
    """,2)
    assert r['direct']['shortfall']==r['direct']['excess']==1 and r['direct']['declared_mismatch']==2
    assert r['direct']['stored']==r['direct']['declared']==3
    assert check("UPDATE msg SET conv_id='demo_private' WHERE seq=2;",0)['counts_match']
    r=check("INSERT INTO msg(conv_id,seq) VALUES ('b',1),('b',4),('d',1),('c',0);",2)
    assert all(r[k]==1 for k in ['orphan_rows','duplicate_seq_rows','invalid_seq','sequence_gaps'])
    check('ALTER TABLE msg ADD COLUMN source_id TEXT;',1)
print('PASS SQLite grouped counts, gaps, orphans, schema version guard')
