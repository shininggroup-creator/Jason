"""Cross-check redacted mail against one exact incoming conversation."""
import json
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':812})
    p.set_default_timeout(4000)
    url='https://pilot.test/'
    errors=[]
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('dialog',lambda d:d.accept())
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    def query(t):
        p.fill('section input',t)
        p.press('section input','Enter')
    def fill(t,v):
        p.get_by_label(t,exact=True).fill(v)
    data=[]
    def thread(name,*messages):
        for i,m in enumerate(messages):
            data.append(['2026-12-02 09:%02d'%i,name,'我' if m.startswith('>') else '对方',m.lstrip('>')])
    thread('甲','订单A 数量10箱，单价 AUD 2.20，含税','订单AB 数量99件','>订单A 数量88箱','订单A 数量12箱，明天发货','订单A 请付款 100元')
    thread('乙','订单A 数量66箱')
    thread('丙','订单A 需要10箱','请勿联系')
    p.locator('footer input').set_input_files(dict(name='sample.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("3 位联系人")')
    p.evaluate("profiles.set('乙',{group:'家人',note:''});render()")
    query('邮件核对 甲')
    fill('邮件日期','2026-12-03')
    out=p.locator('#mailResult')
    def check(s):
        fill('脱敏邮件片段',s)
        click('核对同单记录')
        return out.inner_text()
    for bad in ['订单A、B','订单A 和订单B','订单ABCD 和订单A','需要12箱']:
        assert '一个明确订单号' in check(bad)
    for bad in ['订单A 密码','订单A https://example.invalid','订单A\n发件人：测试','订单A 请转账']:
        assert '移除敏感' in check(bad)
    assert '未找到' in check('订单B 数量20箱')
    mail='订单A 数量改为14箱，单价 AUD 2.30，不含税，2026-12-05送货。独立片段'
    text=check(mail)
    assert '同单来信 2 条' in text and '12箱' in text and '14箱' in text and '2026-12-05' in text,text
    assert all(x not in text for x in ['99件','88箱','66箱','付款'])
    p.get_by_label('选择微信来信').select_option('1')
    assert '10箱' in out.inner_text() and 'AUD 2.20' in out.inner_text()
    assert '税费' in out.inner_text()
    fill('已有联系人代号','乙')
    assert not out.inner_text()
    assert '已有客户' in check(mail)
    fill('已有联系人代号','丙')
    assert '暂停联系' in check(mail)
    assert not out.get_by_role('button').count()
    fill('已有联系人代号','甲')
    assert '暂停联系' in check('订单A 请勿打扰')
    check(mail)
    assert p.evaluate('document.querySelector("#tool").scrollWidth<=document.querySelector("#tool").clientWidth')
    click('登记邮件核实')
    assert p.input_value('#party')=='甲' and p.input_value('#project')=='A'
    assert '独立片段' not in p.input_value('#workNote') and '14箱' not in p.input_value('#workNote')
    click('保存事项')
    p.wait_for_selector('#editWork',state='hidden')
    query('查人 甲')
    p.locator('#profile').get_by_text('邮件核对',exact=True).click()
    fill('邮件日期','2026-12-03')
    assert '在办事项 1 项' in check(mail)
    assert '登记邮件核实' not in out.inner_text()
    assert p.evaluate("workItems.length===1 && !JSON.stringify(snapshotData()).includes('独立片段')")
    assert not errors,errors
    print('PASS mail comparison, order and party isolation, safety, dates, quantity, tax, no raw persistence, no duplicate')
    b.close()
