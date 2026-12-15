"""Inspect the actual spreadsheet bytes and Chromium print output."""
import io
import subprocess
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright
from openpyxl import load_workbook
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page()
    p.set_default_timeout(4500)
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
    p.fill('section input','拟报价单')
    p.press('section input','Enter')
    fill('客户代号','Buyer-A')
    fill('产品规格','=1+2 & <样品>')
    fill('数量','3')
    fill('单价','0.10')
    fill('有效至','2099-10-10')
    fill('更多商品（选填）','\n'.join('BOX%02d 包装盒 | 2 | 1.25'%i for i in range(1,30)))
    click('计算并预览')
    with p.expect_download() as dl:click('下载 Excel')
    book=load_workbook(io.BytesIO(dl.value.path().read_bytes()))
    sheet=book.active
    assert sheet['B5'].data_type=='s' and sheet['B5'].value=='=1+2 & <样品>'
    assert sheet['C5'].value==3 and sheet['D5'].value==0.1 and sheet['E35'].value==72.8
    assert all(c.data_type!='f' for row in sheet for c in row)
    p.evaluate("""() => {
      document.querySelector('#list').append('PRIVATE-SAMPLE');
      window.print=()=>{};
    }""")
    click('打印或另存 PDF')
    pdf=p.pdf(prefer_css_page_size=True,display_header_footer=False)
    text=subprocess.check_output(['pdftotext','-','-'],input=pdf).decode()
    assert 'Buyer-A' in text and '72.80' in text and 'PRIVATE-SAMPLE' not in text
    assert text.count('\f')>=2 and all(text.count('BOX%02d'%i)==1 for i in range(1,30))
    assert not errors,errors
    print('PASS: XLSX readback, formula isolation, multi-page print, item completeness and privacy')
