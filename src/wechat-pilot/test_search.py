"""Command discovery by typing, keyboard, plain search and a cross-midnight task."""
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':800},timezone_id='Australia/Brisbane')
    p.set_default_timeout(4500)
    url='https://pilot.test/'
    errors=[]
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('dialog',lambda d:d.accept())
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    box=p.locator('section input')
    p.click('#suggestButton')
    assert p.is_visible('#suggestions')
    box.press('Escape')
    assert not p.is_visible('#suggestions') and p.is_visible('main')
    box.fill('报价')
    p.get_by_role('option',name='搜索原文「报价」').click()
    assert '报价' in p.inner_text('#list')
    box.fill('报价')
    box.press('ArrowDown')
    box.press('Enter')
    assert '报价后续' in p.inner_text('#title')
    box.fill('PDF')
    p.get_by_role('option',name='拟报价单').click()
    assert '报价与合同' in p.inner_text('#toolTitle')
    p.click('#toolClose')
    p.click('#newWork')
    p.fill('#subject','跨日跟进')
    p.select_option('#scope','家庭')
    today,tomorrow=p.evaluate("""()=>[0,1].map(n=>{let d=new Date();d.setDate(d.getDate()+n);return localStamp(d).slice(0,10)})""")
    p.fill('#startAt',today+'T23:00')
    p.fill('#endAt',tomorrow+'T01:00')
    p.click('#workForm button[type=submit]')
    p.wait_for_selector('#editWork',state='hidden')
    box.fill('明天')
    box.press('ArrowDown')
    box.press('Enter')
    assert '跨日跟进' in p.inner_text('#toolBody')
    p.get_by_label('安排范围').select_option('仅工作')
    assert '跨日跟进' not in p.inner_text('#toolBody')
    p.get_by_label('安排范围').select_option('仅家庭')
    assert '跨日跟进' in p.inner_text('#toolBody')
    p.get_by_text('添加当天事项',exact=True).click()
    assert p.input_value('#startAt')==tomorrow+'T09:00'
    assert p.input_value('#scope')=='家庭'
    assert not errors,errors
    print('PASS: typeahead, keyboard, literal search, cross-day schedule, scope and date')
