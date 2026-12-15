"""Additive receipt merge, undo, replay and progress preservation."""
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
    pc.evaluate("""()=>{
     const task=(subject,extra={})=>({subject,source:null,party:'客户甲',scope:'工作',stage:'待处理',startAt:'2026-01-03T23:15',note:'备注不带走',...extra});
     workItems=[task('核对交期'),task('另一个项目'),task('第三项'),task('家庭安排',{scope:'家庭'}),task('付款'),task('聊天关联',{source:0}),task('历史事项',{stage:'已完成'})];
    }""")
    fill(pc,'简报日期','2026-01-03')
    body=pc.locator('#toolBody')
    assert body.locator('input[type=checkbox]').count()==3
    body.locator('label').filter(has_text='核对交期').locator('input').check()
    body.locator('label').filter(has_text='另一个项目').locator('input').check()
    body.locator('label').filter(has_text='第三项').locator('input').check()
    pc.get_by_text('加密随身简报',exact=True).click()
    key=secrets.token_hex(16)
    def save(p,label):
        fill(p,'导出交接口令',key)
        fill(p,'重复交接口令',key)
        with p.expect_download() as doc:click(p,label)
        return doc.value.path().read_bytes()
    original=save(pc,'下载加密简报')
    other=save(pc,'下载加密简报')
    def load(p,raw,reply=False):
        p.get_by_text('读取核对回执' if reply else '读取随身简报',exact=True).click()
        p.get_by_label('核对回执文件' if reply else '简报文件',exact=True).set_input_files(dict(name='test.jwr' if reply else 'test.jwb',mimeType='application/octet-stream',buffer=raw))
        fill(p,'接收交接口令',key)
        click(p,'校验核对回执' if reply else '解密查看简报')
        if not reply:p.wait_for_selector('#toolTitle:text("随身简报 · 只读")')
    load(phone,original)
    check=phone.locator('#toolBody input[type=checkbox]').first
    check.check()
    phone.get_by_text('导出核对回执',exact=True).click()
    fill(phone,'导出交接口令',key)
    check.uncheck()
    assert not phone.get_by_text('导出核对回执',exact=True).count()
    check.check()
    phone.get_by_text('导出核对回执',exact=True).click()
    reply=save(phone,'下载加密回执')
    assert reply.startswith(b'JWR1') and '核对交期'.encode() not in reply
    load(pc,original)
    checks=body.locator('input[type=checkbox]')
    checks.nth(1).check()
    def states():
        return checks.evaluate_all('els=>els.map(e=>e.checked)')
    for step,action in enumerate(['保留本页进度','合并并继续核对','合并并继续核对']):
        load(pc,reply,True)
        pc.wait_for_selector('#toolTitle:text("随身简报 · 回执")')
        assert '可补入 1 项' in body.inner_text()
        click(pc,action)
        if action=='保留本页进度':
            assert states()==[False,True,False]
            continue
        assert states()==[True,True,False]
        assert not checks.first.is_visible() and checks.last.is_visible()
        if step==1:
            click(pc,'撤销本次合并')
            assert states()==[False,True,False]
    checks.last.check()
    assert not pc.get_by_text('撤销本次合并',exact=True).count()
    click(pc,'显示全部事项')
    assert states()==[True]*3
    pc.get_by_text('导出核对回执',exact=True).click()
    updated=save(pc,'下载加密回执')
    load(phone,updated,True)
    phone.wait_for_selector('#toolTitle:text("随身简报 · 回执")')
    assert '已核对 3 项' in phone.inner_text('#toolBody')
    click(phone,'合并并继续核对')
    load(phone,reply,True)
    phone.wait_for_selector('#toolBody:has-text("可补入 0 项")')
    click(phone,'合并并继续核对')
    assert '已核对 3 / 3' in phone.inner_text('#toolBody')
    assert pc.evaluate("workItems.every(w=>w.stage!=='已完成'||w.subject==='历史事项')")
    assert not errors,errors
    browser.close()
