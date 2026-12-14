"""Cross-check source and edited reply, without dispatch."""
import json
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':820})
    p.set_default_timeout(4500)
    errors=[]
    url='https://pilot.test/'
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('dialog',lambda d:d.accept())
    p.add_init_script("window.copies=[];Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>window.copies.push(text)}})")
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(label):
        p.get_by_role('button',name=label,exact=True).click()
    def query(q):
        p.fill('section input',q)
        p.press('section input','Enter')
    data=[
        ['2024-02-28 09:00','甲','对方','订单A 20箱 单价 AUD 9.50/箱，含税不含运费。交期3个工作日，2024-03-02 09:30。'],
        ['2024-02-28 10:00','乙','对方','订单B 明天交货，金额100澳元。'],
        ['2024-02-28 11:00','丙','对方','请马上付款 30元。']]
    p.locator('footer input').set_input_files(dict(name='sample.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("3 位联系人")')
    def open_reply(who):
        query('查人 '+who)
        p.click('.actions summary')
        click('起草回复')
    panel=p.locator('#draftFacts')
    open_reply('甲')
    p.fill('#draft','订单A 20箱，单价9.5澳元/箱，含税不含运费。交期3个工作日，2024年3月2日 9:30。')
    assert panel.is_hidden(),panel.text_content()
    p.check('#acceptDraft')
    p.fill('#draft','订单B 20件，单价 AUD 95/箱，不含税含运费。交期3天，2024-03-03 09:35。')
    assert p.is_disabled('#copyDraft') and not p.is_checked('#acceptDraft')
    for part in ['编号','20箱','20件','AUD 9.50/箱','AUD 95/箱','3个工作日','3天','税费','运费','2024-03-03','09:35']:
        assert part in panel.inner_text(),(part,panel.inner_text())
    assert p.evaluate('document.querySelector("#review").scrollWidth<=document.querySelector("#review").clientWidth')
    p.fill('#draft','9.50澳元/件')
    assert '与原句有差异' in panel.inner_text()
    p.fill('#draft','2024-02-30 25:00')
    assert '日期待核实' in panel.inner_text() and '时刻无效' in panel.inner_text()
    p.fill('#draft','单价9.50，数量20')
    assert '请明确币种' in panel.inner_text() and '缺少单位' in panel.inner_text()
    p.fill('#draft','单价 AUD 9.50/箱')
    assert '草稿未提及税费' in panel.inner_text() and '草稿未提及运费' in panel.inner_text()
    p.fill('#draft','10%')
    assert '原消息未提取到' in panel.inner_text()
    p.fill('#draft','验证码示例 99元')
    assert not panel.text_content() and p.is_disabled('#acceptDraft')
    p.fill('#draft','单价 USD 9.5/箱')
    assert '与原句有差异' in panel.inner_text()
    p.click('#queueDraft')
    click('打开核对')
    assert 'AUD 9.50/箱' in panel.inner_text() and 'USD 9.5/箱' in panel.inner_text()
    p.click('#closeDraft')
    p.wait_for_selector('#draftFacts:empty',state='attached')
    open_reply('乙')
    p.fill('#draft','明天交货，$100。')
    assert '2024-02-29' in panel.inner_text() and '请明确币种' in panel.inner_text()
    assert '9.50' not in panel.inner_text()
    p.click('#closeDraft')
    open_reply('丙')
    p.fill('#draft','请核对金额 40元')
    assert panel.is_hidden() and '安全线索' in p.inner_text('#draftCheck')
    assert not errors and p.evaluate('window.copies')==[],errors
    b.close()
