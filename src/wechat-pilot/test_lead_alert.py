"""Append an order cancellation after scheduling two real linked browser reminders."""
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
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    def query(t):
        p.fill('section input',t)
        p.press('section input','Enter')
    from datetime import datetime
    p.clock.set_fixed_time(datetime.fromisoformat('2026-12-02T10:00:00+10:00'))
    data=[['2026-12-01 08:00','甲','对方','订单 A1 请报价'],['2026-12-01 08:30','甲','对方','订单 A10 请报价']]
    p.locator('footer input').set_input_files(dict(name='test.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("1 位联系人")')
    p.evaluate("profiles.set('甲',{group:'客户',note:''})")
    query('商机')
    for i,code in enumerate(['A1','A10'],1):
        p.locator('#list article').filter(has_text=code+' 请报价').get_by_text('提醒我').click()
        p.fill('#when','2026-12-02T09:0'+str(i))
        p.click('#schedule button')
        p.wait_for_selector('#pending:text("'+str(i)+'")')
    before=p.evaluate('JSON.stringify(reminders)')
    def append(msg):
        p.click('#paste')
        p.fill('#conversation',msg)
        p.click('#previewText')
        p.click('#acceptText')
        p.wait_for_selector('#intake',state='hidden')
    append('2026-12-02 09:30 甲：订单 A1 取消采购')
    assert p.evaluate('JSON.stringify(reminders)')==before
    assert '#A10' in p.inner_text('#due') and '先核对提醒' in p.inner_text('#due'),p.inner_text('#due')
    assert p.locator('#agenda .deadline').count()==1
    p.locator('#due button').filter(has_text='先核对提醒').click()
    assert '同单后续' in p.inner_text('#toolBody') and '取消采购' not in p.inner_text('#toolBody')
    click('回到提醒')
    query('回访分级')
    assert '提醒待核' in p.inner_text('#list') and '安排回访' not in p.inner_text('#list'),p.inner_text('#list')
    click('核对关联提醒 1 条')
    assert 'A1 ·' in p.inner_text('#toolBody') and 'A10' not in p.inner_text('#toolBody')
    click('核对来源 #1')
    click('查看原往来')
    assert '取消采购' in p.inner_text('#list')
    query('早报')
    p.fill('#day','2026-12-01')
    p.dispatch_event('#day','change')
    assert p.locator('#agenda .deadline').count()==1
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    assert p.locator('#agenda .deadline').count()==1
    append('2026-12-02 09:40 甲：请不要再联系我')
    assert p.locator('#agenda .deadline').count()==2
    assert '甲' not in p.inner_text('#due')
    assert p.evaluate('JSON.stringify(reminders)')==before
    assert not errors,errors
    print('PASS linked reminder, append, separate orders, callback, date cutoff, reload and no-contact')
    b.close()
