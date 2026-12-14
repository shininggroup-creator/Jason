"""Separate speaker and time lines, offset safety and error recovery."""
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
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    click('微信单条')
    msg='客户甲：\n2026-01-02 09:12:30\n需要样品\n颜色：蓝'
    p.get_by_label('微信文字',exact=True).fill(msg)
    click('预览微信消息')
    click('采用消息头并预览')
    click('确认导入这条消息')
    assert p.evaluate('snapshotData().data[0]')==['2026-01-02 09:12','客户甲','对方','需要样品\n颜色：蓝']
    click('粘贴对话')
    p.check('#blockMode')
    def preview(raw):
        p.fill('#conversation',raw)
        p.click('#previewText')
        assert p.input_value('#conversation')==raw
    for bad in ['我\n09:15\n回复','我 2026-01-02 09:15\n回复','我\n2026-02-30 09:15\n回复','我\n2026-01-02 09:15\n付款','客户乙\n2026-01-02 09:15\n回复']:
        preview(msg+'\n\n'+bad)
        assert p.is_disabled('#acceptText'),bad
    p.locator('#sampleRows button').first.click()
    assert p.locator('#conversation').evaluate('e=>e.value.slice(e.selectionStart,e.selectionEnd)')=='客户乙\n2026-01-02 09:15'
    preview(msg+'\n\n我\n2026/1/2 9:15\n准备两箱\n客户甲\n2026-1-2 09:16\n好的')
    assert '分行消息头' in p.inner_text('#notice') and '跳过 1 条' in p.inner_text('#notice')
    p.click('#acceptText')
    assert p.evaluate('snapshotData().data.slice(1)')==[['2026-01-02 09:15','客户甲','我','准备两箱'],['2026-01-02 09:16','客户甲','对方','好的']]
    assert not errors,errors
    b.close()
