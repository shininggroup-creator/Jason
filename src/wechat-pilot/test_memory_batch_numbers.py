"""Filename-only preflight with optional strict sequence and receipt."""
import json
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':800})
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
    root=Path(__file__).resolve().parent
    item=json.loads(next(x for x in (root/'docs/03-memory.md').read_text(encoding='utf8').splitlines() if x.startswith('    {')))
    def row(i,**kw):
        return dict(item,seq=i,msg_id='m'+str(i),**kw)
    query('跨批查记忆')
    out=p.locator('#toolBody')
    expected=p.get_by_label('整批总份数（选填）')
    picker=p.get_by_label('选择多份记忆文件')
    p.evaluate("""()=>{
      const original=Blob.prototype.arrayBuffer;
      window.reads=0;
      Blob.prototype.arrayBuffer=function(){window.reads++;return original.call(this)}
    }""")
    def select(numbers):
        picker.set_input_files([dict(name=f'wx1-{n:04}.jsonl' if isinstance(n,int) else n,mimeType='application/json',buffer=json.dumps(row(i)).encode()) for i,n in enumerate(numbers,1)])
    expected.fill('21')
    select(range(1,21))
    assert '缺少编号 0021' in out.inner_text()
    click('只核对全部文件数量')
    assert '未读取文件' in out.inner_text()
    assert '缺少编号 0021' in out.get_by_label('对接摘要内容').input_value()
    select([1,3,3,22,'private-file.jsonl'])
    click('开始跨批查询')
    assert all(x in out.inner_text() for x in ['缺少编号 0002','超出范围 1 份','重复编号 0003','编号格式异常 1 份'])
    assert 'private-file' not in out.inner_text()
    assert out.get_by_label('对接摘要内容').count()==0
    expected.fill('101')
    click('只核对全部文件数量')
    assert p.evaluate('window.reads')==0
    expected.fill('21')
    select(range(21,0,-1))
    assert '编号连续' in out.inner_text()
    click('只核对全部文件数量')
    out.get_by_text('下载数量回执',exact=True).wait_for()
    with p.expect_download() as dl:
        click('下载数量回执')
    receipt=dl.value.path().read_text(encoding='utf-8-sig')
    assert '文件编号从 1 至 21 连续且无重复' in receipt and '文件份数 21 · 预期 21 · 差额 0' in receipt
    assert '.jsonl' not in receipt and '示例' not in receipt
    expected.fill('')
    assert not out.get_by_text('下载数量回执',exact=True).count()
    select(['private-file.jsonl'])
    click('只核对全部文件数量')
    out.get_by_text('下载数量回执',exact=True).wait_for()
    assert '无法确认末尾是否缺批' in out.inner_text()
    assert not errors,errors
    b.close()
