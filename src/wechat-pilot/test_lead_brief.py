"""Verify lead suppression, day boundary and independent signals across views."""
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
    data=[
        ['2026-12-01 08:01','甲','对方','订单 A1 我想买样品'],
        ['2026-12-01 08:02','甲','对方','订单 A10 请报价'],
        ['2026-12-01 08:03','乙','对方','订单 B1 想采购灯，运费多少？'],
        ['2026-12-01 08:04','丙','对方','订单 C1 我想采购灯，尾款未到账'],
        ['2026-12-01 08:05','丁','对方','订单 D1 我想采购灯，我明天寄样'],
        ['2026-12-01 08:06','戊','对方','我想采购茶叶'],
        ['2026-12-02 08:01','甲','对方','订单 A1 取消'],
        ['2026-12-02 08:02','乙','对方','订单 B1 需要采购新款灯'],
        ['2026-12-02 08:03','丙','对方','订单 C1 取消'],
        ['2026-12-02 08:04','丁','对方','订单 D1 取消'],
        ['2026-12-02 08:05','戊','对方','请不要再联系我'],
    ]+[['2026-12-01 07:00','供货%02d'%i,'对方','欢迎询价，现货供应'] for i in range(21)]
    p.locator('footer input').set_input_files(dict(name='test.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("26 位联系人")')
    query('早报')
    assert p.locator('#stats').get_by_role('button',name='商机 2',exact=True).is_visible()
    click('查看未推荐询价 23 条')
    assert '现货供应' not in p.inner_text('#toolBody')
    click('更多原因')
    assert p.locator('#toolBody article').count()==23
    assert '同单后续' in p.inner_text('#toolBody') and '暂停联系' in p.inner_text('#toolBody')
    p.locator('#toolBody').get_by_role('button',name='甲',exact=True).click()
    assert '订单 A1 我想买样品' in p.inner_text('#list')
    query('早报')
    p.fill('#day','2026-12-01')
    p.dispatch_event('#day','change')
    assert p.locator('#stats').get_by_role('button',name='商机 4',exact=True).is_visible()
    assert '查看未推荐询价 22 条' in p.inner_text('#stats')
    deals=p.locator('#stats').get_by_role('button',name='商机 4',exact=True)
    deals.click()
    assert p.locator('#list article').count()==3 and '共 4 条' in p.inner_text('#info')
    p.click('#more')
    assert deals.get_attribute('aria-pressed')=='true' and p.locator('#list article').count()==4
    assert '订单 A1 我想买样品' in p.inner_text('#list')
    assert '现货供应' not in p.inner_text('#list')
    deals.click()
    assert deals.get_attribute('aria-pressed')=='false'
    query('待办')
    text=p.inner_text('#list')
    assert '订单 A1 我想买样品' not in text and '订单 A10 请报价' in text
    assert '现货供应' not in text and '我想采购茶叶' not in text
    assert '运费多少' in text and '同单另有较新请求' in text
    assert '风险核对线索' in text and '对方承诺线索' in text,text
    assert '5 条' in p.evaluate("quickVoiceResult('待办').result")
    query('晚报')
    p.fill('#day','2026-12-01')
    p.dispatch_event('#day','change')
    assert p.locator('#list article').count()==27
    p.evaluate("profiles.set('甲',{group:'朋友',note:''});render()")
    query('早报')
    assert p.locator('#stats').get_by_role('button',name='商机 2',exact=True).is_visible()
    query('待办')
    assert '订单 A10 请报价' in p.inner_text('#list')
    query('商机')
    assert '订单 A10 请报价' not in p.inner_text('#list')
    assert not errors,errors
    print('PASS brief, date boundary, suppression audit, pagination, follow-up, safety and voice')
    b.close()
