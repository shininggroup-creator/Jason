"""Opt-in loopback snapshot and separate browser decryption. No device evidence."""
from unittest.mock import patch
from pathlib import Path
import contextlib, io, secrets, shutil, time, threading, urllib.request
import serve
from playwright.sync_api import sync_playwright

assert '--open-browser --check-pc' in Path(__file__).with_name('Check-PC.cmd').read_text()
with patch.object(serve, 'pc_snapshot') as collect, contextlib.redirect_stderr(io.StringIO()):
    for flags in [['--check-pc'],['--open-browser','--cloud-preview','--check-pc']]:
        try:
            serve.main(flags)
            raise AssertionError('unexpected launch')
        except SystemExit as e:
            assert e.code==2
    collect.assert_not_called()
assert serve.free_band(None)==-1
with patch.object(serve.socket,'create_connection',side_effect=ConnectionRefusedError):
    assert serve.local_listener(11434)==0
with patch.object(serve.socket,'create_connection',side_effect=TimeoutError):
    assert serve.local_listener(18789)==-1
for gb,band in [(4,0),(5,1),(20,2)]:
    with patch.object(shutil,'disk_usage') as usage:
        usage.return_value.free=gb*2**30
        assert serve.free_band('.')==band
stamp=int(time.time())-1900
with patch.object(serve.time,'time',return_value=stamp),patch.object(serve,'free_band',side_effect=[0,2]),patch.object(serve,'local_listener',side_effect=[1,0]):
    report=serve.pc_snapshot()
assert report==f'{stamp},0,2,1,0'.encode()
with serve.LocalServer(('127.0.0.1',0),serve.Viewer) as server, sync_playwright() as pw:
    local='http://127.0.0.1:%d/'%server.server_port
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    try:
        assert b'data-health=' not in urllib.request.urlopen(local).read()
        server.pc_snapshot=report
        for route in [serve.DOWNLOAD,serve.PACKAGE,'mobile/','Secretary.html']:
            assert report not in urllib.request.urlopen(local+route).read()
        b=pw.chromium.launch(executable_path=shutil.which('chromium'))
        pc=b.new_page()
        phone=b.new_page(viewport={'width':320,'height':800},is_mobile=True)
        errors=[]
        for p in [pc,phone]:
            p.set_default_timeout(4500)
            p.on('pageerror',lambda err:errors.append(str(err)))
        pc.goto(local+'#jason/health')
        pc.wait_for_selector('.healthGrid')
        assert '不足 5 GiB' in pc.inner_text('#toolBody')
        key=secrets.token_hex(16)
        for label in ['导出交接口令','重复交接口令']:
            pc.get_by_label(label,exact=True).fill(key)
        with pc.expect_download() as save:
            pc.get_by_text('下载加密快照',exact=True).click()
        data=save.value.path().read_bytes()
        assert data.startswith(b'JWH1') and str(stamp).encode() not in data and len(data)<512
        phone.route('https://phone.test/',lambda r:r.fulfill(path=serve.APP,content_type='text/html'))
        phone.goto('https://phone.test/#jason/receive')
        phone.get_by_label('选择交接文件',exact=True).set_input_files(dict(name='pc.jwh',mimeType='application/octet-stream',buffer=data))
        phone.wait_for_selector('#toolBody strong:text("已选交接文件")')
        for secret in [secrets.token_hex(16),key]:
            phone.get_by_label('接收交接口令',exact=True).fill(secret)
            phone.get_by_text('解密查看快照',exact=True).click()
            if secret!=key:
                phone.wait_for_selector('#toolBody:has-text("请检查文件")')
                assert not phone.locator('.healthGrid').count()
        phone.wait_for_selector('.healthGrid')
        text=phone.inner_text('#toolBody')
        assert all(t in text for t in ['已超过 30 分钟','不足 5 GiB','至少 20 GiB','端口可连接','连接被拒绝']),text
        assert phone.evaluate("document.querySelector('#tool').scrollWidth<=document.querySelector('#tool').clientWidth")
        assert not errors,errors
        b.close()
    finally:
        server.shutdown()
        thread.join()
