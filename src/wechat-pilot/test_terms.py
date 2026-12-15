"""Check multi-line quote arithmetic and review-only contract drafting."""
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
    def fill(t,v):
        p.get_by_label(t,exact=True).fill(v)
    def open_quote(q):
        p.fill('section input',q)
        p.press('section input','Enter')
        fill('客户代号','样本甲')
        fill('产品规格','包装盒')
        fill('数量','3')
        fill('单价','0.10')
        fill('有效至','2099-01-01')
    open_quote('拟报价单')
    fill('更多商品（选填）','贴纸 | 2 | -1')
    click('计算并预览')
    assert '第 2 行' in p.inner_text('#offerResult')
    fill('更多商品（选填）','贴纸 | 2 | 1.25')
    click('计算并预览')
    with p.expect_download() as dl:click('下载报价草稿')
    assert '小计 AUD 2.80' in dl.value.path().read_text()
    click('转为合同初稿')
    fill('供方代号','样本乙')
    click('核对合同初稿')
    assert '未填写 7 项' in p.inner_text('#termsEditor')
    fill('验收标准与异议期','按样品核对')
    assert not p.locator('#termsEditor pre').count()
    click('核对合同初稿')
    with p.expect_download() as dl:click('下载合同讨论稿')
    text=dl.value.path().read_text()
    assert all(s in text for s in ['样本甲','样本乙','按样品核对','AUD 2.80','交货日期与地点　【待确认】','不供签署'])
    assert p.evaluate('document.querySelector("#tool").scrollWidth<=document.querySelector("#tool").clientWidth')
    fill('单价','0.12')
    assert not p.locator('#offerResult pre').count()
    click('计算并预览')
    click('转为合同初稿')
    assert p.get_by_label('供方代号').input_value()=='样本乙'
    fill('客户代号','样本丙')
    click('计算并预览')
    click('转为合同初稿')
    assert not p.get_by_label('供方代号').input_value()
    click('关闭')
    open_quote('合同草稿')
    click('计算并准备合同')
    click('核对合同初稿')
    assert '未填写 8 项' in p.inner_text('#termsEditor')
    assert not errors,errors
    print('PASS: multi-item totals, invalid lines, contract gaps, safe export, stale draft invalidation')
