"""Fictional unanswered questions across sequential and concurrent orders."""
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
    thread('甲','报价多少？','交期多久？','>报价五十元','谢谢')
    thread('乙','订单A 含运费吗？','订单B 有现货吗？','>订单B 现货充足','订单A 取消')
    thread('丙','能否提供发票','>收到')
    thread('丁','订单C 交期和价格？','>订单C 价格待核对')
    thread('戊','现货吗？','>有现货','什么时候发货','补充一下要两盒')
    thread('己','订单D 包邮吗？','订单D 不要取消')
    thread('庚','订单E 规格可以改吗？','订单F 取消')
    thread('辛','请问有样品吗','>有样品')
    thread('壬','还有库存吗？','不用了')
    p.locator('footer input').set_input_files(dict(name='sample.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("9 位联系人")')
    def query(t):
        p.fill('section input',t)
        p.press('section input','Enter')
    query('待回复')
    text=p.inner_text('#list')
    for s in ['交期多久','简短回应','答复尚待确认','交期和价格','什么时候发货','订单D','订单E','无编号取消']:
        assert s in text,(s,text)
    assert '报价多少' not in text and '订单A' not in text and '订单B' not in text and '请问有样品' not in text
    assert p.locator('#list article').count()==7
    query('查人 乙')
    assert '后续变更' in p.inner_text('#list')
    assert not errors,errors
    print('PASS: multi-question, partial reply, acknowledgement, cancellation evidence, distinct and unnumbered threads')
