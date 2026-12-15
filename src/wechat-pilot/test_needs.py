"""Review customer demand by exact order before creating a quote."""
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
    thread('甲','订单A 规格：蓝盒','订单A 数量 20箱','订单A 周五交货','>订单A 数量 99件','订单A 请报价','订单AB 数量 15箱','订单AB 数量改为 30箱','订单B 规格：小盒，数量10件','订单B 取消','订单C 和订单D 请报价','规格：无编号','订单X 麻烦马上付款 100元','订单A 数量 88箱','订单E 规格：绿盒，数量 18件','订单E 数量 20件？')
    thread('乙','订单A 规格：黄盒，数量 10件')
    thread('丙','订单A 请报价')
    thread('丁','订单A 规格：红盒，数量 10件')
    p.locator('footer input').set_input_files(dict(name='sample.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("4 位联系人")')
    p.evaluate("""profiles.set('乙',{group:'家人',note:''});profiles.set('丙',{group:'客户',note:'',muted:true});ignored.add(rows.find(r=>r.msg.includes('88箱')).i);render()""")
    query('查人 甲')
    p.locator('#profile').get_by_text('客户需求',exact=True).click()
    out=p.locator('#needList')
    assert '黄盒' not in out.inner_text() and '付款' not in out.inner_text() and '88箱' not in out.inner_text()
    assert out.get_by_text('编号待核实',exact=False).count()==2,out.inner_text()
    assert p.evaluate('document.querySelector("#tool").scrollWidth<=document.querySelector("#tool").clientWidth')
    def order(code):
        fill('按完整订单号筛选',code)
        assert out.locator('article').count()==1
    order('B')
    assert '按需求拟报价' not in out.inner_text()
    order('AB')
    out.locator('summary').click()
    p.wait_for_selector('#needList details:has-text("15箱")')
    assert '30箱' in out.inner_text()
    order('a')
    assert '周五交货' in out.inner_text() and '99件' not in out.inner_text()
    click('按需求拟报价')
    def value(label):
        return p.get_by_label(label,exact=True).input_value()
    assert value('客户代号')=='甲' and value('产品规格')=='蓝盒（每箱）'
    assert value('数量')=='20' and not value('单价') and not value('有效至')
    fill('单价','2.50')
    fill('有效至','2099-01-01')
    click('计算并预览')
    assert 'AUD 50.00' in p.inner_text('#offerResult')
    click('存为报价事项')
    assert p.input_value('#project')=='A' and p.input_value('#party')=='甲'
    click('保存事项')
    p.wait_for_selector('#editWork',state='hidden')
    query('查需求 甲')
    order('A')
    assert '核对在办事项' in out.inner_text()
    order('E')
    click('按需求拟报价')
    assert not value('数量')
    p.click('#toolClose')
    query('客户需求 乙')
    assert '暂无可核对' in p.inner_text('#toolBody')
    p.click('#toolClose')
    query('查需求 丙')
    assert '暂不联系' in out.inner_text() and '按需求拟报价' not in out.inner_text()
    p.click('#toolClose')
    query('查需求 丁')
    click('登记需求核实')
    assert p.input_value('#party')=='丁' and p.input_value('#stage')=='需核实'
    assert '红盒' not in p.input_value('#workNote')
    assert not errors,errors
    b.close()
