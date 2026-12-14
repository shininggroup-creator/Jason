"""Choose own speaker on explicit two-alias import, preserving all original text."""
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
    raw='南店 2026-01-03 09:12\n样品两件\n小助理 2026-01-03 09:13\n南店：已确认\n周三发货\n南店 2026-01-03 09:15\n收到'
    p.get_by_label('微信文字',exact=True).fill(raw)
    click('预览微信消息')
    click('转到多行核对')
    assert p.is_disabled('#acceptText')
    assert p.locator('#speakerChoice button').count()==2
    click('我是 南店')
    assert '我方 2 条' in p.inner_text('#notice')
    click('我是 小助理')
    assert '我方 1 条' in p.inner_text('#notice')
    assert p.input_value('#conversation')==raw
    assert p.evaluate("document.querySelector('#intake').scrollWidth<=document.querySelector('#intake').clientWidth")
    click('确认导入')
    assert p.evaluate('snapshotData().data')==[['2026-01-03 09:12','南店','对方','样品两件'],['2026-01-03 09:13','南店','我','南店：已确认\n周三发货'],['2026-01-03 09:15','南店','对方','收到']]
    click('粘贴对话')
    def preview(text):
        p.fill('#conversation',text)
        click('预览')
    sample='09:20 小助理：已发出\n09:21 南店：好的'
    for extra in ['\n09:30 北店：另一家','\n09:24 我：补充','\n25:01 南店：错误']:
        preview(sample+extra)
        assert not p.locator('#speakerChoice button').count() and p.is_disabled('#acceptText')
    preview(sample)
    assert p.locator('#speakerChoice .face').count()==1
    click('我是 小助理')
    assert '追加' in p.inner_text('#notice')
    assert p.locator('#sampleRows .identity strong').inner_text()=='南店'
    p.fill('#conversation',sample+'！')
    assert not p.locator('#speakerChoice button').count() and p.is_disabled('#acceptText')
    click('预览')
    assert p.is_disabled('#acceptText')
    click('我是 小助理')
    click('同名不同人')
    assert '新联系人' in p.inner_text('#notice')
    click('确认导入')
    assert p.evaluate("contacts.size===2&&!contacts.has('小助理')&&contacts.has('南店 · 2')")
    click('粘贴对话')
    p.check('#blockMode')
    preview('助理\n2026/1/2 09:12\n消息\n南店\n2026/1/2 09:13\n确认')
    click('我是 助理')
    assert '我方 1 条' in p.inner_text('#notice') and not p.is_disabled('#acceptText')
    assert not errors,errors
    b.close()
