"""One person, isolated orders, manual answers, no automatic completion."""
import json
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page()
    p.set_default_timeout(4000)
    url='https://pilot.test/'
    errors=[]
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('dialog',lambda d:d.accept())
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    p.set_viewport_size({'width':320,'height':800})
    p.evaluate("""()=>{
      initialize(['订单A 有现货吗？','订单A 何时到货？','订单B 有样品吗？','订单B 规格可以改吗？','能否开票？','包邮吗？','订单A 付款了吗？'].map((m,i)=>['2026-02-01 08:0'+i,'客户甲','对方',m]),false);
      select(3)
    }""")
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    click('按人核对 · 1 位')
    click('核对 客户甲')
    click('合并答复')
    scope=p.get_by_label('问题范围')
    assert scope.locator('option').count()==3
    assert '订单B' not in p.locator('.answerCard').first.inner_text()
    assert p.locator('.answerCard').count()==2
    first=p.get_by_label('答复第 1 个问题')
    second=p.get_by_label('答复第 2 个问题')
    first.fill('库存还需核对')
    second.fill('订单B 明天确认')
    click('核对合并草稿')
    assert '请移除' in p.inner_text('#toolBody')
    scope.select_option('2')
    assert first.input_value()==''
    first.fill('可以开票')
    second.fill('运费另计')
    go=p.get_by_role('button',name='核对合并草稿')
    assert go.is_disabled()
    p.get_by_label('已核实所填问题属于同一件事').check()
    assert go.is_enabled()
    second.fill('还要确认')
    assert go.is_disabled()
    scope.select_option('0')
    first.fill('库存还需核对')
    second.fill('交期也在核实')
    go.click()
    assert p.input_value('#draft')=='订单 A\n1. 库存还需核对\n2. 交期也在核实'
    assert p.is_disabled('#copyDraft') and p.evaluate("!rows.some(x=>x.done)&&!reviews.length")
    p.click('#draftIdentity summary')
    assert '有现货' in p.inner_text('#draftIdentity') and '付款' not in p.inner_text('#draftIdentity')
    assert '订单B' not in p.inner_text('#draftIdentity')
    p.click('#closeDraft')
    assert not errors,errors
    b.close()
