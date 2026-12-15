"""Select multiple messages for an isolated browser and replay safely."""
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
    phone.evaluate("""initialize([['2026-01-20 08:15','客户甲','对方','早上好'],['2026-01-20 08:16','客户甲','我','确认交期'],['2026-01-20 08:17','客户甲','对方','请付款'],['2026-01-20 08:18','客户乙','对方','其他人'],['2026-01-20 08:19','客户甲','对方','未选中']],false)""")
    click(phone,'微信单条')
    click(phone,'微信多条交接')
    fill(phone,'选择联系人代号','客户甲')
    out=phone.locator('#toolBody')
    assert '可选 3 条' in out.inner_text() and '其他人' not in out.inner_text() and '请付款' not in out.inner_text()
    for s in ['早上好','确认交期']:
        out.locator('label').filter(has_text=s).locator('input').check()
    phone.get_by_text('加密选中的消息',exact=True).click()
    key=secrets.token_hex(16)
    fill(phone,'导出交接口令',key)
    fill(phone,'重复交接口令',key)
    with phone.expect_download() as doc:click(phone,'下载多条加密文件')
    data=doc.value.path().read_bytes()
    assert data.startswith(b'JWM2') and '客户甲'.encode() not in data
    assert phone.evaluate("document.querySelector('#tool').scrollWidth<=document.querySelector('#tool').clientWidth")
    click(pc,'关闭')
    pc.evaluate("""initialize([['2026-01-20 06:15','客户甲','对方','早上好']],false);profiles.set('客户甲',{group:'客户',note:'保留'})""")
    def unpack():
        click(pc,'微信单条')
        click(pc,'微信多条交接')
        pc.get_by_text('接收多条消息',exact=True).click()
        pc.locator('.singleTransfer input[type=file]').set_input_files(dict(name='msg.jwm',mimeType='application/octet-stream',buffer=data))
        fill(pc,'接收交接口令',key)
        click(pc,'解密并预览')
        pc.wait_for_selector('#toolTitle:text("核对收到的消息")')
    unpack()
    assert '新增 1 条 · 跳过 1 条' in pc.inner_text('#toolBody')
    fill(pc,'本机联系人代号','客户丙')
    assert '新增 2 条' in pc.inner_text('#toolBody')
    fill(pc,'本机联系人代号','客户甲')
    assert pc.evaluate("rows.length===1")
    click(pc,'确认追加 1 条')
    assert pc.evaluate("snapshotData().data[1]")==['2026-01-20 06:16','客户甲','我','确认交期']
    assert pc.evaluate("profile('客户甲').note==='保留'")
    unpack()
    assert '新增 0 条 · 跳过 2 条' in pc.inner_text('#toolBody')
    assert pc.evaluate('rows.length===2') and not errors,errors
    print('PASS selected encrypted batch, isolation, conversion, duplicate preview, alias and replay')
    browser.close()
