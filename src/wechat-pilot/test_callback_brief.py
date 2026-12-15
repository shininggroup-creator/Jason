"""Brief callback queue and isolation of later correspondence."""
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
    def clock(t):
        p.clock.set_fixed_time(datetime.fromisoformat('2027-01-08T'+t+':00+10:00'))
    def query(q):
        p.fill('section input',q)
        p.press('section input','Enter')
    data=[['2027-01-08 09:00',n,'对方','早上好'] for n in '甲乙']
    p.locator('footer input').set_input_files(dict(name='test.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("2 位联系人")')
    p.evaluate("for(const name of contacts.keys())profiles.set(name,{group:'客户',note:''})")
    def make(name,subject,order,scope='工作',stage='待处理'):
        p.click('#newWork')
        p.fill('#subject',subject)
        p.fill('#party',name)
        p.fill('#project',order)
        p.select_option('#scope',scope)
        p.select_option('#stage',stage)
        p.select_option('#category','客户回访')
        click('保存事项')
        p.wait_for_selector('#editWork',state='hidden')
    clock('09:10')
    make('甲','先处理','A1')
    make('甲','后处理','B1')
    make('乙','同名订单','A1')
    make('甲','暂停安排','A1',stage='暂停')
    make('甲','个人安排','A1','家庭')
    p.evaluate("workItems[0].startAt='2027-01-08T09:20'")
    p.clock.set_fixed_time(datetime.fromisoformat('2027-01-09T12:00:00+10:00'))
    p.click('#paste')
    p.fill('#conversation','2027-01-08 09:13 甲：订单 A1 延期交货\n2027-01-08 10:00 甲：订单 B1 数量调整\n2027-01-09 10:00 甲：订单 A1 恢复原计划')
    p.click('#previewText')
    p.click('#acceptText')
    p.wait_for_selector('#intake',state='hidden')
    query('早报')
    def day(value):
        p.fill('#day',value)
        p.dispatch_event('#day','change')
    day('2027-01-07')
    assert '回访待核' not in p.inner_text('#stats')
    day('2027-01-08')
    click('回访待核 2 项')
    text=p.inner_text('#toolBody')
    assert '先处理' in text and '延期交货' in text and '报告日后' in text and '恢复原计划' not in text
    assert '编辑原回访' not in text
    assert p.evaluate('document.querySelector("#tool").scrollWidth<=document.querySelector("#tool").clientWidth')
    click('下一项待核回访')
    assert '数量调整' in p.inner_text('#toolBody') and '编辑原回访' in p.inner_text('#toolBody')
    p.get_by_label('切换待核回访').select_option(index=1)
    click('已核对展开的来信 1 条')
    p.wait_for_selector('#stats:has-text("回访待核 1 项")')
    click('下一项待核回访')
    click('已核对展开的来信 1 条')
    p.wait_for_selector('#toolBody:has-text("当前还有 0 项待核")')
    click('关闭')
    assert '回访待核' not in p.inner_text('#stats')
    day('2027-01-09')
    click('回访待核 1 项')
    assert '恢复原计划' in p.inner_text('#toolBody')
    click('已核对展开的来信 1 条')
    p.wait_for_selector('#toolBody:has-text("当前还有 0 项待核")')
    p.locator('#toolBody details summary').click()
    click('恢复已展开的来信 2 条')
    p.wait_for_selector('#stats:has-text("回访待核 1 项")')
    click('关闭')
    day('2027-01-08')
    click('回访待核 1 项')
    click('查看最新回访变化')
    assert '恢复原计划' in p.inner_text('#toolBody')
    click('编辑原回访')
    assert p.input_value('#subject')=='先处理'
    assert not errors,errors
    print('PASS callback brief, due first, selected date, navigation, current edit, progress and reversal')
    b.close()
