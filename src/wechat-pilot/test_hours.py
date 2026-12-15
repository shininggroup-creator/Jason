"""Check elapsed time without sensing user activity."""
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=browser.new_page(timezone_id='Australia/Brisbane',viewport={'width':375,'height':820})
    p.set_default_timeout(4000)
    errors=[]
    url='https://pilot.test/'
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('dialog',lambda d:d.accept())
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(s):
        p.get_by_role('button',name=s,exact=True).click()
    def make(name,start,end,stage):
        p.click('#newWork')
        p.fill('#subject',name)
        p.fill('#startAt',start)
        p.fill('#endAt',end)
        p.select_option('#stage',stage)
        click('保存事项')
        p.wait_for_selector('#editWork',state='hidden')
    def record(name,start,end,invalid=False):
        card=p.locator('article').filter(has_text=name)
        card.locator('summary').click()
        card.get_by_role('button',name='登记工时').click()
        p.fill('#spentFrom',start)
        p.fill('#spentUntil',end)
        click('记入工时')
        if invalid:
            assert '已有工时重叠' in p.inner_text('#toolBody')
            click('关闭')
            card.locator('summary').click()
        p.wait_for_selector('#tool',state='hidden')
    def report():
        click('时间分析')
        p.fill('#toolBody input','2025-05-01')
        p.dispatch_event('#toolBody input','change')
        return p.inner_text('#hoursReport')
    a='2025-04-30T23:00'
    b='2025-05-01T01:00'
    c='2025-05-01T00:30'
    d='2025-05-01T02:00'
    make('核价',a,b,'进行中')
    record('核价',a,b)
    record('核价',a,b,True)
    make('排期',c,d,'暂停')
    record('排期',c,d)
    assert '合计计划 60 分钟 · 实记 120 分钟' in report()
    assert '已扣重叠 30 分钟' in p.inner_text('#hoursReport')
    p.get_by_label('统计周期').select_option('近七天')
    assert '实记 180 分钟' in p.inner_text('#hoursReport')
    p.get_by_label('统计范围').select_option('家庭')
    assert '实记 0 分钟' in p.inner_text('#hoursReport')
    click('关闭')
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    p.fill('section input','事项')
    p.press('section input','Enter')
    assert '实记 120 分钟' in report()
    click('关闭')
    card=p.locator('article').filter(has_text='排期')
    card.locator('summary').click()
    card.get_by_role('button',name='登记工时').click()
    click('作废此段')
    p.wait_for_selector('#tool',state='hidden')
    assert '实记 60 分钟' in report()
    assert not errors,errors
    print('PASS: midnight clipping, same-owner overlaps, paused plan, scopes, persistence and void')
