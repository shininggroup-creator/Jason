"""Focus on one thread, preserve filters and restore the page without rescanning."""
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
    p.get_by_label('原话关键词').fill('线索')
    run([row(i,text='线索'+str(i)) for i in range(1,12)],
        [row(12,text='线索甲',chat_id='c2'),row(13,time='2024-01-01T00:00:00',text='线索乙',chat_id='c2'),row(14,text='无关',chat_id='c2')])
    click('下一页')
    out.get_by_text('线索乙',exact=True).wait_for()
    out.locator('article').last.get_by_text('只看这个会话').click()
    out.get_by_text('线索甲',exact=True).wait_for()
    assert out.locator('article').count()==2 and '当前会话匹配 2 条' in out.inner_text()
    assert '无关' not in out.inner_text() and '线索11' not in out.inner_text()
    click('2024 年 1 条')
    out.get_by_text('本年首条匹配',exact=True).wait_for()
    click('返回全部匹配')
    out.get_by_text('线索11',exact=True).wait_for()
    assert '第 2 / 2 页' in out.inner_text()
    out.get_by_text('按会话查看 · 2 个').click()
    p.get_by_label('查匹配会话代号').fill('c1')
    click('c1 · 11 条 · 2023-08-01')
    out.get_by_text('线索1',exact=True).wait_for()
    assert '线索乙' not in out.inner_text()
    assert not errors,errors
    b.close()
