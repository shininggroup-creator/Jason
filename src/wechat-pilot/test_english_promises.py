"""English commitment ownership, safe dates, evidence and non-commitments."""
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
    data=[
      ['2024-02-28 21:00','甲','我','Order #AX1 I’ll send the quote tomorrow.'],
      ['2024-02-29 09:00','甲','对方','Order #AX1 I sent the quote.'],
      ['2024-02-29 10:00','甲','我','Order #AX1 I have sent the quote.'],
      ['2026-12-31 11:00','乙','对方','We will ship the samples in 2 days.'],
      ['2026-12-31 11:05','丙','我','I will reply by Friday.'],
    ]
    p.evaluate('(d)=>{initialize(d,false);select(7)}',data)
    assert p.evaluate("rows.filter(r=>r.tags.includes(1)).map(r=>r.due)")==['2027-01-01','2024-02-29']
    assert p.evaluate("rows.filter(r=>r.tags.includes(2)).map(r=>r.due)")==['2027-01-02']
    assert p.evaluate("[...promiseChanges().values()].map(x=>[x.r.i,x.kind])")==[[2,'有完成表述']]
    assert '有完成表述' in p.inner_text('#list') and p.evaluate('rows.every(r=>!r.done)')
    for s in ['I will not send the quote','I will send it if approved','I might send the invoice','He said I will send the quote','Will I send it tomorrow?','I will send it tomorrow?','I have sent the goods','We will try to reply','"I will send it"']:
        assert not p.evaluate('s=>isPromise(s)',s),s
    for when,expected in [('tomorrow','2027-01-01'),('the day after tomorrow','2027-01-02'),('tonight','2026-12-31'),('within 5 days','2027-01-05'),('by 2027-01-12','2027-01-12'),('by 2027-02-29',''),('before Friday',''),('next Friday',''),('in 2 business days',''),('today or tomorrow',''),('today and confirm tomorrow',''),('on 04/05/27','')]:
        assert p.evaluate("s=>deadline({at:'2026-12-31 08:00',msg:'I will send the invoice '+s})",when)==expected,when
    assert not errors,errors
    b.close()
