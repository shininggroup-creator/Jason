"""Explicit single-message mobile and desktop capture, no clipboard monitoring."""
import json
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':800})
    p.set_default_timeout(4000)
    url='https://pilot.test/'
    errors=[]
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('dialog',lambda d:d.accept())
    p.add_init_script("""Object.defineProperty(navigator,'clipboard',{value:{readText(){throw Error('unexpected read')}}})""")
    p.goto(url+'#jason/wechat')
    p.wait_for_selector('#status:not(:empty)')
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    def query(t):
        p.fill('section input',t)
        p.press('section input','Enter')
    p.wait_for_selector('#toolTitle:text("微信单条")')
    assert p.url==url
    def field(label):
        return p.get_by_label(label,exact=True)
    def enter(text):
        field('微信文字').fill(text)
        field('微信联系人代号').fill('客户甲')
        field('微信消息时间').fill('2026-01-10T09:15')
        click('预览微信消息')
    for x in ('付款通知','验证码','https://example.invalid','密钥'):
        enter(x)
        assert '敏感内容' in p.inner_text('#toolBody')
    msg='订单 A1 请报价\n规格：纸盒 12箱'
    enter(msg)
    field('微信文字').fill('修改')
    assert not p.get_by_role('button',name='确认导入这条消息').count()
    enter(msg)
    assert p.evaluate("document.querySelector('#tool').scrollWidth<=document.querySelector('#tool').clientWidth")
    click('确认导入这条消息')
    p.wait_for_selector('#tool',state='hidden')
    assert p.evaluate('snapshotData().data')==[['2026-01-10 09:15','客户甲','对方',msg]]
    p.evaluate("profiles.set('客户甲',{group:'客户',note:'保留'})")
    click('微信单条')
    enter(msg)
    assert '未重复导入' in p.inner_text('#toolBody')
    field('微信联系人代号').fill('客户')
    p.locator('#toolBody').get_by_role('button',name='客户甲',exact=True).click()
    field('消息方向').select_option('我')
    click('预览微信消息')
    click('确认导入这条消息')
    p.wait_for_selector('#tool',state='hidden')
    assert p.evaluate("rows.length===2&&profile('客户甲').note==='保留'&&snapshotData().data[1][2]==='我'")
    query('微信接入')
    enter('补充约定')
    p.evaluate('pauseScreen()')
    p.click('#resume')
    click('确认导入这条消息')
    assert '重新预览' in p.inner_text('#toolBody') and p.evaluate('rows.length===2')
    click('关闭')
    click('iPhone 快捷指令')
    field('快捷入口').select_option('wechat')
    assert p.input_value('#phoneAddress')==url+'#jason/wechat'
    assert not errors,errors
    print('PASS explicit capture, fixed shortcut, privacy, direction, multiline, deduplication, pause and no requests')
    b.close()
