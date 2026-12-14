"""Opt-in local-only aggregate SQLite report and no data in HTML."""
import contextlib, io, shutil, sqlite3, tempfile, threading
from pathlib import Path
from unittest.mock import patch
import serve
from playwright.sync_api import sync_playwright

with patch.object(serve,'memory_counts') as audit, contextlib.redirect_stderr(io.StringIO()):
    try:
        serve.main(['--cloud-preview','--memory-counts','memory.sqlite'])
        raise AssertionError
    except SystemExit as e:
        assert e.code==2
    audit.assert_not_called()
with tempfile.TemporaryDirectory() as root, serve.LocalServer(('127.0.0.1',0),serve.Viewer) as server:
    file=Path(root)/'memory.sqlite'
    db=sqlite3.connect(file)
    db.executescript("""
        CREATE TABLE conv(conv_id TEXT PRIMARY KEY, declared INT,parsed INT,is_group INT);
        CREATE TABLE msg(conv_id TEXT,seq INT,text TEXT);
        INSERT INTO conv VALUES('hidden_demo',3,2,0);
        INSERT INTO msg VALUES('hidden_demo',1,'hidden_demo'),('hidden_demo',3,'hidden_demo');
    """)
    db.close()
    report=serve.memory_counts(file)
    assert b'hidden_demo' not in report
    threading.Thread(target=server.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            b=pw.chromium.launch(executable_path=shutil.which('chromium'))
            p=b.new_page()
            p.set_default_timeout(4000)
            url='http://127.0.0.1:'+str(server.server_port)
            assert p.request.post(url+'/memory-counts').status==404
            server.db_counts=report
            assert p.request.post(url+'/memory-counts').status==403
            assert p.request.get(url+'/memory-counts').status==404
            assert 'data-db-counts="enabled"' not in p.request.get(url+'/'+serve.DOWNLOAD).text()
            p.goto(url)
            p.wait_for_selector('#status:not(:empty)')
            p.fill('section input','数据库对账')
            p.press('section input','Enter')
            p.get_by_text('存在差异或空库，请核对来源').wait_for()
            text=p.locator('#toolBody').inner_text()
            assert '少 1 条' in text and '序号间隔 1 处' in text and 'hidden_demo' not in text
            b.close()
    finally:
        server.shutdown()
