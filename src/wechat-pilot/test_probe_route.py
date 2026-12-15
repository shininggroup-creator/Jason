"""Shared test handoff detects direction after authenticated decryption."""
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
    def select(p,data):
        click(p,'关闭')
        click(p,'接收交接文件')
        p.get_by_label('选择交接文件',exact=True).set_input_files(dict(data,name='unknown.bin'))
        p.wait_for_selector('#toolBody:has-text("输入口令后识别")')
    def verify(p,password,expected):
        fill(p,'接收交接口令',password)
        click(p,'校验自检文件')
        p.wait_for_selector('#toolBody:has-text("'+expected+'")')
    click(pc,'电脑发起自检')
    start=export(pc,'下载加密测试文件',key)
    select(pc,start)
    verify(pc,key,'自检失败')
    assert pc.evaluate('!!pendingProbe')
    select(phone,start)
    verify(phone,second,'自检失败')
    verify(phone,key,'测试文件已读回')
    assert phone.evaluate("document.querySelector('#tool').scrollWidth<=document.querySelector('#tool').clientWidth")
    reply=export(phone,'下载加密回执',second)
    select(phone,reply)
    verify(phone,second,'自检失败')
    select(pc,reply)
    verify(pc,second,'本轮文件往返通过')
    assert not pc.evaluate('!!pendingProbe')
    select(pc,reply)
    verify(pc,second,'自检失败')
    click(pc,'电脑发起自检')
    new=export(pc,'下载加密测试文件',key)
    select(phone,new)
    verify(phone,key,'测试文件已读回')
    answer=export(phone,'下载加密回执',second)
    select(pc,answer)
    pc.evaluate('pendingProbe.time-=1800001')
    verify(pc,second,'自检失败')
    assert not errors,errors
    browser.close()
