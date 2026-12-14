"""Deferred replies, partial evidence and voice counts across order threads."""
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
    data=[]
    def thread(name,*messages):
        for i,m in enumerate(messages):
            data.append(['2026-12-02 09:%02d'%i,name,'我' if m.startswith('>') else '对方',m.lstrip('>')])
    thread('甲','订单A 价格和交期？','>订单A 收到','>订单A 价格五十元，交期明天确认','订单B 有现货吗？','>订单B 我先查一下库存')
    thread('乙','什么时候发货？','>明天发货')
    thread('丙','能否报价？','>报价稍后告诉你','>报价八十元')
    thread('丁','交期和运费？','>运费还没确定，交期三天')
    thread('戊','有现货吗？','>我去问一下')
    thread('己','样品和发票有吗？','>样品有，发票待核实','>发票已开')
    thread('庚','价格如何？','>价格，等我回复')
    thread('辛','还有库存吗？','>库存是否充足')
    thread('壬','现货吗？','>库存明天确认','>库存充足')
    p.evaluate('(d)=>{initialize(d,false);select(3)}',data)
    hits=p.evaluate("rows.filter(r=>r.tags.includes(3)).map(r=>[r.name,r.replyNote,r.replyEvidence?.msg])")
    assert sorted(x[0] for x in hits)==sorted('甲甲丁戊庚辛'),hits
    assert any('待核对 交期' in note and '五十元' in evidence for _,note,evidence in hits)
    assert any('待核对 物流费用' in note for _,note,_ in hits)
    assert '部分话题已有回应' in p.inner_text('#list')
    assert '6条，涉及5位联系人' in p.evaluate("quickVoiceResult('待回复').spoken")
    assert not errors,errors
    b.close()
