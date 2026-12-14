"""Local Word body search on generated documents, no user files."""
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZIP_STORED, ZIP_DEFLATED
import shutil
from playwright.sync_api import sync_playwright

def part(xml,compression=ZIP_DEFLATED):
    buf=BytesIO()
    with ZipFile(buf,'w',compression=compression) as z:
        z.writestr('word/document.xml',xml)
        z.writestr('word/header1.xml','页眉不入库')
    return buf.getvalue()

def file(name,data):
    return dict(name=name,mimeType='application/vnd.openxmlformats-officedocument.wordprocessingml.document',buffer=data)

xml="""<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>
<w:p><w:r><w:t>交期</w:t></w:r><w:del><w:r><w:delText>旧值</w:delText></w:r></w:del>
<w:ins><w:r><w:t>七天</w:t></w:r></w:ins><w:r><w:rPr><w:vanish/></w:rPr><w:t>隐藏</w:t></w:r></w:p>
<w:tbl><w:tr><w:tc><w:p><w:r><w:t>蓝盒</w:t></w:r></w:p></w:tc>
<w:tc><w:p><w:r><w:t>五十箱</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
</w:body></w:document>"""
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':375,'height':812})
    p.set_default_timeout(5000)
    url='https://pilot.test/'
    errors=[]
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    p.fill('section input','查附件 交期七天')
    p.press('section input','Enter')
    def read(files):
        p.locator('#toolBody input[type=file]').set_input_files(files)
        p.get_by_text('读取所选文本',exact=True).click()
        p.wait_for_selector('#attachmentStatus:has-text("已读取")')
        return p.inner_text('#attachmentStatus')
    out=p.locator('#attachmentHits')
    q=p.get_by_label('正文关键词')
    bad=part(xml,ZIP_STORED).replace('蓝盒'.encode(),'绿盒'.encode())
    status=read([file('报价.docx',part(xml)),file('bad.docx',bad),
                 file('limit.docx',part(' '*3000001)),file('broken.docx',b'bad'),
                 file('invalid.docx',part('<!DOCTYPE document>'+xml))])
    assert '已读取 1 份' in status and status.count('无法解析')==4,status
    assert '交期七天' in out.inner_text() and '有修订待核实' in out.inner_text()
    for t in ('旧值','隐藏','页眉不入库','交期 蓝盒'):
        q.fill(t)
        assert '匹配 0 行' in out.inner_text()
    q.fill('蓝盒 五十箱')
    assert '第 2 段或表格行' in out.inner_text()
    assert '已读取 1 份' in read([file('报价.DOCX',part(xml,ZIP_STORED))])
    assert '五十箱' in out.inner_text()
    try:
        from docx import Document
    except ImportError:
        print('SKIP optional python-docx fixture')
    else:
        d=Document()
        para=d.add_paragraph()
        para.add_run('包装')
        para.add_run('规格').bold=True
        cells=d.add_table(rows=1,cols=2).rows[0].cells
        cells[0].text='蓝盒'
        cells[1].text='五十箱'
        buf=BytesIO()
        d.save(buf)
        assert '已读取 1 份' in read([file('sample.docx',buf.getvalue())])
        assert '五十箱' in out.inner_text()
        q.fill('包装规格')
        assert '第 1 段或表格行' in out.inner_text()
        print('PASS python-docx generated document')
    assert not errors,errors
    b.close()
print('PASS DOCX table, revision, inactive text, compression, integrity, size and offline limits')
