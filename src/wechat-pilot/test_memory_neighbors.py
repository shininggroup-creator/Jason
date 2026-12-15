"""Read adjacent same-day private messages across batches."""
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
    p.get_by_label('原话关键词').fill('答应')
    run([row(5,text='我答应帮忙'),row(6,text='其他会话',chat_id='c2'),row(7,text='验证码测试'),row(8,text='后来取消',sender_id='self',direction='self')],
        [row(1,text='前一天',time='2023-07-31T23:59:59'),row(2,text='帮忙看看'),row(3,text='群消息',chat_id='cg',chat_type='group'),row(4,text='',kind='voice')])
    fold=out.locator('article details')
    fold.locator('summary').click()
    fold.get_by_text('后来取消',exact=True).wait_for()
    t=fold.inner_text()
    assert t.index('帮忙看看')<t.index('我答应帮忙')<t.index('后来取消')
    assert '序号不连续' in t and '本条' in t
    assert all(x not in t for x in ('其他会话','前一天','验证码测试','群消息'))
    fold.locator('summary').click()
    p.wait_for_selector('article details p',state='detached')
    assert not errors,errors
    b.close()
