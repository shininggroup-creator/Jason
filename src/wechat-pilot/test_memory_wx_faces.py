"""Per-chat photo confirmation, exact matches and masking."""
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
    p.evaluate("""()=>{initialize([['2026-01-01 09:00','c1','对方','示例']],false,[],{profiles:new Map()}); const c=document.createElement('canvas');c.width=c.height=112;profiles.set('c1',{...profile('c1'),photo:c.toDataURL('image/jpeg').split(',')[1]})}""")
    query('跨批查记忆')
    out=p.locator('#toolBody')
    def run(*parts):
        p.get_by_label('选择多份记忆文件').set_input_files([dict(name=str(i)+'.jsonl',mimeType='application/json',buffer='\n'.join(map(json.dumps,part)).encode()) for i,part in enumerate(parts)])
        click('开始跨批查询')
        p.wait_for_selector('#toolBody:has-text("可查私聊"),#toolBody:has-text("冲突")')
    p.get_by_label('原话关键词').fill('线索')
    batch=[row(1,text='线索甲'),row(2,text='线索乙',chat_id='C1')]
    control=out.get_by_label('已核实此会话')
    photos=out.locator('canvas[data-photo=true]')
    run(batch)
    out.get_by_text('线索甲',exact=True).wait_for()
    assert not photos.count() and not control.count()
    out.locator('article').filter(has_text='线索甲').get_by_role('button',name='只看这个会话').click()
    control.check()
    photos.nth(1).wait_for()
    click('返回全部匹配')
    out.locator('article canvas[data-photo=true]').wait_for()
    assert not out.locator('article').filter(has_text='线索乙').locator('canvas').count()
    out.get_by_text('按会话查看 · 2 个').click()
    out.locator('details button canvas[data-photo=true]').wait_for()
    out.locator('article').filter(has_text='线索甲').get_by_role('button',name='只看这个会话').click()
    control.uncheck()
    assert not out.locator('canvas').count()
    run(batch[:1])
    assert not control.is_checked()
    control.check()
    photos.first.wait_for()
    p.get_by_label('用临时编号隐藏全部会话代号').check()
    run(batch[:1])
    out.get_by_text('线索甲',exact=True).wait_for()
    assert not control.count() and not out.locator('canvas').count()
    click('只核对全部文件数量')
    assert not control.count() and not out.locator('canvas').count()
    assert not errors,errors
    b.close()
