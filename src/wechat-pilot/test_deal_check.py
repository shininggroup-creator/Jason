"""Reconcile only visible quote signals and reopen after append."""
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
    data.append(['2026-12-02 09:14','甲','对方','订单A 改期到明天'])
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
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    query('商机金额')
    summary=p.locator('#dealSummary')
    def fold(label):
        return p.locator('#dealList summary').filter(has_text=label).first
    def check(n):
        fold('需核对 '+str(n)+' 条').click()
        click('已核对展开的线索')
        fold('需核对 '+str(n)+' 条').wait_for(state='detached')
    check(6)
    assert fold('需核对 1 条').count() and fold('已核对 5 条').count()
    assert '待核 AUD 3.30' in summary.inner_text()
    check(1)
    assert '待核 AUD' not in summary.inner_text() and 'AUD 16.50' in summary.inner_text()
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    query('商机金额')
    p.get_by_label('商机状态').select_option('已核线索')
    assert '1 单' in summary.inner_text()
    fold('已核对 6 条').click()
    click('更多变更原话')
    click('恢复已展开线索为待核')
    p.wait_for_selector('#dealSummary:has-text("0 单")')
    p.get_by_label('商机状态').select_option('变更待核')
    fold('需核对 6 条').click()
    click('更多变更原话')
    click('已核对展开的线索')
    p.wait_for_selector('#dealSummary:has-text("0 单")')
    click('关闭')
    p.click('#paste')
    p.check('#append')
    p.fill('#conversation','2026-12-02 09:03 甲：订单A 请重新报价，追加一件')
    p.click('#previewText')
    p.click('#acceptText')
    query('商机金额')
    assert '待核 AUD 3.30' in summary.inner_text()
    fold('需核对 1 条').click()
    assert '追加一件' in p.inner_text('#dealList') and fold('已核对 6 条').count()
    assert p.evaluate("""()=>{
      const q=quoteHistory[0],data=snapshotData().data;
      return validQuotes(quoteHistory,data)&&[[1,1],[99999],[5],[-1],[],['1']].every(checkedRows=>!validQuotes([{...q,checkedRows}],data))
          &&!validQuotes([{...q,deal:'B'}],data);
    }""")
    click('关闭')
    import secrets
    key=secrets.token_hex(20)
    with p.expect_download() as exported:
        p.evaluate('k=>backup(k)',key)
    buf=list(exported.value.path().read_bytes())
    p.evaluate('quoteHistory=[]')
    p.evaluate('([k,data])=>recover(k,new Blob([new Uint8Array(data)]))',[key,buf])
    query('商机金额')
    assert fold('需核对 1 条').count() and fold('已核对 6 条').count()
    assert not errors,errors
    b.close()
    print('PASS expanded only, counters, reload, undo, older appended signal, cross-order rejection')
