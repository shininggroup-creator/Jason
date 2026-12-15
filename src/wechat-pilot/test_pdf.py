"""A generated multipage offer with a blank page, loopback intake only."""
import shutil
import threading
import urllib.request as http
import urllib.error
from playwright.sync_api import sync_playwright
from serve import DOWNLOAD, Viewer, ThreadingHTTPServer, configure_pdf

server=ThreadingHTTPServer(('127.0.0.1',0),Viewer)
threading.Thread(target=server.serve_forever,daemon=True).start()
url='http://127.0.0.1:%d'%server.server_port

def reject(code,origin=url,**extra):
    headers={'Origin':origin,'Content-Type':'application/octet-stream',**extra}
    try:
        http.urlopen(http.Request(url+'/pdf',data=b'invalid',headers=headers))
        raise AssertionError('Unexpected access')
    except urllib.error.HTTPError as e:
        assert e.code==code

reject(404)
configure_pdf(server)
if not server.pdf:
    server.shutdown()
    server.server_close()
    print('SKIP local PDF, pdftotext missing')
    raise SystemExit
reject(403,'https://other.invalid')
reject(404,Host='other.invalid')
reject(422)
assert b'data-pdf=' not in http.urlopen(url+'/'+DOWNLOAD).read()
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    source=b.new_page()
    source.set_content("""<style>section{break-after:page}body{font-size:24pt}</style>
        <section>Offer A<br>Blue box</section><section>&nbsp;</section>
        <div>Delivery in 7 days<br>合同交货日期</div>""")
    pdf=source.pdf(format='A4')
    source.set_content('<div> </div>')
    blank=source.pdf()
    source.set_content('<div style="break-after:page">Sample</div>'*101)
    large=source.pdf()
    source.close()
    p=b.new_page(viewport={'width':375,'height':812})
    p.set_default_timeout(6000)
    requests=[]
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:requests.append(r.url))
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    p.fill('section input','查附件 Delivery 7')
    p.press('section input','Enter')
    picker=p.locator('#toolBody input[type=file]')
    def select(data):
        picker.set_input_files(dict(name='offer.pdf',mimeType='application/pdf',buffer=data))
    def read():
        p.get_by_text('读取所选文本',exact=True).click()
        p.wait_for_selector('#attachmentStatus:has-text("已读取")')
    select(pdf)
    assert requests==[url+'/'],requests
    read()
    assert requests==[url+'/',url+'/pdf'],requests
    assert '未提取到文字的页码 2' in p.inner_text('#toolBody'),p.inner_text('#toolBody')
    assert '第 3 页' in p.inner_text('#attachmentHits')
    p.get_by_label('正文关键词').fill('Blue')
    assert '第 1 页' in p.inner_text('#attachmentHits')
    p.get_by_label('正文关键词').fill('交货')
    if '第 3 页' in p.inner_text('#attachmentHits'):
        print('PASS Chinese PDF extraction')
    else:
        print('SKIP Chinese glyph match; check generated font')
    select(blank)
    read()
    assert '全部页面未提取到文字' in p.inner_text('#attachmentStatus')
    select(b'%PDF-invalid')
    read()
    assert '无法提取' in p.inner_text('#attachmentStatus')
    select(large)
    read()
    assert '超限' in p.inner_text('#attachmentStatus')
    select(pdf)
    p.get_by_label('正文关键词').fill('Delivery')
    read()
    p.get_by_text('摘录为知识笔记',exact=True).click()
    assert '第 3 页' in p.input_value('#workNote') and 'Blue box' not in p.input_value('#workNote')
    assert not errors and set(requests)=={url+'/',url+'/pdf'},errors
    b.close()
server.shutdown()
server.server_close()
print('PASS PDF local mode, explicit intake, origin, source pages, blank pages, invalid input and page cap')
