"""Local confirmation of matching commitment evidence, dates and undo."""
import json
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

APP=Path(__file__).with_name("Secretary.html")
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=shutil.which('chromium'))
    context=browser.new_context(timezone_id='Australia/Brisbane')
    p=context.new_page()
    p.set_default_timeout(5000)
    p.route('https://pilot.test/',lambda r:r.fulfill(path=APP, content_type='text/html'))
    p.on('dialog',lambda d:d.accept())
    failures=[]
    p.on('pageerror',lambda e: failures.append(str(e)))
    p.on('request',lambda r: failures.append(r.url) if r.url!='https://pilot.test/' else None)
    def load():
        p.goto('https://pilot.test/')
        p.wait_for_selector('#status:not(:empty)')
    def submit(q):
        p.fill('section input',q)
        p.press('section input','Enter')
    def upload(data):
        p.locator('footer input[type=file]').set_input_files(dict(name='case.json',mimeType='application/json',buffer=json.dumps(data).encode()))
        p.wait_for_selector('#source:text("本地导入")')
    def save():
        p.click('#storage summary')
        p.click('#save')
        p.wait_for_selector('#source:text("自动保存")')
    def by_text(text):
        return p.locator('article').filter(has_text=text)
    def clickid(card,label):
        card.get_by_role('button',name=label,exact=True).click()
    load()
    data=[]
    def msg(t,s,who='我',name='甲'):
        data.append(['2026-12-'+t,name,who,s])
    msg('01 08:00','订单A 我明天寄样')
    msg('01 08:01','订单A 我后天发货')
    msg('01 08:02','订单B 我明天寄样')
    msg('01 08:03','订单A 我明天寄样','对方')
    msg('01 08:04','订单C 我明天发合同','对方')
    msg('01 08:05','订单D 我明天发货')
    msg('01 08:06','订单F 我明天寄样')
    msg('01 08:07','我明天发图纸')
    msg('02 09:00','订单A 样品已寄出')
    msg('02 09:01','订单A 发货改到后天')
    msg('02 09:02','订单B 样品已寄出','对方')
    msg('02 09:03','订单C 合同取消','对方')
    msg('02 09:04','订单D 已确认明天发货')
    msg('02 09:05','订单F 样品已寄出','我','乙')
    msg('02 09:06','订单F 样品还没寄出')
    msg('02 09:07','订单F 样品已经寄出了吗？')
    msg('02 09:08','订单F/G 样品已寄出')
    msg('02 09:09','图纸已经发出')
    msg('02 09:10','订单A 我刚寄出了样品')
    upload(data)
    save()
    submit('早报')
    p.fill('#day','2026-12-01')
    assert '有完成表述' not in p.inner_text('#list')
    submit('我的承诺')
    assert p.locator('#list article').count()==6,p.inner_text('#list')
    assert '有完成表述' in by_text('订单A 我明天寄样').inner_text()
    assert '候选日期 2026-12-04' in by_text('订单A 我后天发货').inner_text()
    assert p.get_by_text('核对后续 2 条',exact=True).count()==1,p.inner_text('#list')
    p.get_by_text('核对后续 2 条',exact=True).click()
    assert p.locator('#list article').count()==2
    p.get_by_text('预填新日期',exact=True).click()
    assert p.input_value('#startAt')=='2026-12-04T09:00'
    p.keyboard.press('Escape')
    sample=by_text('订单A 我明天寄样')
    clickid(sample,'提醒我')
    p.click('#tomorrow')
    p.click('#schedule button')
    p.wait_for_selector('#pending:text("1")')
    sample.locator('select').select_option('已兑现')
    p.wait_for_selector('#pending:text("0")')
    submit('对方承诺')
    assert '有完成表述' not in p.inner_text('#list')
    assert '有取消表述' in by_text('订单C 我明天发合同').inner_text()
    by_text('订单C 我明天发合同').locator('select').select_option('已取消')
    p.wait_for_selector('#list article:has-text("订单C")',state='hidden')
    load()
    submit('已处理')
    assert '已取消' in by_text('订单C 我明天发合同').text_content()
    assert '已兑现' in sample.text_content()
    assert p.evaluate("""() => {
      const d=snapshotData();
      const state=unpack(encoder.encode(JSON.stringify({...d,ignored:[...ignored],profiles:[...profiles],follow:[...follow]})));
      return state.events.filter(e=>['已兑现','已取消'].includes(e.state)).length;
    }""")==2
    clickid(sample,'撤销')
    p.wait_for_selector('#pending:text("1")')
    assert not failures,failures
    browser.close()
