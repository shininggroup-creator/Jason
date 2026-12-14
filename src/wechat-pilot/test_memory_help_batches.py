"""Directional help filtering across separate files."""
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
    def mine(i,text):
        return row(i,text=text,direction='self',sender_id='self')
    parts=[[mine(1,'谢谢你帮我找到了书店'),row(2,text='我明天帮你找书店'),row(3,text='我没帮你找到了')],
           [row(4,text='我已经帮你找到了书店'),mine(5,'你能帮我找书店吗？'),mine(6,'我已经帮你找到了租户'),row(7,text='你能帮我找租户吗？')]]
    mode=p.get_by_label('帮助方向')
    scope=p.get_by_label('帮助线索类别')
    mode.select_option('receiving')
    run(*parts)
    out.get_by_text('我的回顾 · 待核对',exact=True).wait_for()
    assert out.locator('article').count()==4 and '租户' not in out.inner_text()
    scope.select_option('我的求助')
    run(*parts)
    out.locator('article').first.wait_for()
    assert out.locator('article').count()==1 and '我的回顾 1 条' in out.inner_text()
    mode.select_option('giving')
    assert scope.input_value()=='' and out.locator('article').count()==0
    run(*parts)
    out.get_by_text('我自述完成 · 待核对',exact=True).wait_for()
    assert out.locator('article').count()==2 and '书店' not in out.inner_text()
    assert not errors,errors
    b.close()
