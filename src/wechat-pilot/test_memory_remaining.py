"""Redacted WX1 failure locations, including the first conflicting record."""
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
    select=p.get_by_label('选择多份记忆文件')
    def sample(name,rows):
        return dict(name=name,mimeType='application/json',buffer='\r\n'.join(json.dumps(x) if isinstance(x,dict) else x for x in rows).encode())
    empty=sample('wx1-0001.jsonl',[])
    select.set_input_files([empty,sample('secret.txt',[item])])
    click('只核对全部文件数量')
    assert '编号 0001） · 空文件' in out.inner_text() and '第 2 份 · 格式应为 JSONL' in out.inner_text()
    assert 'secret.txt' not in out.inner_text()
    digest=out.get_by_label('对接摘要内容')
    assert '空文件' in digest.input_value() and 'secret' not in digest.input_value()
    p.evaluate("""()=>{window.copies=[];Object.defineProperty(navigator,'clipboard',{value:{writeText:async v=>copies.push(v)}})}""")
    first=sample('wx1-0001.jsonl',[row(1)])
    files=[first,sample('wx1-0002.jsonl',[row(1)]),sample('private.jsonl',['secret']),sample('wx1-0004.jsonl',[row(1),row(1)]),first]
    p.evaluate("""()=>{
      const original=Blob.prototype.arrayBuffer;
      window.reads=0;
      Blob.prototype.arrayBuffer=function(){window.reads++;return original.call(this)}
    }""")
    select.set_input_files(files)
    click('只核对全部文件数量')
    click('逐份检查剩余文件')
    out.get_by_text('另查 3 份，发现 2 份有问题',exact=False).wait_for()
    assert p.evaluate('window.reads')==5
    summary=digest.input_value()
    assert all(x in summary for x in ['数量核对未通过','第 3 份第 1 行','第 4 份第 2 行','未查后续跨批冲突'])
    assert all(x not in summary for x in ['private','secret','.jsonl',item['msg_id']])
    assert p.evaluate('copies')==[]
    out.get_by_text('预览对接摘要',exact=True).click()
    click('复制对接摘要')
    assert p.evaluate('copies')==[summary]
    report=out.inner_text()
    assert all(x in report for x in ['第 3 份第 1 行','第 4 份第 2 行','首次出现于第 4 份第 1 行','整批未通过'])
    assert all(x not in report for x in ['secret','private.jsonl','下载数量回执','跨批结构通过'])
    click('只核对全部文件数量')
    out.get_by_text('逐份检查剩余文件',exact=True).wait_for()
    p.evaluate("""()=>{
      const read=Blob.prototype.arrayBuffer;
      Blob.prototype.arrayBuffer=function(){return new Promise(resolve=>{document.body.dataset.waiting='yes';window.finish=()=>resolve(read.call(this))})}
    }""")
    click('逐份检查剩余文件')
    p.wait_for_selector('body[data-waiting]')
    assert digest.input_value()=='' and out.locator('button',has_text='复制对接摘要').is_disabled()
    click('停止查询')
    assert digest.count()==0
    p.evaluate('window.finish()')
    assert '已停止' in out.inner_text() and '整批未通过' not in out.inner_text()
    assert not errors,errors
    b.close()
