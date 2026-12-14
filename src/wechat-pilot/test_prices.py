"""Only compare prices for equivalent customer, currency, product and order size."""
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':375,'height':812})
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
    def quote(buyer,qty,price,unit='AUD'):
        fill('客户代号',buyer)
        fill('产品规格','盒子')
        fill('数量',qty)
        fill('单价',price)
        fill('有效至','2099-01-01')
        p.get_by_label('币种',exact=True).select_option(unit)
        click('计算并预览')
        click('保存报价版本')
        return p.inner_text('#priceHistory')
    query('拟报价单')
    quote('甲','10','2.10')
    assert '未重复' in quote('甲','10','2.1')
    assert '上次' not in quote('乙','10','3.20')
    assert '上次' not in quote('甲','100','1.20')
    assert '上次' not in quote('甲','10','1.20','USD')
    assert '单价下调 0.11' in quote('甲','10','1.99')
    click('关闭')
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    query('历史报价')
    assert '找到 5 版' in p.inner_text('#quoteTimeline')
    fill('客户代号或规格','甲')
    assert '找到 4 版' in p.inner_text('#quoteTimeline')
    p.get_by_role('button',name='复用此版').first.click()
    assert p.get_by_label('有效至').input_value()==''
    assert p.get_by_label('单价',exact=True).input_value()=='1.99'
    assert not errors,errors
    print('PASS: customer, quantity, currency, decimal change, duplicates, reload and reuse')
