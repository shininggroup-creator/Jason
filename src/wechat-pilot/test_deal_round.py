"""Keep buyer change requests visible across drafts within an open sales round."""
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
    p.clock.set_fixed_time(datetime.fromisoformat('2027-02-05T10:00:00+00:00'))
    messages=[['2027-02-01 08:59','甲','对方','订单A 改价过早'],
              ['2027-02-01 09:00','甲','对方','订单A 暂缓发货'],
              ['2027-02-02 12:00','甲','对方','订单A 数量改为20箱'],
              ['2027-02-02 12:01','甲','对方','订单AB 取消其他单'],
              ['2027-02-02 12:02','乙','对方','订单A 取消其他客户'],
              ['2027-02-02 12:05','甲','我','订单A 改期回复'],
              ['2027-02-04 11:00','甲','对方','订单A 请重新报价']]
    p.locator('footer input').set_input_files(dict(name='sample.json',mimeType='application/json',buffer=json.dumps(messages).encode()))
    p.wait_for_selector('#source:has-text("2 位联系人")')
    p.evaluate("""()=>{
     for(const n of ['甲','乙'])profiles.set(n,{group:'客户',note:''});
     const time=new Date('2027-02-01T09:00:40').getTime();
     const first={party:'甲',deal:'A',unit:'AUD',items:[['纸盒','10','1.00']],until:'2099-01-01',time};
     quoteHistory=[{...first,sentConfirmedAt:time+60000},{...first,time:new Date('2027-02-03T11:00').getTime()}];
     render()
    }""")
    query('早报')
    badge=p.locator('#stats button').filter(has_text='报价变更待核')
    p.fill('#day','2027-02-02')
    assert not badge.count()
    p.fill('#day','2027-02-04')
    badge.click()
    box=p.locator('#dealList article')
    assert box.count()==1
    box.locator('summary').first.click()
    text=box.inner_text()
    assert '需核对 3 条' in text and '数量改为20箱' in text and '同分钟顺序未定' in text and '新稿前' in text,text
    assert all(x not in text for x in ['过早','其他单','其他客户','改期回复'])
    click('已核对展开的线索')
    assert not badge.count()
    click('关闭')
    def revise(price):
        query('拟报价单')
        for label,value in [('商机单号（选填）','A'),('客户代号','甲'),('产品规格','纸盒'),('数量','20'),('单价',price),('有效至','2099-01-01')]:
            fill(label,value)
        click('计算并预览')
        click('保存报价版本')
        click('关闭')
        query('商机金额')
    revise('1.20')
    assert '已核对 3 条' in box.inner_text()
    box.locator('summary').first.click()
    click('恢复已展开线索为待核')
    assert '需核对 3 条' in box.inner_text()
    click('登记此版已发')
    assert '需核对 3 条' in box.inner_text()
    click('标记已取消')
    assert '需核对' not in box.inner_text()
    click('关闭')
    revise('1.25')
    assert '需核对' not in box.inner_text()
    assert '已发参考版' not in box.inner_text()
    assert p.evaluate('!quoteHistory.at(-1).checkedRows && dealWindows().size===0')
    assert not errors,errors
    print('PASS early buyer changes, date cutoff, separate customers and orders, check retention, undo and new round')
    b.close()
