"""Relative days across midnight, leap day and year boundaries."""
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
    raw='南店\n前天 下午11:50\n样品两件\n小助理\n昨天 00:04\n确认\n南店\n今天上午9:00\n收到'
    p.get_by_label('微信文字',exact=True).fill(raw)
    click('预览微信消息')
    click('转到多行核对')
    assert p.is_checked('#oneDay') and not p.input_value('#baseDate')
    p.fill('#baseDate','2024-03-01')
    for text in ['南店 今天 12:00\n消息\n我 昨天 14:00\n回复','南店 昨天 12:05\n消息\n我 14:00\n回复','我 前天 09:00\n回复\n南店 明天 10:00\n消息','我 今天 09:00\n回复\n南店 2024-03-02 10:00\n消息']:
        p.fill('#conversation',text)
        p.click('#previewText')
        assert p.is_disabled('#acceptText'),text
    p.fill('#conversation','南店 昨天 23:58\n样品\n我 今天 00:01\n确认')
    p.fill('#baseDate','2026-01-01')
    p.click('#previewText')
    assert '2025-12-31 至 2026-01-01' in p.inner_text('#notice'),p.inner_text('#notice')
    p.fill('#baseDate','2024-03-01')
    assert p.is_disabled('#acceptText')
    p.fill('#conversation',raw)
    p.click('#previewText')
    click('我是 小助理')
    assert '2024-02-28 至 2024-03-01' in p.inner_text('#notice')
    click('确认导入')
    assert p.evaluate('snapshotData().data')==[['2024-02-28 23:50','南店','对方','样品两件'],['2024-02-29 00:04','南店','我','确认'],['2024-03-01 09:00','南店','对方','收到']]
    assert not errors,errors
    b.close()
