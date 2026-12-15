"""Verify purchase signals, contact boundaries and order-specific decisions."""
import json
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':800})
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
    data=[]
    def add(name,*messages):
        for i,msg in enumerate(messages):
            data.append(['2026-12-01 08:%02d'%i,name,'对方',msg])
    add('同人','订单 A1 请报价','订单 A10 请报价','订单 A1 取消采购','订单 A10 起订量多少？')
    add('供应','我们是厂家，欢迎询价','给您报价，欢迎采购')
    add('拒联','我想采购茶具','请不要再联系我')
    add('亲友','我想买纸箱')
    add('静音','我想买纸箱')
    add('暂停','我想买家具','暂缓采购')
    add('再开','订单 D3 求购纸箱','订单 D3 不需要了','订单 D3 我想重新询价')
    add('完成','订单 X2 需要采购台灯','订单 X2 已下单')
    add('转述','客户说想买台灯')
    add('反问','订单 T6 我想买耳机','订单 T6 是否取消？')
    add('风险','想买纸箱，马上付款')
    add('误判','订单 K1 请报价','订单 K1 我想采购纸盒')
    add('多笔','订单 J1 和订单 J2 请报价')
    add('个人','想买纸盒','我想买水杯')
    add('否定','我不想买电脑')
    add('询问','需要采购吗？')
    data.append(['2026-12-01 09:10','我方','我','我想买灯'])
    p.locator('footer input').set_input_files(dict(name='test.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("17 位联系人")')
    p.evaluate("""profiles.set('亲友',{group:'朋友',note:''});profiles.set('静音',{group:'未分类',note:'',muted:true});
      ignored.add(rows.find(r=>r.name==='误判').i);render()""")
    click('找人')
    click('潜在客户')
    cards=p.locator('#list article')
    def check():
        text=p.inner_text('#list')
        assert cards.count()==5,text
        assert '订单 A10 起订量' in text and '订单 A10 请报价' not in text
        assert '同人' in text and '反问' in text and '再开' in text and '个人' in text
        assert '订单 A10 最近一条' in text and '无明确单号' in text
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
    check()
    query('潜客')
    check()
    query('汇总 我的承诺、商机')
    click('商机 · 5')
    check()
    assert '5 条' in p.evaluate("quickVoiceResult('商机').result")
    p.evaluate("rows.find(r=>r.name==='同人'&&r.msg.includes('起订量')).done=true; render()")
    assert cards.count()==4 and '同人' not in p.inner_text('#list')
    query('查人 供应')
    assert '欢迎询价' in p.inner_text('#list')
    assert not errors,errors
    print('PASS buyer lead review, separate orders, reopening, holds, source history and counts')
    b.close()
