"""Expiry task reference survives rename, backup and work import without linking a different version."""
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
    from datetime import datetime
    p.clock.set_fixed_time(datetime.fromisoformat('2028-02-28T10:00:00+00:00'))
    p.evaluate("""()=>{
      const q=(deal,until,party='甲',more={})=>({party,deal,unit:'AUD',until,time:Date.now()-864000000,sentConfirmedAt:Date.now()-86400000,items:[['纸盒','2','2.00']],...more});
      profiles.set('静',{group:'客户',note:'',muted:true});
      profiles.set('友',{group:'家人',note:''});
      quoteHistory=[q('A','2028-02-28'),q('A','2028-04-30','甲',{sentConfirmedAt:undefined}),
       q('AB','2028-02-21'),q('C','2028-02-20'),q('D','2028-03-01'),q('E','2028-03-02'),
       q('F','2028-02-28','静'),q('G','2028-02-28','友'),q('H','2028-02-28','甲',{closed:'已成交'}),
       q('J','2028-02-28','甲',{sentConfirmedAt:undefined}),q('A','2028-02-29','乙'),
       q('K','2028-02-27'),q('K','2028-04-30')];render()
    }""")
    query('早报')
    badge=p.locator('#stats button').filter(has_text='近期报价到期')
    assert '4 单' in badge.inner_text()
    badge.click()
    out=p.locator('#expiryList')
    assert out.locator('article').count()==4
    assert '已过期 7 天' in out.inner_text() and '2 天后到期' in out.inner_text()
    assert '静' not in out.inner_text() and '友' not in out.inner_text()
    scope=p.get_by_label('有效期范围')
    scope.select_option('今天到期')
    assert '已发参考版 #1' in out.inner_text() and '新版未登记 · 有效至 2028-04-30' in out.inner_text()
    click('核对两版差异')
    assert '有效至 2028-02-28 → 2028-04-30' in out.inner_text()
    click('安排到期核实')
    assert p.input_value('#project')=='A' and p.input_value('#party')=='甲'
    assert p.input_value('#stage')=='需核实'
    p.fill('#subject','内部确认本周价格')
    click('保存事项')
    p.wait_for_selector('#editWork',state='hidden')
    query('早报')
    assert '3 单' in badge.inner_text()
    query('报价到期')
    scope.select_option('今天到期')
    click('查看核实事项')
    assert p.input_value('#subject')=='内部确认本周价格'
    p.fill('#subject','再次改名')
    click('保存事项')
    p.wait_for_selector('#editWork',state='hidden')
    assert p.evaluate("workItems[0].expiryRef.index===0 && quoteExpiry('2028-02-28').find(x=>x.index===0).job.subject==='再次改名'")
    p.evaluate("profiles.clear()")
    import secrets
    key=secrets.token_hex(16)
    with p.expect_download(timeout=12000) as dl:
        p.evaluate('k=>backup(k)',key)
    data=list(dl.value.path().read_bytes())
    def restore(compare):
        p.evaluate('([key,bytes,c])=>recover(key,new Blob([new Uint8Array(bytes)]),c)',[key,data,compare])
    p.evaluate('workItems=[]')
    restore(False)
    assert p.evaluate("quoteExpiry('2028-02-28').find(x=>x.index===0).job.subject==='再次改名'")
    p.evaluate("workItems[0].id=newId();workItems[0].subject='另一设备改名'")
    restore(True)
    assert '可补入 0 项' in p.text_content('#vaultHint')
    p.evaluate("workItems=[];quoteHistory[0].items[0][2]='3.00'")
    restore(True)
    assert '可补入 0 项' in p.text_content('#vaultHint')
    p.evaluate("quoteHistory[0].items[0][2]='2.00'")
    restore(True)
    click('补入临时视图')
    assert p.evaluate("workItems.length===1 && workItems[0].expiryRef.index===0")
    query('报价到期')
    scope.select_option('今天到期')
    click('查看核实事项')
    p.fill('#project','OTHER')
    click('保存事项')
    p.wait_for_selector('#editWork',state='hidden')
    assert p.evaluate("!workItems[0].expiryRef && !quoteExpiry('2028-02-28').find(x=>x.index===0).job")
    assert not errors,errors
    print('PASS rename twice, encrypted restore, same version merge, repeated and mismatched merge blocked, detach on order change')
    b.close()
