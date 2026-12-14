"""Encrypted JWM3 handoff across time zones with mixed resolution."""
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
    click(phone,'关闭')
    import base64
    phone.evaluate("""()=>{
      const data=['确认','确认','旧记录','缺秒'].map(x=>['2026-01-20 08:15','客户甲','对方',x]);
      initialize(data,false,[],{data,messageSeconds:[[0,59],[1,0],[3,21]]});
    }""")
    click(phone,'微信单条')
    click(phone,'微信多条交接')
    fill(phone,'选择联系人代号','客户甲')
    out=phone.locator('#toolBody')
    for box in out.locator('input[type=checkbox]').all():box.check()
    assert '保留秒数' in out.inner_text()
    phone.get_by_text('加密选中的消息',exact=True).click()
    key=secrets.token_hex(16)
    fill(phone,'导出交接口令',key)
    fill(phone,'重复交接口令',key)
    with phone.expect_download() as doc:click(phone,'下载多条加密文件')
    data=doc.value.path().read_bytes()
    assert data.startswith(b'JWM3') and '客户甲'.encode() not in data
    click(pc,'关闭')
    pc.evaluate("""initialize([['2026-01-20 06:15','客户甲','对方','缺秒']],false)""")
    def receive(raw,valid=True):
        click(pc,'接收交接文件')
        pc.get_by_label('选择交接文件',exact=True).set_input_files(dict(name='batch.txt',mimeType='text/plain',buffer=b'JASON-ENCRYPTED-1\n'+base64.b64encode(raw)))
        pc.wait_for_selector('#toolBody strong:text("已选交接文件")')
        fill(pc,'接收交接口令',key)
        click(pc,'解密并预览')
        if not valid:
            pc.wait_for_selector('#toolBody:has-text("无法读取")')
            click(pc,'关闭')
            assert pc.evaluate('rows.length')==1
            return
        pc.wait_for_selector('#toolTitle:text("核对收到的消息")')
        return pc.inner_text('#toolBody')
    receive(b'JWM2'+data[4:],False)
    receive(data[:-1]+bytes([data[-1]^1]),False)
    text=receive(data)
    assert '新增 3 条' in text and '缺秒待核对 1' in text and '06:15:00' in text and '08:15:59' in text,text
    pc.locator('#toolBody label').filter(has_text='06:15:00').locator('input').uncheck()
    click(pc,'确认追加 2 条')
    assert pc.evaluate('snapshotData().messageSeconds')==[[2,59]]
    assert '新增 1 条' in receive(data)
    click(pc,'确认追加 1 条')
    assert pc.evaluate('rows.map(r=>r.second)')==[59,0,None,None]
    assert '新增 0 条' in receive(data)
    fill(pc,'本机联系人代号','另一位')
    assert '新增 4 条' in pc.inner_text('#toolBody')
    assert pc.evaluate('rows.length')==4 and not errors,errors
    click(pc,'关闭')
    click(pc,'微信单条')
    click(pc,'微信多条交接')
    fill(pc,'选择联系人代号','客户甲')
    for box in pc.locator('#toolBody input[type=checkbox]').all():box.check()
    pc.get_by_text('加密选中的消息',exact=True).click()
    fill(pc,'导出交接口令',key)
    fill(pc,'重复交接口令',key)
    with pc.expect_download() as doc:click(pc,'下载多条加密文件')
    click(phone,'关闭')
    pc=phone
    assert '新增 0 条' in receive(doc.value.path().read_bytes())
    assert pc.evaluate('rows.length')==4 and not errors,errors
    browser.close()
