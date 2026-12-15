"""Exercise a standalone, local-only start page without registering anything on Windows."""
import contextlib
import io
import threading
from unittest.mock import patch
from pathlib import Path
import urllib.request
import urllib.error
import serve
from playwright.sync_api import sync_playwright
import shutil

def check():
    cmd=Path('Welcome.cmd').read_text()
    assert '--open-browser --welcome' in cmd
    # The optional login entry must not fall through into the working page.
    common,missing=cmd.split('\n:fallback\n')
    start,offline=Path('Start.cmd').read_text().split('\n:fallback\n')
    assert common.replace(' --welcome','')==start
    assert missing.splitlines()==[
        'echo Python unavailable. Open Secretary.html directly for offline use.',
        'pause','exit /b 1']
    assert offline.splitlines()==[
        'if not exist "%ROOT%Secretary.html" goto missing',
        'start "" "%ROOT%Secretary.html"','exit /b %errorlevel%']
    for arg in ['--wechat','--receive','--check-pc','--pdf','--ocr','--cloud-preview',None]:
        with contextlib.redirect_stderr(io.StringIO()):
            try:
                serve.main(['--welcome']+(['--open-browser',arg] if arg else []))
                raise AssertionError('incompatible launch accepted')
            except SystemExit as error:
                assert error.code==2
    original=serve.LocalServer
    ready=threading.Event()
    urls=[]
    def capture(url):
        urls.append(url)
        ready.set()
    class Local(original):
        def __init__(self,addr,handler):
            assert addr==('127.0.0.1',8765)
            super().__init__((addr[0],0),handler)
        def serve_forever(self):
            assert ready.wait(3)
            assert self.welcome and urls==['http://127.0.0.1:8765/welcome']
            server=threading.Thread(target=super().serve_forever,daemon=True)
            server.start()
            base='http://127.0.0.1:'+str(self.server_port)
            try:
                with sync_playwright() as pw:
                    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
                    p=b.new_page(viewport={'width':320,'height':740})
                    p.set_default_timeout(4500)
                    requests=[]
                    p.on('request',lambda req:requests.append(req.url))
                    response=p.goto(base+'/welcome')
                    assert response.headers['cache-control']=='no-store'
                    assert "default-src 'none'" in response.headers['content-security-policy']
                    assert p.evaluate('document.documentElement.scrollWidth<=innerWidth&&!document.scripts.length')
                    assert requests==[base+'/welcome'] and not p.evaluate('indexedDB.databases()')
                    for title,selector in [('打开简报','#status:not(:empty)'),('接收手机回执','#toolTitle:text("接收交接文件")'),('核对微信扫描结果','.scanBoard')]:
                        p.goto(base+'/welcome')
                        p.get_by_role('link',name=title).click()
                        p.wait_for_selector(selector)
                    b.close()
                self.welcome=False
                try:
                    urllib.request.urlopen(base+'/welcome')
                    raise AssertionError('route available without opt-in')
                except urllib.error.HTTPError as error:
                    assert error.code==404
            finally:
                self.shutdown()
                server.join(4)
    with patch.object(serve,'LocalServer',Local),patch.object(serve,'launch_browser',capture):
        assert serve.main(['--open-browser','--welcome'])==0
check()
