"""Opt-in local-only aggregate SQLite report and no data in HTML."""
import contextlib, io, shutil, sqlite3, tempfile, threading
from pathlib import Path
from unittest.mock import patch
import serve, json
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
    db.execute("INSERT INTO conv VALUES ('empty',0,0,0)")
    db.execute("INSERT INTO conv VALUES ('g1',1,1,1)")
    db.execute("INSERT INTO msg VALUES ('g1',1,'hidden_demo')")
    db.commit()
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
            p.fill('section input','跨批查记忆')
            p.press('section input','Enter')
            msg=json.loads(next(x for x in (Path(__file__).parent/'docs/03-memory.md').read_text(encoding='utf8').splitlines() if x.startswith('    {')))
            data=[msg,dict(msg,msg_id='m2',seq=2,kind='voice',text='')]
            p.get_by_label('选择多份记忆文件').set_input_files(dict(name='hidden_demo.jsonl',mimeType='application/json',buffer='\n'.join(map(json.dumps,data)).encode()))
            def click(label):
                p.get_by_role('button',name=label,exact=True).click()
            click('只核对全部文件数量')
            click('对照本机快照')
            p.get_by_text('群聊消息 · WX1 0 · 入库 1 · 差额 -1',exact=True).wait_for()
            short=p.get_by_label('对接摘要内容')
            assert '群聊消息 -1' in short.input_value() and '入库 1' not in short.input_value()
            p.get_by_label('核对数据库范围').select_option('direct')
            assert 'SQLite · 未对照' in short.input_value() and '群聊消息 -1' not in short.input_value()
            click('对照本机快照')
            p.get_by_text('所选范围汇总数量相符，未逐条比对',exact=True).wait_for()
            assert 'SQLite · 仅私聊 · 汇总相符 · 数据库内部核对未通过' in short.input_value()
            assert 'hidden_demo' not in short.input_value()
            with p.expect_download() as d:
                click('下载数量回执')
            report=d.value.path().read_text(encoding='utf-8-sig')
            assert '私聊非空会话 · WX1 1 · 入库 1 · 差额 0' in report
            assert '数据库内部核对未通过' in report and '群聊消息 · WX1' not in report and 'hidden_demo' not in report
            b.close()
    finally:
        server.shutdown()
