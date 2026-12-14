"""Quote change evidence and manual reconciliation."""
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
    query('商机金额')
    summary=p.locator('#dealSummary')
    assert 'AUD 16.50 · 其中变更待核 AUD 3.30' in summary.inner_text(),summary.inner_text()
    p.get_by_label('商机状态').select_option('变更待核')
    assert '1 单' in summary.inner_text()
    box=p.locator('#dealList article')
    box.locator('summary').first.click()
    body=box.inner_text()
    for word in ['需核对 5 条','同分钟顺序未定','取消或恢复','疑问、否定或条件','请重新报价','能否改期','交期变化']:
        assert word in body,body
    for word in ['取消旧版','我方','订单AB','和订单','密码','付款','误判','未来','、B']:
        assert word not in body,body
    click('登记商机核实')
    assert p.input_value('#project')=='A' and p.input_value('#party')=='甲'
    assert p.input_value('#stage')=='需核实' and '能否改期' not in p.input_value('#workNote')
    click('保存事项')
    p.wait_for_selector('#editWork',state='hidden')
    query('商机金额')
    box.first.locator('summary').first.click()
    assert '查看在办核实' in box.first.inner_text()
    box.first.get_by_text('标记已取消').click()
    assert '其中变更待核' not in summary.inner_text() and 'AUD 13.20' in summary.inner_text()
    assert not errors,errors
    b.close()
    print('PASS same-order evidence, time, privacy, ambiguity, risk subtotal, task reuse and manual cancellation')
