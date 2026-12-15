"""Read-only database inspection never publishes arbitrary names or values."""
import json
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

script=Path(__file__).resolve().parent/'tools/memory_schema.py'
def run(path,success):
    result=subprocess.run([sys.executable,'-I','-B',script,path],capture_output=True)
    assert (result.returncode==0)==success
    assert b'hidden_demo' not in result.stdout+result.stderr
    if success:
        return json.loads(result.stdout)

if sqlite3.sqlite_version_info < (3,37,0):
    print('SQLite version below 3.37, skipped')
    sys.exit()
with tempfile.TemporaryDirectory(prefix='hidden_demo #') as root:
    file=Path(root)/'memory.sqlite'
    run(file,False)
    assert not file.exists()
    db=sqlite3.connect(file)
    db.executescript("""
    CREATE TABLE conv(chat_id TEXT PRIMARY KEY,hidden_demo TEXT);
    CREATE TABLE msg(msg_id TEXT UNIQUE, chat_id TEXT, source_id TEXT, seq INTEGER,
      body TEXT DEFAULT 'hidden_demo', hidden_demo TEXT, UNIQUE(source_id,seq));
    CREATE INDEX hidden_demo_idx ON msg(chat_id,seq) WHERE seq>0;
    INSERT INTO msg(body) VALUES('hidden_demo');
    """)
    db.close()
    before=file.read_bytes()
    report=run(file,True)
    assert 'text' in report['msg_names_to_map'] and 'seq' not in report['msg_names_to_map']
    assert any(i['unique'] and i['fields']==['source_id','seq'] for i in report['msg']['indexes'])
    assert any(i['partial'] for i in report['msg']['indexes'])
    assert file.read_bytes()==before and list(Path(root).iterdir())==[file]
    Path(str(file)+'-wal').touch()
    run(file,False)
    other=Path(root)/'hidden_demo'
    other.mkdir()
    db=sqlite3.connect(other/file.name)
    db.executescript("CREATE TABLE conv(id INT); CREATE VIEW msg AS SELECT id FROM conv;")
    db.close()
    run(other/file.name,False)
print('PASS schema privacy, indexes, no mutations, transaction guard')
