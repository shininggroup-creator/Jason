"""WX1 directional promise review and topic filters."""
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
    query('我答应了谁')
    out=p.locator('#toolBody')
    def run(*parts):
        p.get_by_label('选择多份记忆文件').set_input_files([dict(name=str(i)+'.jsonl',mimeType='application/json',buffer='\n'.join(map(json.dumps,part)).encode()) for i,part in enumerate(parts)])
        click('开始跨批查询')
        p.wait_for_selector('#toolBody:has-text("可查私聊"),#toolBody:has-text("冲突")')
    def mine(i,text):
        return row(i,text=text,direction='self',sender_id='self')
    parts=[[mine(1,'我明天给你发报价'),mine(2,'如果有货，我明天发样品'),row(3,text='我稍后提交方案')],
           [mine(4,'I will send the invoice tomorrow.'),row(5,text='我会发报价吗？'),row(6,text='我已经发了报价'),row(7,text='I will send the quote if approved.'),row(8,text='我明天给你发报价'),mine(9,'我今天发烧了'),mine(10,'我会计明天发报价')]]
    mode=p.get_by_label('帮助方向')
    scope=p.get_by_label('帮助线索类别')
    assert mode.input_value()=='mine'
    run(*parts)
    out.get_by_text('发票 · 待核对',exact=True).wait_for()
    assert out.locator('article').count()==2 and '未判断是否履约' in out.inner_text()
    scope.select_option('报价')
    run(*parts)
    out.locator('article').first.wait_for()
    assert out.locator('article').count()==1 and 'c1 · 我' in out.inner_text()
    mode.select_option('theirs')
    assert not scope.input_value()
    run(*parts)
    out.get_by_text('方案 · 待核对',exact=True).wait_for()
    assert out.locator('article').count()==2 and 'c1 · 对方' in out.inner_text()
    assert '已经' not in out.inner_text() and 'approved' not in out.inner_text()
    p.keyboard.press('Escape')
    query('谁答应了我')
    assert mode.input_value()=='theirs'
    assert not errors,errors
    b.close()
