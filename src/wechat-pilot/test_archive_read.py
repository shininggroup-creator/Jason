"""Archive reminder review and restore across saved sessions."""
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
    make('甲','完成事项','A1',stage='已完成')
    make('甲','未结束','B1')
    make('乙','另一人','A1',stage='已完成')
    p.clock.set_fixed_time(datetime.fromisoformat('2027-01-09T12:00:00+10:00'))
    p.click('#paste')
    p.fill('#conversation','2027-01-08 09:10 甲：订单 A1 同分钟延期\n2027-01-08 09:13 甲：订单 A1 延期交货\n2027-01-08 09:14 甲：订单 A1 付款调整\n2027-01-08 10:00 甲：订单 B1 数量调整')
    p.click('#previewText')
    p.click('#acceptText')
    p.wait_for_selector('#intake',state='hidden')
    p.click('#paste')
    p.fill('#conversation','2027-01-09 10:00 乙：订单 A1 取消订单')
    p.click('#previewText')
    p.click('#acceptText')
    p.wait_for_selector('#intake',state='hidden')
    query('早报')
    def day(value):
        p.fill('#day',value)
        p.dispatch_event('#day','change')
    day('2027-01-07')
    assert '归档后变化' not in p.inner_text('#stats')
    day('2027-01-08')
    click('归档后变化 1 单')
    p.wait_for_selector('#toolBody:has-text("延期交货")')
    click('已核实，无需跟进')
    assert '归档后变化' not in p.inner_text('#stats')
    click('恢复早报提醒')
    click('关闭')
    day('2027-01-09')
    click('归档后变化 2 单')
    click('已核实，无需跟进')
    click('继续核对 1 单')
    p.wait_for_selector('#toolBody:has-text("延期交货")')
    click('已核实，无需跟进')
    click('关闭')
    assert '归档后变化' not in p.inner_text('#stats')
    assert p.evaluate("""()=>{
      const w=workItems.find(x=>x.party==='乙'),data=snapshotData().data;
      const valid=ids=>validArchiveRead({...w,archiveRead:ids},data.length,data);
      return valid(w.archiveRead)&&!valid([0])&&!valid([data.length])&&!valid([...w.archiveRead,...w.archiveRead])&&
       !valid(workItems.find(x=>x.party==='甲'&&x.archiveRead).archiveRead);
    }""")
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    query('项目归档 A1')
    p.locator('#projectArchive summary').first.click()
    p.get_by_label('按来信类型筛选').select_option('早报已核实')
    click('恢复早报提醒')
    p.wait_for_selector('#toolBody:has-text("本机已保存")')
    click('关闭')
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    query('早报')
    day('2027-01-09')
    click('归档后变化 1 单')
    assert not errors,errors
    print('PASS archive review, restore, queue, identity validation and durable undo')
    b.close()
