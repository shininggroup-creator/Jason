"""Whole order revision review before saving, separate from the customer draft."""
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
    def preview(party='甲',deal='A',qty='10',rate='2.01',extra='',unit='AUD'):
        fill('客户代号',party)
        fill('商机单号（选填）',deal)
        fill('产品规格','盒子')
        fill('数量',qty)
        fill('单价',rate)
        fill('更多商品（选填）',extra)
        fill('有效至','2099-01-01')
        p.get_by_label('币种',exact=True).select_option(unit)
        click('计算并预览')
    query('拟报价单')
    panel=p.locator('#priceHistory .orderRevision')
    preview(extra='旧品 | 3 | 1.00')
    click('保存报价版本')
    preview(party='乙',extra='其他客户 | 1 | 90')
    assert not panel.count()
    click('保存报价版本')
    preview(deal='AB',extra='其他订单 | 1 | 80')
    assert not panel.count()
    click('保存报价版本')
    preview(deal='')
    assert not panel.count()
    preview(qty='12',rate='1.99',extra='新品 | 2 | 1.23')
    text=panel.inner_text()
    for match in ['AUD 23.10 → AUD 26.34','增加 AUD 3.24','数量 10 → 12','单价 AUD 2.01 → AUD 1.99','行金额增加 AUD 3.78','本次未列 旧品','新增 新品']:
        assert match in text,text
    assert '其他客户' not in text and '其他订单' not in text
    with p.expect_download() as dl:
        click('下载报价草稿')
    draft=dl.value.path().read_text(encoding='utf-8-sig')
    assert '26.34' in draft and '旧品' not in draft and '内部核价' not in draft
    p.evaluate('window.print=()=>{}')
    click('打印或另存 PDF')
    assert '旧品' not in p.text_content('#printQuote')
    p.evaluate('resetPrint()')
    fill('数量','11')
    assert not panel.count()
    preview(extra='盒子 | 12 | 2.25')
    assert '同名规格有多行' in panel.inner_text()
    preview(unit='USD')
    assert '币种不同' in panel.inner_text() and '行金额' not in panel.inner_text()
    p.evaluate("quoteHistory[0].closed='已取消';quoteHistory[0].until='2020-01-01'")
    preview(rate='1.99')
    assert '已取消、已过期' in panel.inner_text() and '减少 AUD 3.20' in panel.inner_text()
    click('保存报价版本')
    click('关闭')
    query('历史报价')
    click('比对同单上一版')
    assert '减少 AUD 3.20' in p.inner_text('#quoteTimeline')
    assert p.evaluate('document.querySelector("#tool").scrollWidth<=document.querySelector("#tool").clientWidth')
    assert not errors,errors
    print('PASS exact order diff, quantity, price, additions, omissions, duplicate, export isolation, currency, expiry, cancellation and history')
    b.close()
