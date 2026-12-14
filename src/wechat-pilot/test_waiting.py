"""Outbound question review, cutoff, contact and order isolation."""
import json
from pathlib import Path
import shutil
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
    data=[]
    def thread(name,*messages):
        for i,m in enumerate(messages):
            data.append(['2026-12-02 09:%02d'%i,name,'我' if m.startswith('>') else '对方',m.lstrip('>')])
    thread('甲','>订单A 交期和运费？','订单A 运费十元','订单B 后天发货','>订单C 库存够吗？','订单C 收到','>订单D 价格多少？','订单D 取消')
    thread('乙','>订单A 交期？','订单A 明天发货','>订单B 样品寄了吗？','>订单J 交期？','型号J 交期确认')
    thread('丙','>订单F 规格？','订单F 规格稍后回复','>订单A/B 交期？','订单A 明天发货')
    thread('丁','>订单G 有发票吗？')
    thread('戊','>订单W 价格？','价格还没定')
    thread('己','>订单P 交期？','订单P 交期明天')
    data.append(['2026-12-07 08:20','乙','对方','订单B 样品已寄出'])
    data.append(['2026-12-08 09:00','甲','对方','订单A 后天发货'])
    p.locator('footer input').set_input_files(dict(name='sample.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("6 位联系人")')
    p.evaluate("""profiles.set('丁',{group:'家人',note:''});profiles.set('戊',{group:'客户',note:'',muted:true});ignored.add(rows.find(r=>r.name==='己').i);render()""")
    def query():
        p.fill('section input','等谁回复')
        p.press('section input','Enter')
    query()
    out=p.locator('#waitingList')
    def card(s):
        return out.locator('article').filter(has_text=s)
    day=p.get_by_label('资料截止日')
    def change(d):
        day.fill(d)
        day.dispatch_event('change')
    change('2026-12-06')
    assert '丁' not in out.inner_text()
    assert '部分话题有回话' in card('甲 · 订单 A').inner_text(),out.inner_text()
    assert '待核对话题 · 交期' in card('甲 · 订单 A').inner_text()
    assert '订单B 后天发货' not in out.inner_text()
    assert '答复待核实' in card('订单 C').inner_text()
    assert '有取消表述' in out.locator('article').first.inner_text()
    assert '有同题回话' in card('乙 · 订单 A').inner_text()
    assert '有无编号回话' in card('乙 · 订单 J').inner_text()
    assert '答复待核实' in card('丙 · 订单 F').inner_text()
    assert '编号待核实' in card('订单A/B').inner_text()
    assert '未见回复' in card('己 · 订单 P').inner_text()
    assert '登记核对' not in card('戊').inner_text()
    change('2026-12-08')
    assert '有同题回话' in card('甲 · 订单 A').inner_text()
    assert '有同题回话' in card('乙 · 订单 B').inner_text()
    p.get_by_label('等待筛选').select_option('三天以上待核对')
    assert '订单 D' not in out.inner_text() and '提问后 6 天' in out.inner_text()
    assert p.evaluate('document.querySelector("#tool").scrollWidth<=document.querySelector("#tool").clientWidth')
    card('己 · 订单 P').get_by_text('登记核对').click()
    assert p.input_value('#stage')=='等对方' and p.input_value('#project')=='P'
    p.get_by_role('button',name='保存事项').click()
    p.wait_for_selector('#editWork',state='hidden')
    query()
    assert card('己 · 订单 P').count()==1
    p.get_by_label('等待筛选').select_option('已登记')
    assert out.locator('article').count()==1
    card('己 · 订单 P').get_by_text('核对已有事项').click()
    p.select_option('#stage','已完成')
    p.get_by_role('button',name='保存事项').click()
    p.wait_for_selector('#editWork',state='hidden')
    query()
    assert '己 · 订单 P' not in out.inner_text()
    p.click('#toolClose')
    p.fill('section input','新建事项')
    p.press('section input','Enter')
    p.fill('#subject','核对包装清单')
    p.select_option('#stage','等对方')
    p.get_by_role('button',name='保存事项').click()
    p.wait_for_selector('#editWork',state='hidden')
    query()
    p.get_by_label('等待筛选').select_option('已登记')
    assert '提问后' not in card('核对包装清单').inner_text()
    assert out.locator('article').count()==1
    assert not errors,errors
    b.close()
