"""Explicit same-day import, time-only and split clocks, unsafe mixes."""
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
    raw='南店 09:12\n样品两件\n小助理 下午1:13\n确认\n周三发货\n南店 1:15 PM\n收到'
    p.get_by_label('微信文字',exact=True).fill(raw)
    click('预览微信消息')
    click('转到多行核对')
    assert p.is_checked('#oneDay') and not p.input_value('#baseDate')
    p.click('#previewText')
    assert p.is_disabled('#acceptText')
    p.fill('#baseDate','2026-01-03')
    for text in ['我 23:45\n你好\n南店 00:12\n回复','我 13:45\n你好\n南店 2026-01-03 14:00\n回复','我 13:45\n你好\n南店 昨天 14:00\n回复','南店 14:88\n回复','南店 14:00\n回复\n我\n14:01\n收到']:
        p.fill('#conversation',text)
        p.click('#previewText')
        assert p.is_disabled('#acceptText'),text
    p.fill('#conversation','南店：\n09:15\n样品\n我\n下午 3:05\n确认')
    p.click('#previewText')
    assert not p.is_disabled('#acceptText'),p.inner_text('#notice')
    p.fill('#conversation',raw)
    p.click('#previewText')
    click('我是 小助理')
    assert '我方 1 条' in p.inner_text('#notice')
    p.fill('#baseDate','2026-01-04')
    assert p.is_disabled('#acceptText')
    p.click('#previewText')
    click('确认导入')
    assert p.evaluate('snapshotData().data')==[['2026-01-04 09:12','南店','对方','样品两件'],['2026-01-04 13:13','南店','我','确认\n周三发货'],['2026-01-04 13:15','南店','对方','收到']]
    assert not errors,errors
    b.close()
