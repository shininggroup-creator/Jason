"""After-sales evidence, repeat feedback and manual follow-up."""
import json
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':860})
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
    thread('甲','订单A 包装破损','订单B 少发两件','>订单B 已解决','订单A 已经解决了','订单A 又出现破损','订单B 有进展吗？','订单C 质量问题','订单C 退款已到账')
    thread('乙','订单A 我要投诉','订单B 无需退款','订单C 没有质量问题','>订单A 要求退款')
    thread('丙','订单A 和订单B 都有瑕疵','换货','退货','有进展吗？')
    thread('丁','订单D 破损','订单D 已经解决了吗？','订单D 还没解决')
    thread('戊','订单A 要求退货')
    thread('己','不要退款','订单Y 已经解决了','订单Z 确认退款到账')
    data.append(['2026-12-03 09:10','甲','对方','订单B 已解决'])
    p.locator('footer input').set_input_files(dict(name='sample.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("6 位联系人")')
    p.evaluate("profiles.set('戊',{group:'家人',note:''});render()")
    def query():
        p.fill('section input','投诉预警')
        p.press('section input','Enter')
    def click(s):
        p.get_by_role('button',name=s,exact=True).click()
    def close():
        p.click('#toolClose')
        p.wait_for_selector('#toolBody:empty',state='attached')
    p.fill('#day','2026-12-02')
    click('售后优先核对 4 组')
    out=p.locator('#serviceList')
    def card(text):
        return out.locator('article').filter(has_text=text)
    assert '戊' not in out.inner_text() and '己' not in out.inner_text(),out.inner_text()
    assert '解决后再反馈' in card('甲 · 订单 A').inner_text()
    assert '重复反馈 2 条' in card('甲 · 订单 B').inner_text()
    assert '重复反馈 2 条' in card('丁 · 订单 D').inner_text()
    assert card('多编号').count()==1 and card('无明确订单号').count()==2
    assert '12-03' not in out.inner_text()
    p.get_by_label('售后筛选').select_option('有解决表述')
    assert out.locator('article').count()==1 and '退款已到账' in out.inner_text()
    p.get_by_label('售后筛选').select_option('优先核对')
    assert out.locator('article').count()==4
    assert p.evaluate('document.querySelector("#tool").scrollWidth<=document.querySelector("#tool").clientWidth')
    close()
    p.fill('#day','2026-12-03')
    query()
    assert '有解决表述' in card('甲 · 订单 B').inner_text()
    a=card('甲 · 订单 A')
    a.locator('summary').click()
    a.locator('details p').first.wait_for()
    assert '已经解决了' in a.inner_text() and '少发' not in a.inner_text()
    a.get_by_text('建售后事项').click()
    assert p.input_value('#category')=='售后' and p.input_value('#project')=='A'
    assert p.input_value('#stage')=='需核实' and p.input_value('#urgency')=='重要'
    click('保存事项')
    query()
    assert a.get_by_text('查看已有售后事项').is_visible()
    assert p.evaluate('workItems.length===1 && findSource(workItems[0]).msg.includes("又出现")')
    close()
    p.evaluate('ignored.add(4);rows.find(x=>x.i===8).done=true')
    query()
    assert '有解决表述' in a.inner_text() and '乙 · 订单 A' not in out.inner_text()
    assert p.evaluate('''()=>!serviceSignal("已解决，货又坏了").resolved&&
      !serviceSignal("已经解决了吗？").resolved&&serviceSignal("还没有解决").issue&&
      !serviceSignal("没有质量问题").issue''')
    assert not errors,errors
    b.close()
print('PASS after-sales recurrence, duplicates, cutoff, order and contact boundaries, pending resolution and task reuse')
