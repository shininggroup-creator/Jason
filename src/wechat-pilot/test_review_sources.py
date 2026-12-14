"""Merged reply archive and encrypted recovery with identity and order guards."""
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
      const icon=document.createElement('canvas');icon.width=icon.height=112;
      profiles.set('客户甲',{group:'客户',note:'',salutation:'',photo:encodePhoto(icon)});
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
    p.click('#queueDraft')
    p.wait_for_selector('#toolTitle:text("草稿核对")')
    assert p.evaluate("""()=>{
      const item=reviews[0],data=snapshotData().data;
      return JSON.stringify(item.sourceIds)==='[0,1]'&&validReviews(reviews,data)&&
       [[0,0],[0],[0,2],[0,6],[-1,1],[1,99],[0,'1']].every(sourceIds=>!validReviews([{...item,sourceIds}],data))&&
       !validReviews([{...item,source:0}],data);
    }""")
    click('关闭')
    import secrets
    key=secrets.token_hex(16)
    with p.expect_download() as dl:p.evaluate('k=>backup(k)',key)
    encrypted=dl.value.path().read_bytes()
    p.evaluate('reviews=[]')
    p.locator('#bundle').set_input_files(dict(name='archive.jsa',mimeType='application/octet-stream',buffer=encrypted))
    assert p.evaluate("k=>recover(k,document.querySelector('#bundle').files[0])",key)
    p.evaluate('queueList()')
    p.wait_for_selector('.reviewCard .face[data-photo]')
    assert '客户甲 · 订单 A · 合并 2 条答复' in p.inner_text('.reviewCard')
    click('放大头像 · 客户甲')
    assert p.locator('.reviewCard .face').bounding_box()['width']==112
    assert p.evaluate("document.querySelector('#toolBody').scrollWidth<=document.querySelector('#toolBody').clientWidth")
    click('打开核对')
    p.wait_for_selector('#draftIdentity .face[data-photo]')
    p.click('#draftIdentity summary')
    assert '订单A 有现货吗' in p.inner_text('#draftIdentity')
    assert '订单B' not in p.inner_text('#draftIdentity')
    p.click('#queueDraft')
    assert p.evaluate('reviews.length===1&&reviews[0].version===1')
    click('关闭')
    p.evaluate("splitHistory('客户甲')")
    assert p.inner_text('#toolBody').count('关联草稿')>=2
    assert not errors,errors
    b.close()
