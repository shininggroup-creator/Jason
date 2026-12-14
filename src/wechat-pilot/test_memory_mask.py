"""Temporary labels remain isolated across files without revealing IDs."""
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
        click('开始跨批查询')
        p.wait_for_selector('#toolBody:has-text("可查私聊"),#toolBody:has-text("冲突")')
    mask=p.get_by_label('用临时编号隐藏全部会话代号')
    first=[row(1,chat_id='abc123456abc',text='档案一'),row(2,chat_id='otherChat',text='档案二')]
    later=[row(3,chat_id='abc123456abc',text='后续文字'),row(4,chat_id='abc123456abc',text='验证码测试')]
    run(first,later)
    out.locator('article').first.wait_for()
    assert out.locator('article').count()==1
    mask.check()
    run(first,later)
    out.get_by_text('后续文字',exact=True).wait_for()
    assert out.locator('article').count()==3
    assert out.inner_text().count('临时会话 1 · 对方')==2 and '临时会话 2 · 对方' in out.inner_text()
    fold=out.locator('article details').first
    fold.locator('summary').click()
    fold.get_by_text('后续文字',exact=True).wait_for()
    assert '档案二' not in fold.inner_text()
    assert all(x not in out.inner_text() for x in ['验证码测试','abc123456abc','otherChat','s1 第'])
    run([row(1,text='全角１２３４５６'),row(2,text='验\u200b证码'),row(3,text='保留这条')])
    out.get_by_text('保留这条',exact=True).wait_for()
    assert out.locator('article').count()==1
    mask.uncheck()
    assert out.locator('article').count()==0
    assert not errors,errors
    b.close()
