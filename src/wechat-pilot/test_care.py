"""Fictional contact preferences, leap-day adjustment and contact suppression."""
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':375,'height':820},timezone_id='Australia/Brisbane')
    p.set_default_timeout(4000)
    url='https://pilot.test/'
    errors=[]
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('dialog',lambda d:d.accept())
    p.clock.install(time=1803772800)
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    def query(t):
        p.fill('section input',t)
        p.press('section input','Enter')
    assert p.evaluate("nextOccasion('02-29','2028-02-01')")=='2028-02-29'
    assert p.evaluate("nextOccasion('02-29','2027-03-01')")=='2028-02-29'
    query('查人 林岚')
    click('联系偏好')
    p.get_by_label('常用称呼').fill('林经理')
    p.get_by_label('生日',exact=True).fill('02-30')
    click('保存联系偏好')
    assert '有效月日' in p.inner_text('#toolBody')
    p.get_by_label('生日',exact=True).fill('02-29')
    click('保存联系偏好')
    p.wait_for_selector('#tool',state='hidden')
    p.fill('#profile input','包装设计')
    click('更新档案')
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    query('近期问候')
    assert '2027-02-28（闰日调整）' in p.inner_text('#toolBody')
    click('拟问候')
    assert p.input_value('#draft').startswith('林经理，生日快乐')
    click('关闭')
    query('查人 陈舟')
    p.click('.actions summary')
    click('起草回复')
    assert '林经理' not in p.input_value('#draft')
    click('关闭')
    query('查人 林岚')
    click('联系偏好')
    p.get_by_label('联系状态').select_option('1')
    click('保存联系偏好')
    p.wait_for_selector('#tool',state='hidden')
    assert '暂不联系' in p.inner_text('#profile')
    assert not p.locator('#list').get_by_text('起草回复',exact=True).count()
    query('近期问候')
    assert '重要日期 0' in p.inner_text('#toolBody')
    click('关闭')
    query('回访 1')
    assert '林岚' not in p.inner_text('#list')
    assert not errors,errors
    print('PASS: preference retention, leap date, draft isolation, suppression and follow-up list')
