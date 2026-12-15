"""Exercise real loopback and simulate desktop launch without opening a browser."""
import contextlib
import http.client
import io
import socket
import threading
from unittest.mock import patch
import serve

def run():
    assert serve.checked_app()==serve.APP.read_bytes()
    launcher=(serve.APP.parent/'Start.cmd').read_text()
    assert '-I -B -S "%ROOT%serve.py" --open-browser' in launcher
    for token in ['--cloud-preview','--ocr','--pdf','pip install','reg add','schtasks','taskkill']:
        assert token not in launcher.lower()
    with patch.object(serve.APP.__class__,'read_bytes',return_value=b'wrong'),patch.object(serve,'LocalServer') as server:
        assert serve.main(['--open-browser'])==3
        server.assert_not_called()
    with contextlib.redirect_stderr(io.StringIO()):
        try:
            serve.main(['--open-browser','--cloud-preview'])
            raise AssertionError("cloud launch allowed")
        except SystemExit as e:
            assert e.code==2
    with patch.object(serve.webbrowser,'open_new_tab',return_value=False),contextlib.redirect_stdout(io.StringIO()) as buf:
        serve.launch_browser('http://127.0.0.1:8765/')
        assert '手动访问' in buf.getvalue()
    with socket.socket() as sock,patch.object(serve,'launch_browser') as opened:
        sock.bind(('127.0.0.1',0))
        sock.listen()
        original=serve.LocalServer
        with patch.object(serve,'LocalServer',lambda addr,cls:original(sock.getsockname(),cls)):
            assert serve.main(['--open-browser'])==4
            opened.assert_not_called()
    event=threading.Event()
    opened=[]
    def fake_open(url):
        opened.append(url)
        event.set()
    class Once(original):
        def __init__(self,addr,handler):
            assert addr==('127.0.0.1',8765)
            super().__init__((addr[0],0),handler)
        def serve_forever(self):
            assert event.wait(3)
            assert self.app_bytes==serve.APP.read_bytes()
            assert not getattr(self,'ocr',None) and not getattr(self,'pdf',None)
            for host,expected in [('other.invalid',403),('127.0.0.1:'+str(self.server_port),200)]:
                t=threading.Thread(target=self.handle_request,daemon=True)
                t.start()
                conn=http.client.HTTPConnection(*self.server_address,timeout=5)
                conn.request('GET','/',headers={'Host':host})
                resp=conn.getresponse()
                assert resp.status==expected
                if expected==200:
                    assert resp.read()==self.app_bytes
                conn.close()
                t.join(timeout=3)
                assert not t.is_alive()
            raise KeyboardInterrupt
    with patch.object(serve,'LocalServer',Once),patch.object(serve,'launch_browser',fake_open):
        assert serve.main(['--open-browser'])==0
        assert opened==['http://127.0.0.1:8765/#connect']
        event.clear()
        assert '--open-browser --wechat' in (serve.APP.parent/'WeChat.cmd').read_text()
        assert serve.main(['--open-browser','--wechat'])==0
        assert opened[-1]=='http://127.0.0.1:8765/#jason/wechat'
        event.clear()
        assert '--open-browser --receive' in (serve.APP.parent/'Receive.cmd').read_text()
        assert serve.main(['--open-browser','--receive'])==0
        assert opened[-1]=='http://127.0.0.1:8765/#jason/receive'
    print('PASS local startup, wrong version, port busy, browser fallback, isolated host, graceful stop')

if __name__=='__main__':
    run()
