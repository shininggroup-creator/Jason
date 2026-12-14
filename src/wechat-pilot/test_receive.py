"""Universal handoff via binary or encrypted text, tested without native devices."""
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
    import base64
    def choose(raw):
        pc.get_by_label('选择交接文件',exact=True).set_input_files(dict(name='changed.txt',mimeType='text/plain',buffer=raw))
    def open_picker():
        click(pc,'关闭')
        click(pc,'接收交接文件')
    open_picker()
    for bad in [b'JWP1',b'JWX1'+bytes(80),b'JWM1'+bytes(32769),b'JASON-ENCRYPTED-1\n'+b'!'*100]:
        choose(bad)
        pc.wait_for_selector('#toolBody:has-text("无法识别")')
    for tag,title in [('JWP1','头像交接'),('JWM2','微信多条交接'),('JWB1','随身简报'),('JWD1','双端往返自检'),('JWR1','随身简报')]:
        choose(tag.encode()+bytes(80))
        pc.wait_for_selector('#toolTitle:text("'+title+'")')
        if tag=='JWD1':click(pc,'手机读取测试文件')
        if tag=='JWR1':assert '已选核对回执' in pc.inner_text('#toolBody')
        else:pc.wait_for_selector('#toolBody strong:text("已选交接文件")')
        open_picker()
    choose(b'JSA1'+bytes(80))
    click(pc,'前往加密备份')
    assert pc.locator('#bundle').is_visible()
    pc.set_viewport_size({'width':320,'height':785})
    pc.evaluate("document.activeElement.blur();location.hash='jason/receive'")
    pc.wait_for_selector('#toolTitle:text("接收交接文件")')
    choose(data)
    pc.wait_for_selector('#toolBody strong:text("已选交接文件")')
    fill(pc,'接收交接口令',secrets.token_hex(16))
    click(pc,'解密并预览')
    pc.wait_for_selector('#toolBody:has-text("无法读取")')
    click(pc,'重新选择交接文件')
    choose(b'JASON-ENCRYPTED-1\n'+base64.b64encode(data))
    pc.wait_for_selector('#toolBody strong:text("已选交接文件")')
    assert pc.evaluate("document.querySelector('#tool').scrollWidth<=document.querySelector('#tool').clientWidth")
    fill(pc,'接收交接口令',key)
    click(pc,'解密并预览')
    pc.wait_for_selector('#toolBody:has-text("来自加密文件")')
    assert pc.get_by_label('微信文字').input_value()==msg
    click(pc,'确认导入这条消息')
    assert pc.evaluate('rows.length===1') and not errors,errors
    browser.close()
