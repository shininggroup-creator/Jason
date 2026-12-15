"""Encrypted transfer of one selected message across two isolated browser stores."""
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
        p.goto(base+'#jason/wechat')
        p.wait_for_selector('#toolTitle:text("微信单条")')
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
    msg='订单A 需要十箱\n周三可以发货吗'
    prepare(phone,msg)
    phone.get_by_text('加密带到另一台设备',exact=True).click()
    key=secrets.token_hex(16)
    fill(phone,'导出交接口令',key)
    fill(phone,'重复交接口令',key)
    with phone.expect_download() as doc:click(phone,'下载单条加密文件')
    data=doc.value.path().read_bytes()
    assert data.startswith(b'JWM1') and msg.encode() not in data and '客户甲'.encode() not in data
    assert phone.evaluate("document.querySelector('#tool').scrollWidth<=document.querySelector('#tool').clientWidth")
    assert not phone.get_by_label('重复交接口令').input_value()
    prepare(pc,'订单A 以前记录')
    click(pc,'确认导入这条消息')
    pc.evaluate("profiles.set('客户甲',{group:'客户',note:'保留备注'})")
    def receive(file,secret):
        pc.locator('.singleTransfer input[type=file]').set_input_files(dict(name='msg.jwm',mimeType='application/octet-stream',buffer=file))
        fill(pc,'接收交接口令',secret)
        click(pc,'解密并预览')
    click(pc,'微信单条')
    pc.get_by_text('接收另一台设备的消息',exact=True).click()
    for file,secret in [(data,secrets.token_hex(16)),(data[:-1]+bytes([data[-1]^1]),key)]:
        receive(file,secret)
        pc.wait_for_selector('#toolBody:has-text("无法读取")')
        assert pc.evaluate('rows.length===1') and not pc.get_by_label('微信文字').input_value()
    receive(data,key)
    pc.wait_for_selector('#toolBody:has-text("来自加密文件")')
    assert pc.get_by_label('微信消息时间').input_value()=='2026-01-20T06:15'
    assert pc.evaluate('rows.length===1')
    click(pc,'确认导入这条消息')
    assert pc.evaluate("snapshotData().data[1]")==['2026-01-20 06:15','客户甲','对方',msg]
    assert pc.evaluate("profile('客户甲').note==='保留备注'")
    click(pc,'微信单条')
    pc.get_by_text('接收另一台设备的消息',exact=True).click()
    receive(data,key)
    pc.wait_for_selector('#toolBody:has-text("未重复导入")')
    assert pc.evaluate('rows.length===2') and not errors,errors
    print('PASS file handoff, zone conversion, append, tamper, wrong phrase, replay and zero requests')
    browser.close()
