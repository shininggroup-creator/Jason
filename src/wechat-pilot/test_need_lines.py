"""Multi-line buyer requests, manual rates, rejection and downstream quote."""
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
    assert p.evaluate(r'''()=>{
        const make=n=>({order:'A',latest:new Map(),history:[{msg:'订单A '+Array.from({length:n},(_,i)=>'规格：样品X'+i+'，数量 10个').join('；')}]});
        return needLines(make(30)).length===30 && !needLines(make(31));
    }''')
    spec='规格：蓝盒，数量 20箱；品名：小袋，数量 8件'
    thread('甲','订单A '+spec+'，请报价','订单B '+spec.replace('小袋','蓝盒'),
           '订单C '+spec.replace('8件','8桶'),'订单D '+spec+'？',
           '订单E '+spec,'订单E 数量改为 12箱',
           '订单F '+spec+'；规格：纸张，数量3张',
           '订单G '+spec+'；请取消','订单H '+spec.replace('8件','8.5件'))
    thread('乙','订单A 规格：独立商品，数量12个\n规格：样板，数量5套')
    p.locator('footer input').set_input_files(dict(name='sample.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("2 位联系人")')
    def order(code,name='甲'):
        query('查需求 '+name)
        fill('按完整订单号筛选',code)
        assert p.locator('#needList article').count()==1
        return p.inner_text('#needList')
    def value(label):
        return p.get_by_label(label,exact=True).input_value()
    for code in ['B','C','D','E','H']:
        assert '未能完整匹配' in order(code)
        click('按需求拟报价')
        assert not value('产品规格') and not value('数量')
        assert not p.get_by_label('第 2 行规格').count()
        click('关闭')
    assert '按需求拟报价' not in order('G')
    click('关闭')
    assert '识别到 2 行' in order('A','乙')
    click('按需求拟报价')
    assert value('产品规格')=='独立商品（每个）'
    click('关闭')
    assert '识别到 3 行' in order('F')
    click('按需求拟报价')
    assert value('客户代号')=='甲' and value('商机单号（选填）')=='F'
    assert value('产品规格')=='蓝盒（每箱）' and value('数量')=='20'
    assert value('第 2 行规格')=='小袋（每件）' and value('第 2 行数量')=='8'
    assert value('第 3 行规格')=='纸张（每张）'
    assert not any(value(x) for x in ['单价','第 2 行单价','第 3 行单价','有效至'])
    fill('有效至','2099-12-01')
    fill('单价','2.50')
    click('计算并预览')
    assert '第 2 行' in p.inner_text('#offerResult')
    fill('第 2 行单价','0.21')
    fill('第 3 行单价','1.11')
    click('计算并预览')
    assert 'AUD 55.01' in p.inner_text('#offerResult')
    fill('第 2 行数量','9')
    assert not p.inner_text('#offerResult')
    click('计算并预览')
    assert 'AUD 55.22' in p.inner_text('#offerResult')
    click('保存报价版本')
    assert p.evaluate("quoteHistory.at(-1).items[1].join('|')==='小袋（每件）|9|0.21'")
    assert p.evaluate('document.querySelector("#tool").scrollWidth<=document.querySelector("#tool").clientWidth')
    assert not errors,errors
    print('PASS grouped order items, ambiguous quantities, price checks, recalculation, quote history and narrow viewport')
    b.close()
