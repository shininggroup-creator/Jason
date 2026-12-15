"""Offline encrypted work text round trip with no original name or active content."""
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
        p.goto(base+'#jason/pocket')
        p.wait_for_selector('#toolTitle:text("随身简报")')
        return p
    def click(p,t):
        p.get_by_role('button',name=t,exact=True).click()
    def fill(p,t,v):
        p.get_by_label(t,exact=True).fill(v)
    pc=page('http://127.0.0.1:8765/','Asia/Shanghai',1200)
    phone=page('https://phone.test/','Australia/Brisbane',320)
    click(pc,'关闭')
    pc.fill('section input','文件交接')
    pc.press('section input','Enter')
    picker=pc.get_by_label('选择脱敏工作 TXT')
    def load(raw):
        picker.set_input_files(dict(name='private-name.txt',mimeType='text/plain',buffer=raw))
    for bad in [b'',b'abc'*90000,b'\xff','<script>'.encode(),'验证码'.encode()]:
        load(bad)
        pc.wait_for_selector('.workText div:not(:empty)')
        assert not pc.locator('.workText pre').count()
    raw='\ufeff交接清单\r\n样品规格待确认\r\n'.encode()
    load(raw)
    pc.get_by_label('已核对全文并确认脱敏').check()
    key=secrets.token_hex(16)
    fill(pc,'导出交接口令',key)
    fill(pc,'重复交接口令',key)
    with pc.expect_download() as dl:click(pc,'下载加密工作文件')
    data=dl.value.path().read_bytes()
    assert data.startswith(b'JWT1') and raw not in data and b'private-name' not in data
    assert dl.value.suggested_filename=='Work-note.jwtxt'
    click(phone,'关闭')
    def receive(buf):
        click(phone,'接收交接文件')
        phone.get_by_label('选择交接文件').set_input_files(dict(name='Work-note.jwtxt',mimeType='application/octet-stream',buffer=buf))
        fill(phone,'接收交接口令',key)
        click(phone,'解密工作文件')
    receive(data[:-1]+bytes([data[-1]^1]))
    phone.wait_for_selector('#toolBody:has-text("无法读取")')
    assert not phone.locator('.workText pre').count()
    click(phone,'关闭')
    receive(data)
    phone.wait_for_selector('.workText pre')
    assert phone.evaluate('tool.scrollWidth<=tool.clientWidth')
    with phone.expect_download() as dl:click(phone,'保存明文副本')
    assert dl.value.path().read_bytes()==raw and dl.value.suggested_filename=='Work-note.txt'
    phone.evaluate('pauseScreen()')
    assert not phone.locator('.workText pre').count()
    assert not errors,errors
    browser.close()
