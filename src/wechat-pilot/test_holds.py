"""Respect incoming no-contact requests throughout the sample."""
import json
from datetime import datetime
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':860},timezone_id='Australia/Brisbane')
    p.set_default_timeout(3500)
    url='https://pilot.test/'
    errors=[]
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('dialog',lambda d:d.accept())
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(title):
        p.get_by_role('button',name=title,exact=True).click()
    p.clock.set_fixed_time(datetime.fromisoformat('2027-01-08T12:00:00+10:00'))
    def query(q):
        p.fill('section input',q)
        p.press('section input','Enter')
    data=[['2026-12-01 09:00',name,who,msg] for name,who,msg in [
        ('甲厂','对方','请不要再给我发消息。'),('乙厂','对方','退订酒店'),
        ('丙厂','我','请勿联系'),('丁厂','对方','退订！'),
        ('戊厂','对方','请别 再 联系我'),('己厂','对方','你好'),
        ('庚厂','对方','请勿打扰'),('辛厂','对方','别打电话，请文字回复')]]
    data.extend([['2027-01-08 08:00','日期参考','我','更新'],['2026-12-03 10:00','甲厂','对方','收到']])
    def load(data):
        p.locator('footer input').set_input_files(dict(name='test.json',mimeType='application/json',buffer=json.dumps(data).encode()))
        p.wait_for_selector('#source:has-text("9 位联系人")')
    load(data)
    p.evaluate("""()=>{
      for(const name of contacts.keys())profiles.set(name,{group:['庚厂','辛厂'].includes(name)?'供应商':'客户',
        muted:name==='己厂',interval:7,note:'蓝盒',birthday:'01-09'});
      render()
    }""")
    assert p.evaluate('Array.from(contactHolds.keys()).sort()')==sorted(['甲厂','丁厂','戊厂','庚厂'])
    query('近期问候')
    body=p.locator('#toolBody')
    for n in ['甲厂','丁厂','戊厂','己厂','庚厂']:
        assert n not in body.inner_text()
    for n in ['乙厂','丙厂','辛厂']:
        assert n in body.inner_text()
    click('关闭')
    query('回访分级')
    assert '乙厂' in p.inner_text('#list')
    for n in ['甲厂','丁厂','戊厂','己厂']:
        assert n not in p.inner_text('#list')
    query('找供应商 蓝盒')
    assert '辛厂' in body.inner_text() and '庚厂' not in body.inner_text()
    click('关闭')
    query('查人 辛厂')
    assert '不接电话' in p.inner_text('#profile') and not p.evaluate("contactHeld('辛厂')")
    query('查人 甲厂')
    assert '2026-12-01 · 来信含拒绝联系' in p.inner_text('#profile')
    assert '起草回复' not in p.text_content('#list')
    click('联系偏好')
    assert '正常联系设置不会覆盖' in body.inner_text()
    click('保存联系偏好')
    p.wait_for_selector('#tool',state='hidden')
    assert p.evaluate("contactHeld('甲厂')")
    p.evaluate("openDraft(contacts.get('甲厂')[0])")
    assert not p.is_visible('#draft')
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    assert p.evaluate("contactHeld('甲厂') && contactHeld('己厂') && !contactHeld('乙厂')")
    assert not errors,errors
    b.close()
    print('PASS no-contact holds across greeting, revisit, supplier, draft, preferences and reload')
