"""Two independent browser contexts, not hardware evidence."""
from pathlib import Path
import shutil
import secrets
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=shutil.which('chromium'))
    errors=[]
    def page(base,zone,width):
        p=browser.new_page(viewport={'width':width,'height':800},timezone_id=zone,is_mobile=width<400)
        p.set_default_timeout(5000)
        p.route(base,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.on('request',lambda r:errors.append(r.url) if r.url!=base else None)
        p.on('dialog',lambda d:d.accept())
        p.goto(base+'#jason/roundtrip')
        p.wait_for_selector('#toolTitle:text("双端往返自检")')
        return p
    def click(p,t):
        p.get_by_role('button',name=t,exact=True).click()
    def fill(p,t,v):
        p.get_by_label(t,exact=True).fill(v)
    def prepare(p,text):
        fill(p,'微信文字',text)
        fill(p,'微信联系人代号','客户甲')
        fill(p,'微信消息时间','2026-01-20T08:15')
        click(p,'预览微信消息')
    phone=page('https://phone.test/','Australia/Brisbane',320)
    pc=page('http://127.0.0.1:8765/','Asia/Shanghai',1200)
    import json
    key=secrets.token_hex(16)
    second=secrets.token_hex(16)
    def export(p,button,password):
        fill(p,'导出交接口令',password)
        fill(p,'重复交接口令',password)
        with p.expect_download() as doc:click(p,button)
        data=doc.value.path().read_bytes()
        assert data.startswith(b'JWD1') and len(data)<512
        return dict(name=doc.value.suggested_filename,mimeType='application/octet-stream',buffer=data)
    def check(p,file,password,expected):
        p.get_by_label('加密自检文件').set_input_files(file)
        fill(p,'接收交接口令',password)
        click(p,'校验自检文件')
        p.wait_for_selector('#toolBody:has-text("'+expected+'")')
    before=pc.evaluate('JSON.stringify(snapshotData().data)')
    click(pc,'电脑发起自检')
    start=export(pc,'下载加密测试文件',key)
    check(pc,start,key,'自检失败')
    click(phone,'手机读取测试文件')
    check(phone,start,second,'自检失败')
    check(phone,start,key,'测试文件已读回')
    assert phone.evaluate("document.querySelector('#tool').scrollWidth<=document.querySelector('#tool').clientWidth")
    reply=export(phone,'下载加密回执',second)
    click(pc,'关闭')
    click(pc,'设备自检')
    click(pc,'双端往返自检')
    click(pc,'电脑继续本轮自检')
    check(pc,reply,second,'本轮文件往返通过')
    with pc.expect_download() as doc:click(pc,'下载往返结果')
    assert json.loads(doc.value.path().read_bytes())==dict(version=pc.evaluate('deviceVersion'),encryptedRoundtrip=True,hardwareVerified=False,wechatVerified=False)
    assert pc.evaluate('JSON.stringify(snapshotData().data)')==before
    click(pc,'关闭')
    click(pc,'设备自检')
    click(pc,'双端往返自检')
    click(pc,'电脑发起自检')
    check(pc,reply,second,'自检失败')
    start=export(pc,'下载加密测试文件',key)
    click(phone,'关闭')
    click(phone,'设备自检')
    click(phone,'双端往返自检')
    click(phone,'手机读取测试文件')
    check(phone,start,key,'测试文件已读回')
    reply=export(phone,'下载加密回执',second)
    pc.evaluate('pendingProbe.time-=1800001')
    check(pc,reply,second,'自检失败')
    assert not errors,errors
    print('PASS two-context file roundtrip, request rejection, retry, independent phrases, replay and minimal report')
    browser.close()
