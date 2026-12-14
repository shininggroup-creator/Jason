"""Estimate active opportunities from latest saved quote per customer and order."""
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
    def order(value):
        fill('商机单号（选填）',value)
    order('a-1')
    quote('甲','10','2.00')
    quote('甲','10','1.99','USD')
    assert '未重复' in quote('甲','10','1.99','USD')
    order('A-10')
    quote('甲','3','0.10')
    order('A-1')
    quote('乙','3','0.10')
    order('')
    quote('甲','9','10')
    assert p.evaluate('quoteHistory.length')==5
    order('bad value')
    click('计算并预览')
    assert '单号须' in p.inner_text('#offerResult')
    click('关闭')
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    query('商机金额')
    def totals():
        return p.inner_text('#dealSummary')
    assert '3 单' in totals() and '1 版无单号' in totals()
    assert 'AUD 0.60' in totals() and 'USD 19.90' in totals()
    fill('按客户或单号查找','甲')
    assert 'AUD 0.30' in totals()
    box=p.locator('#dealList article').filter(has_text='甲 · A-1 ·')
    box.get_by_text('标记已取消').click()
    p.wait_for_selector('#dealList :text("恢复跟进")')
    assert 'USD' not in totals()
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    query('商机金额')
    assert '已取消' in box.inner_text() and 'USD' not in totals()
    click('恢复跟进')
    p.wait_for_selector('#dealSummary:has-text("USD 19.90")')
    box.get_by_text('标记已成交').click()
    p.wait_for_selector('#dealList :text("恢复跟进")')
    assert 'USD' not in totals()
    box.get_by_text('按此单改报').click()
    assert p.get_by_label('商机单号（选填）').input_value()=='A-1'
    quote('甲','10','1.99','USD')
    p.wait_for_selector('#priceHistory:has-text("版本已保存")')
    click('关闭')
    assert p.evaluate('validQuotes(quoteHistory) && !validQuotes([{...quoteHistory[0],closed:"bad"}])')
    p.evaluate("quoteHistory.at(-1).until='2000-01-01'")
    query('商机金额')
    assert '已过期' in box.inner_text() and 'USD' not in totals()
    p.get_by_label('商机状态').select_option('已过期')
    assert '1 单' in totals() and 'AUD' not in totals()
    assert not errors,errors
    p=b.new_page(viewport={'width':375,'height':812})
    p.set_default_timeout(5000)
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')

    query('商机')
    click('核对商机金额')
    click('新建带单号的报价')
    for k,v in [('商机单号（选填）','Trial'),('客户代号','甲'),('产品规格','样品'),('数量','99999999'),('单价','999999999.99'),('有效至','2099-01-01'),('更多商品（选填）','配件 | 1 | 0.01')]:
        p.get_by_label(k,exact=True).fill(v)
    click('计算并预览')
    click('保存报价版本')
    click('查看在跟金额')
    n=99999999*99999999999+1
    assert f'AUD {n//100}.{n%100:02}' in p.inner_text('#dealSummary')
    assert not errors,errors
    b.close()
    print('PASS workflow from opportunity tab through large amount and multiline calculation')

    print('PASS deal versions, exact cents, currencies, unnumbered, customer isolation, closure, reload, restore, expiration')
