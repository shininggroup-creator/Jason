"""Notes after close must not hide late imports."""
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
    clock('09:20')
    make('甲','交付','A1',stage='未成交')
    def edit(stage,note):
        p.evaluate("beginWork(null,workItems.find(w=>w.subject==='交付'))")
        p.select_option('#stage',stage)
        p.fill('#workNote',note)
        click('保存事项')
        p.wait_for_selector('#editWork',state='hidden')
    clock('11:30')
    edit('未成交','补记内部讨论')
    clock('12:00')
    p.click('#paste')
    p.fill('#conversation','2027-01-08 09:15 甲：订单 A1 提前发货\n2027-01-08 09:25 甲：订单 A1 延期到周二\n2027-01-08 11:00 甲：订单 A1 调整数量')
    p.click('#previewText')
    p.click('#acceptText')
    p.wait_for_selector('#intake',state='hidden')
    def pending():
        return p.evaluate("closedUpdates('2027-01-08').flatMap(x=>x.rows.map(r=>r.at.slice(-5)))")
    assert pending()==['11:00','09:25'],pending()
    query('早报')
    p.fill('#day','2027-01-08')
    p.dispatch_event('#day','change')
    click('归档后变化 1 单')
    p.wait_for_selector('#toolBody:has-text("延期到周二")')
    assert '提前发货' not in p.inner_text('#toolBody') and '09:20' in p.inner_text('#toolBody')
    click('关闭')
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    assert pending()==['11:00','09:25']
    assert p.evaluate("""()=>{
     const w=workItems.find(w=>w.subject==='交付');
     return checkWork(w,rows.length)&&!checkWork({...w,archiveBoundary:{index:99,estimated:false}},rows.length)&&
      !checkWork({...w,archiveBoundary:null},rows.length)&&
      !nextCycle({...w,startAt:'2027-01-08T08:00',repeatCycle:'每天'}).archiveBoundary;
    }""")
    clock('12:15')
    edit('待处理','重新安排')
    assert not pending()
    clock('12:30')
    edit('已完成','完成第二次交付')
    assert not pending()
    assert p.evaluate("closedUpdates('2027-01-08').length===0")
    p.evaluate("delete workItems.find(w=>w.subject==='交付').archiveBoundary")
    clock('13:30')
    edit('已完成','旧记录补记')
    assert p.evaluate('''()=>{
      const w=workItems.find(w=>w.subject==='交付');
      return w.archiveBoundary.estimated&&localStamp(new Date(w.log[w.archiveBoundary.index].time)).endsWith('12:30')
    }''')
    assert not errors,errors
    print('PASS archive anchor: late import, notes, last member, reopen, repeat, durable and validation')
    b.close()
