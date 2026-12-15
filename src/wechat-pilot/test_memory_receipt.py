"""Receipt must use only bounded counts, never input content."""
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
    def run(*parts):
        p.get_by_label('选择多份记忆文件').set_input_files([dict(name=str(i)+'.jsonl',mimeType='application/json',buffer='\n'.join(map(json.dumps,part)).encode()) for i,part in enumerate(parts)])
        click('只核对全部文件数量')
        p.wait_for_selector('#toolBody:has-text("可查私聊"),#toolBody:has-text("冲突")')
    p.get_by_label('原话关键词').fill('无匹配')
    a=[item,row(2,kind='voice',text=''),row(3,chat_id='abc123456abc'),row(4,text='验证码测试')]
    b2=[row(5,chat_type='group',chat_id='g1',sender_id='unknown',direction='unknown'),row(6,kind='image',text='')]
    run(a,b2)
    assert '原件序号间隔 0 处' in out.inner_text()
    out.get_by_text('与导出摘要对账',exact=True).click()
    total=p.get_by_label('预期消息总数')
    total.fill('7')
    p.get_by_label('预期文字',exact=True).fill('4')
    p.get_by_label('预期系统消息').fill('0')
    assert '差额 消息总数 -1' in out.inner_text()
    with p.expect_download() as dl:
        click('下载数量回执')
    receipt=dl.value.path().read_text(encoding='utf-8-sig')
    assert '已核对 3 / 11 项' in receipt and '系统消息 0 · 预期 0 · 差额 0' in receipt
    assert all(v not in receipt for v in ['无匹配','abc123456abc','验证码测试','示例','0.jsonl'])
    total.fill('6')
    assert '已填项数量相符' in out.inner_text()
    total.fill('3,000')
    assert '差额 消息总数 -2994' in out.inner_text()
    total.fill('私有内容')
    assert out.get_by_text('下载数量回执',exact=True).is_disabled()
    run(b2,a[:2])
    assert '原件序号间隔 1 处' in out.inner_text()
    out.get_by_text('定位序号间隔 · 显示 1 / 1 处').click()
    assert '未见序号 3 至 4 · 前一条 第 2 份第 2 行 · 后一条 第 1 份第 1 行' in out.inner_text()
    assert '未见序号' not in out.get_by_label('对接摘要内容').input_value()
    run([row(8,source_id='hiddenA'),row(9,source_id='hiddenB')],[row(6,source_id='hiddenA')])
    out.get_by_text('定位序号间隔 · 显示 3 / 3 处').click()
    assert '未见序号 7 · 前一条 第 2 份第 1 行 · 后一条 第 1 份第 1 行' in out.inner_text()
    assert '未见序号 1 至 8 · 该来源在所选范围内的开头' in out.inner_text()
    assert 'hidden' not in out.inner_text() and '0.jsonl' not in out.inner_text(),out.inner_text()
    run([row(i*2) for i in range(1,24)])
    out.get_by_text('定位序号间隔 · 显示 20 / 23 处').click()
    assert out.inner_text().count('未见序号 ')==20
    run([row(9007199254740991)])
    out.get_by_text('定位序号间隔 · 显示 1 / 1 处').click()
    assert '未见序号 1 至 9007199254740990' in out.inner_text()
    run(a,b2)
    assert '定位序号间隔' not in out.inner_text()
    run(a,[item])
    assert not out.get_by_text('下载数量回执',exact=True).count()
    p.get_by_label('整批总份数（选填）').fill('21')
    p.evaluate("""base=>{
      const transfer=new DataTransfer();
      for(let i=20;i>=0;i--){
       const rows=Array.from({length:i===20?1:20000},(_,j)=>{
        const seq=i*20000+j+1+(i===20?1:0);
        return JSON.stringify({...base,msg_id:'m'+seq,seq,line:seq});
       });
       transfer.items.add(new File([rows.join('\\n')],'wx1-'+String(i+1).padStart(4,'0')+'.jsonl'));
      }
      const picker=document.querySelector('#toolBody input[type=file]');
      picker.files=transfer.files;picker.dispatchEvent(new Event('change'));
    }""",item)
    click('只核对全部文件数量')
    out.get_by_text('定位序号间隔 · 显示 1 / 1 处').click(timeout=90000)
    assert '21 份 · 400001 条' in out.inner_text()
    assert '未见序号 400001 · 前一条 第 2 份第 20000 行（编号 0020） · 后一条 第 1 份第 1 行（编号 0021）' in out.inner_text()
    assert not out.locator('article').count()
    print('PASS 21 reversed synthetic batches, 400001 rows, gap across files')
    assert not errors,errors
    b.close()
