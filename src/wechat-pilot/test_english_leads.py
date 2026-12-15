"""English quote detection, deferred replies, opt-out and mixed business roles."""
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
    thread('甲','Please send me a quote for boxes','>Thanks')
    thread('乙','Could you please provide a quotation and lead time','>Price is AUD 40, lead time to be confirmed')
    thread('丙','We supply packaging.','Can we get a quote for cartons','>报价五十元')
    thread('丁','We are a manufacturer of boxes')
    thread('戊','Order #A1 Please quote for 200 units','Order #A2 Please send your price list','Order #A1 Please cancel this order')
    thread('己','I would like to purchase cartons')
    thread('庚','Please send a quote','STOP')
    thread('辛','Please do not send me a quote')
    thread('壬','My client said please send a quote')
    thread('癸','Please quote me on that')
    thread('子','Please send a quote','>I will send the quote tomorrow')
    thread('丑','Please send us your price list','>Price list attached')
    thread('寅','Please send us a quotation','We no longer need a quote')
    p.evaluate('(d)=>{initialize(d,false);select(3)}',data)
    leads=p.evaluate('[...leadReview().keys()].map(r=>[r.name,r.msg])')
    assert sorted(n for n,_ in leads)==sorted('甲乙丙戊己子丑'),leads
    assert [m for n,m in leads if n=='戊']==['Order #A2 Please send your price list']
    assert p.evaluate("roleEvidence('丙').group==='双向线索' && roleEvidence('丁').group==='供应商' && roleEvidence('甲').group==='客户'")
    assert p.evaluate("roleEvidence('庚')===null && !suggestGroup('壬')")
    hits=p.evaluate("rows.filter(r=>r.tags.includes(3)).map(r=>[r.name,r.replyNote])")
    assert any(n=='乙' and '待核对 交期' in note for n,note in hits),hits
    assert all(n not in ['丙','丑','辛','癸'] for n,_ in hits),hits
    assert any(n=='子' and '待确认' in note for n,note in hits)
    assert any(n=='甲' and '简短回应' in note for n,note in hits)
    assert not errors,errors
    b.close()
