"""Only newly imported rows, with manual exclusions and bounded batches."""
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
    phone.evaluate("""initialize([['2026-01-20 08:15','客户甲','对方','早上好'],['2026-01-20 08:16','客户甲','我','旧记录']],false)""")
    def add(text):
        phone.click('#paste')
        phone.check('#blockMode')
        phone.fill('#conversation',text)
        phone.click('#previewText')
        phone.click('#acceptText')
        click(phone,'交接本次新增消息')
    add('客户甲 2026-01-20 08:15\n早上好\n我 2026-01-20 08:16\n确认交期\n客户甲 2026-01-19 09:01\n先不带走')
    out=phone.locator('#toolBody')
    assert '已选 2 条' in out.inner_text() and '旧记录' not in out.inner_text() and '早上好' not in out.inner_text()
    out.locator('label').filter(has_text='先不带走').locator('input').uncheck()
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
    assert '新增 1 条 · 跳过 0 条' in pc.inner_text('#toolBody')
    click(pc,'确认追加 1 条')
    assert pc.evaluate("snapshotData().data[1]")==['2026-01-20 06:16','客户甲','我','确认交期']
    click(phone,'关闭')
    add('\n'.join('客户甲 2026-01-21 08:00\n样品批次 '+str(i) for i in range(101)))
    assert out.locator('input:checked').count()==100
    out.locator('input:checked').first.uncheck()
    out.locator('select').select_option('100')
    assert out.locator('input:checked').count()==1 and '样品批次 100' in out.inner_text()
    out.locator('select').select_option('0')
    assert out.locator('input:checked').count()==99
    assert not errors,errors
    browser.close()
