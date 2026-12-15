"""Local counts-only acceptance and cross-file conflicts."""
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
    summary=out.inner_text()
    for expected in ['2 份 · 6 条','私聊 2 个','群聊 1 个','text 4','image 1','voice 1','时区未知 6','发言方未知 1','可查私聊文字 1 条','过滤 2 条','代号触发过滤 1 条']:
        assert expected in summary,expected
    assert not out.locator('article').count()
    assert all(t not in summary for t in ['abc123456abc','验证码测试','示例','0.jsonl'])
    run(a,[item])
    assert '冲突' in out.inner_text() and '跨批结构通过' not in out.inner_text()
    click('关闭')
    query('核对微信记录')
    assert not out.get_by_text('开始跨批查询',exact=True).count()
    assert not out.get_by_label('原话关键词').count()
    run([row(1,text='全角１２３４５６'),row(2,text='验\u200b证码'),row(3,text='可核对')])
    assert '可查私聊文字 1 条' in out.inner_text() and '过滤 2 条' in out.inner_text()
    assert not out.locator('article').count() and '全角' not in out.inner_text()
    assert not errors,errors
    b.close()
