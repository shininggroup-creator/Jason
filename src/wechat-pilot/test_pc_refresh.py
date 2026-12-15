"""Exercise explicit local refresh and verify the exported snapshot reflects it."""
from unittest.mock import patch
import http.client, secrets, shutil, threading, time
import serve
from playwright.sync_api import sync_playwright

with serve.LocalServer(('127.0.0.1',0),serve.Viewer) as server, sync_playwright() as pw:
    origin='http://127.0.0.1:%d'%server.server_port
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    def post(source=origin,body=b'',mark='refresh',method='POST'):
        conn=http.client.HTTPConnection(*server.server_address,timeout=4)
        conn.request(method,'/pc-refresh',body=body,headers={'Origin':source,'X-Secretary-Check':mark})
        resp=conn.getresponse()
        resp.read()
        conn.close()
        return resp.status
    try:
        before=str(int(time.time())-3600).encode()+b',0,2,-1,1'
        after=str(int(time.time())).encode()+b',1,2,1,1'
        with patch.object(serve,'pc_snapshot',return_value=after) as collect:
            assert post()==404
            server.pc_snapshot=before
            assert post(method='GET')==404
            assert post(source='https://phone.test')==403
            assert post(body=b'no')==403 and post(mark='other')==403
            with server.health_lock:
                assert post()==409
            collect.assert_not_called()
            b=pw.chromium.launch(executable_path=shutil.which('chromium'))
            pc=b.new_page()
            errors=[]
            pc.on('pageerror',lambda err:errors.append(str(err)))
            pc.set_default_timeout(4500)
            pc.goto(origin+'/#jason/health')
            pc.wait_for_selector('.healthGrid')
            btn=pc.get_by_text('重新检查本机',exact=True)
            assert '不足 5 GiB' in pc.inner_text('.healthGrid')
            collect.assert_not_called()
            with server.health_lock:
                btn.click()
                pc.wait_for_selector('#toolBody:has-text("未能更新")')
            assert not pc.get_by_text('下载加密快照',exact=True).count()
            btn.click()
            pc.wait_for_selector('#toolBody:has-text("本次有 2 项变化")')
            assert '上次 · 不足 5 GiB' in pc.inner_text('.healthGrid')
            assert server.pc_snapshot==after and collect.call_count==1
            btn.click()
            pc.wait_for_selector('#toolBody:has-text("四项检查结果均未变化")')
            assert '上次' not in pc.inner_text('.healthGrid')
            key=secrets.token_hex(16)
            for label in ['导出交接口令','重复交接口令']:
                pc.get_by_label(label,exact=True).fill(key)
            with pc.expect_download() as save:
                pc.get_by_text('下载加密快照',exact=True).click()
            data=save.value.path().read_bytes()
            pc.close()
            phone=b.new_page(viewport={'width':320,'height':800})
            phone.set_default_timeout(4500)
            phone.route('https://phone.test/',lambda r:r.fulfill(path=serve.APP,content_type='text/html'))
            phone.goto('https://phone.test/#jason/health')
            assert not phone.get_by_text('重新检查本机',exact=True).count()
            phone.get_by_label('加密快照文件').set_input_files(dict(name='pc.jwh',mimeType='application/octet-stream',buffer=data))
            phone.get_by_label('接收交接口令').fill(key)
            phone.get_by_text('解密查看快照').click()
            phone.wait_for_selector('.healthGrid')
            assert '5 至不足 20 GiB' in phone.inner_text('.healthGrid')
            assert '已超过 30 分钟' not in phone.inner_text('#toolBody')
            assert not errors,errors
            b.close()
    finally:
        server.shutdown()
        thread.join()
