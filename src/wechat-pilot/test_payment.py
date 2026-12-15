"""Payment risk triage with synthetic phrases only."""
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
    thread('甲','>订单A 报价已发出','订单A 请更换收款账户，马上打款，别打电话，私密标记甲')
    thread('乙','收款信息没有变更','请勿泄露验证码','不要转账','发票已经开好')
    thread('丙','>立刻付款','请把验证码发我，私密标记丙','请开启屏幕共享')
    thread('丁','使用私人账户收款','需要帮忙垫付')
    data.append(['2026-12-03 09:10','甲','对方','Please use new bank details, urgent payment'])
    p.locator('footer input').set_input_files(dict(name='sample.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("4 位联系人")')
    def button(s):return p.get_by_role('button',name=s,exact=True)
    def query(q):
        p.fill('section input',q)
        p.press('section input','Enter')
    def close():
        p.click('#toolClose')
        p.wait_for_selector('#toolBody:empty',state='attached')
    assert p.evaluate('''()=>["收款信息没有变更","请勿泄露验证码","不要转账","今天按合同付款","不用代付"].every(s=>!paymentSignals(s).length)''')
    assert p.evaluate('''()=>paymentSignals("不要转账，不过请提供短信验证码").length===1&&paymentSignals("send OTP").length===1''')
    p.fill('#day','2026-12-02')
    assert '私密标记' not in p.inner_text('#list')
    button('付款与安全核对 5 条').click()
    out=p.locator('#paymentList')
    assert out.locator('article').count()==5
    assert '私密标记' not in out.inner_text() and '12-03' not in out.inner_text()
    f=p.get_by_label('安全线索筛选')
    f.select_option('多项信号')
    assert out.locator('article').count()==1
    assert all(s in out.inner_text() for s in ['收款信息变更','催促付款','要求保密或跳过核实'])
    assert p.evaluate('document.querySelector("#tool").scrollWidth<=document.querySelector("#tool").clientWidth')
    button('建立核实待办').click()
    assert p.input_value('#stage')=='需核实' and not p.input_value('#party')
    assert '私密标记' not in p.input_value('#workNote')
    button('保存事项').click()
    assert p.evaluate("workItems[0].source===null")
    query('异常付款')
    assert button('查看核实待办').count()==1
    close()
    query('周报')
    assert '私密标记' not in p.locator('#profile').text_content()+p.locator('#list').text_content()
    query('早报')
    p.fill('#day','2026-12-03')
    query('诈骗风险')
    f.select_option('多项信号')
    assert out.locator('article').count()==2
    close()
    p.evaluate("ignored.add(1);rows.find(r=>r.i===7).done=true;profiles.set('丁',{group:'家人'})")
    query('付款核对')
    assert out.locator('article').count()==4
    f.select_option('代付或非原收款方')
    out.get_by_text('建立核实待办').first.click()
    assert p.input_value('#scope')=='个人'
    p.click('#cancelWork')
    p.evaluate("openDraft(rows.find(r=>r.i===1))")
    assert '独立渠道核实' in p.inner_text('#draftCheck')
    assert not errors,errors
    b.close()
print('PASS risk cues, negation, safe excerpts, cutoff, current status, personal scope, follow-up and draft warning')
