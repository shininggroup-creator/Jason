"""Check travel suggestions against private commitments and client preferences."""
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':375,'height':812},timezone_id='Australia/Brisbane')
    p.set_default_timeout(4500)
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
    def save():
        click('保存事项')
        p.wait_for_selector('#editWork',state='hidden')
    p.click('#newWork')
    p.fill('#subject','家庭私事')
    p.select_option('#scope','家庭')
    p.fill('#startAt','2035-01-01T09:00')
    p.fill('#endAt','2035-01-01T10:00')
    save()
    query('出差 深圳')
    p.get_by_label('行程日期').fill('2035-01-01')
    assert '家庭私事' not in p.inner_text('#toolBody')
    assert '陈舟' not in p.inner_text('#travelList')
    assert p.get_by_label('建议时段').input_value()=='2035-01-01T10:30'
    click('安排拜访 林岚')
    assert p.input_value('#party')=='林岚' and p.input_value('#endAt')=='2035-01-01T11:30'
    save()
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    query('事项')
    click('行程 · 深圳')
    assert '已有拜访 · 10:30' in p.inner_text('#travelList')
    assert p.get_by_label('建议时段').input_value()=='2035-01-01T13:00'
    with p.expect_download() as dl:click('导出当日日历')
    text=dl.value.path().read_text()
    assert '林岚' in text and '家庭私事' not in text
    click('关闭')
    query('查人 林岚')
    click('联系偏好')
    p.get_by_label('联系状态').select_option('1')
    click('保存联系偏好')
    p.wait_for_selector('#tool',state='hidden')
    query('出差 深圳')
    assert '同城联系人 0 位' in p.inner_text('#travelList')
    assert not errors,errors
    print('PASS: travel windows, private exclusion, booking, lunch break, reminder export, muted contact')
