"""Prevent accidental clearing of other product variants and ambiguous topics."""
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
    thread('甲','订单A A款价格？','订单A B款价格？','>订单A A款价格五十元')
    thread('乙','有红色现货吗？','有蓝色现货吗？','>红色有现货')
    thread('丙','大号交期多久？','小号交期多久？','>交期三天')
    thread('丁','A款有现货吗？','B款有现货吗？','>Ａ款有现货','>b款缺货')
    thread('戊','A款和B款分别报价吗？','>A款报价四十元')
    thread('己','纸袋价格多少？','纸箱价格多少？','>价格五十元')
    thread('庚','订单C A款有现货吗？','订单C B款有现货吗？','订单C A款取消')
    thread('辛','订单D 红色价格？','订单D 蓝色价格？','订单D 取消')
    thread('壬','红色A款有库存吗？','>蓝色A款库存充足')
    p.evaluate('(d)=>{initialize(d,false);select(3)}',data)
    hits=p.evaluate("rows.filter(r=>r.tags.includes(3)).map(r=>[r.name,r.msg])")
    assert sorted(x[0] for x in hits)==sorted('甲乙丙丙戊己己庚壬'),hits
    for who,part in [('甲','B款'),('乙','蓝色'),('庚','B款')]:
        assert any(n==who and part in m for n,m in hits),hits
    text=p.inner_text('#list')
    assert '同一话题有多个问题' in text and '涉及多个款式' in text
    assert not errors,errors
    b.close()
