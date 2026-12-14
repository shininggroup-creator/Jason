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
    p.evaluate('''()=>{window.copies=[];Object.defineProperty(navigator,'clipboard',{value:{writeText:async v=>copies.push(v)}})}''')
    out.get_by_text('预览对接摘要',exact=True).click()
    digest=p.get_by_label('对接摘要内容')
    copy=out.get_by_text('复制对接摘要',exact=True)
    assert '已核对 0 / 11 项' in digest.input_value() and '相符' not in digest.input_value()
    assert 'SQLite · 未对照' in digest.input_value() and '整批编号未核对' in digest.input_value()
    total.fill('6')
    out.get_by_text('一次填入七类预期数量',exact=True).click()
    bulk=p.get_by_label('按顺序输入文字、图片、语音、文件消息、其他、系统消息、视频的数量')
    save=out.get_by_text('下载数量回执',exact=True)
    for bad in ('4 1 1 0 0 0 0'+' '*200+'9','4 1 1 0 0 0','4 1 1 0 0 0 0 0','4 1 -1 0 0 0 0','4 1,000 1 0 0 0 0','4 1 1 0 0 0 私有内容'):
        bulk.fill(bad)
        click('应用七项数量')
        assert save.is_disabled() and not p.get_by_label('预期文字',exact=True).input_value()
    bulk.fill('4\t1 1\n0 0 0 0')
    click('应用七项数量')
    assert save.is_enabled() and '已核对 8 / 11 项' in out.inner_text()
    assert '已填项数量相符' in out.inner_text()
    total.fill('7')
    assert copy.is_disabled() and not digest.input_value()
    assert '七类预期合计 6，与预期消息总数不符' in out.inner_text() and save.is_disabled()
    total.fill('6')
    bulk.fill('3 1 2 0 0 0 0')
    assert save.is_disabled()
    click('应用七项数量')
    with p.expect_download() as dl:
        click('下载数量回执')
    receipt=dl.value.path().read_text(encoding='utf-8-sig')
    assert '七类预期合计 6 · 与预期消息总数一致' in receipt
    assert '差额 文字 +1、语音 -1' in receipt and '私有内容' not in receipt
    assert not p.evaluate('copies.length')
    copy.click()
    assert p.evaluate('copies')==[digest.input_value()]
    short=digest.input_value()
    assert '差额 文字 +1、语音 -1' in short and '已核对 8 / 11 项' in short
    assert all(x not in short for x in ['无匹配','验证码测试','示例','私有内容','abc123456abc','jsonl','消息总数 6'])
    p.evaluate('''()=>{navigator.clipboard.writeText=async()=>{throw Error('sensitive')}}''')
    copy.click()
    assert '请手动复制' in out.inner_text() and 'sensitive' not in out.inner_text()
    assert digest.evaluate('el=>el.selectionStart===0&&el.selectionEnd===el.value.length')
    total.fill('invalid')
    assert copy.is_disabled() and not digest.input_value() and '请手动复制' not in out.inner_text()
    assert not errors,errors
    b.close()
