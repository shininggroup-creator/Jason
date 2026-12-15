"""Cross-batch ordering, fail-closed identity and counts."""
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
    first=[row(i,text='书店线索'+str(i)) for i in range(1,110)]
    second=[row(i,text='书店线索'+str(i)) for i in range(110,210)]
    second.append(row(210,time='2020-01-01T00:00:00',text='开业了'))
    second.append(row(211,chat_id='g1',chat_type='group',text='群内提示'))
    run(second,first)
    out.locator('article').first.wait_for()
    t=out.inner_text()
    assert '匹配 210 条' in t and '第 1 / 21 页' in t and '开业了' in t and '群内提示' not in t
    jump=p.get_by_label('跳到第几页')
    jump.fill('22')
    click('跳转到该页')
    assert '整数页码' in out.inner_text()
    jump.fill('11')
    jump.press('Enter')
    out.get_by_text('书店线索100',exact=True).wait_for()
    assert '书店线索109' in out.inner_text()
    click('下一页')
    out.get_by_text('书店线索110',exact=True).wait_for()
    click('看最近记录')
    out.get_by_text('书店线索209',exact=True).wait_for()
    assert '书店线索209' in out.inner_text()
    click('2023 年 209 条')
    out.get_by_text('本年首条匹配',exact=True).wait_for()
    assert '书店线索1' in out.locator('article').nth(1).inner_text()
    p.get_by_label('导出年份').fill('2020')
    assert '书店线索209' not in out.inner_text()
    run(first,second)
    out.locator('article').first.wait_for()
    assert '匹配 1 条' in out.inner_text() and '开业了' in out.inner_text()
    for conflict in [row(1),row(212,sender_id='p2'),row(212,chat_type='group')]:
        run(first,[conflict])
        assert '第 2 份第 1 行' in out.inner_text() and not out.locator('article').count()
    assert not errors,errors
    b.close()
