"""Morning briefing counts affected quotes with matching date and current status."""
import json
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':812})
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
    def fill(t,v):
        p.get_by_label(t,exact=True).fill(v)
    data=[]
    def thread(name,*messages):
        for i,m in enumerate(messages):
            data.append(['2026-12-02 09:%02d'%i,name,'我' if m.startswith('>') else '对方',m.lstrip('>')])
    thread('甲','订单A 取消旧版','订单A 同时改期','订单A 取消','订单A 不要取消','订单A 请重新报价','>订单A 我方改期','订单AB 交货提前','订单A 和订单B 取消','订单A 密码变更取消','订单A 取消付款 100元','订单A 改期误判','订单A、B 提前','订单A 能否改期？')
    thread('乙','订单A 取消','订单A 改价','订单A 推迟')
    thread('家','订单A 取消','订单A 改价','订单A 推迟')
    thread('静','订单A 取消','订单A 改价','订单A 推迟')
    data.extend([["2026-12-03 09:20","甲","对方","订单A 次日取消"],["2026-12-03 10:00","甲","对方","订单B 次日改期"]])
    data.append(['2099-12-02 09:02','甲','对方','订单A 未来改价'])
    p.locator('footer input').set_input_files(dict(name='sample.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("4 位联系人")')
    p.evaluate("""()=>{
      profiles.set('家',{group:'家人',note:''});
      profiles.set('静',{group:'客户',muted:true,note:''});
      profiles.set('甲',{group:'客户',note:''});
      ignored.add(rows.find(r=>r.msg.includes('误判')).i);
      function entry(party,deal,unit='AUD'){
       return {party,deal,unit,time:new Date('2026-12-02T09:01:30').getTime(),until:'2099-12-31',items:[['盒','3','1.10']]}
      }
      quoteHistory=[entry('甲','A'),entry('甲','B'),entry('乙','A'),entry('家','A'),entry('静','A')];
      render()
    }""")
    query('早报')
    def day(date):
        p.locator('#day').fill(date)
        p.locator('#day').dispatch_event('change')
    badge=p.locator('#stats button').filter(has_text='报价变更待核')
    day('2026-12-01')
    assert not badge.count()
    day('2026-12-02')
    assert badge.inner_text()=='报价变更待核 1 单'
    badge.click()
    assert p.get_by_label('商机状态').input_value()=='变更待核'
    group=p.locator('#dealList article')
    assert group.count()==1
    group.locator('summary').first.click()
    assert '报告日后' in group.inner_text() and '次日' not in group.text_content()
    assert not group.locator('button').count()
    click('查看最新待核变化')
    assert group.count()==2
    assert '次日取消' in group.first.text_content()
    click('关闭')
    day('2026-12-03')
    assert badge.inner_text()=='报价变更待核 2 单'
    badge.click()
    group.last.locator('summary').first.click()
    click('已核对展开的线索')
    assert group.count()==1
    assert badge.inner_text()=='报价变更待核 1 单'
    group.first.locator('summary').first.click()
    click('更多变更原话')
    click('已核对展开的线索')
    assert '没有待核变化' in p.inner_text('#dealSummary')
    click('关闭')
    assert not badge.count()
    query('商机金额')
    group.first.locator('summary').first.click()
    click('恢复已展开线索为待核')
    click('关闭')
    assert badge.inner_text()=='报价变更待核 1 单'
    query('晚报')
    assert not badge.count()
    assert not errors,errors
    b.close()
    print('PASS quote changes in brief, cutoff, current drilldown, no historical action, unique count, refresh and undo')
