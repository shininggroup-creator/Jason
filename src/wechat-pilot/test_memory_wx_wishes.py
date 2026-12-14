"""Cross-batch personal wishes require distinct days, exclude third-party statements."""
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
    def mine(i,text,year=2019):
        return row(i,text=text,sender_id='self',direction='self',time=str(year)+'-03-01T12:00:00')
    p.get_by_label('只查我反复提到的愿望').check()
    run([mine(1,'我想开书店'),mine(2,'我想开餐馆'),mine(3,'我想开餐馆'),row(4,text='我想开餐馆')],
        [mine(5,'我希望开书店',2021),mine(6,'我不想开书店了',2022),mine(7,'我想开餐馆？',2023)])
    out.get_by_text('可能改口 · 待核对',exact=True).wait_for()
    t=out.inner_text()
    assert '开书店 · 2 天 · 2 个年份' in t and '餐馆' not in t and '匹配 3 条' in t
    assert out.locator('article').count()==3
    run([mine(1,'我想开书店'),mine(2,'我不想开书店了',2020)])
    assert '跨批找到 0 组' in out.inner_text()
    base=[mine(1,'我想开书店'),mine(2,'我计划开书店',2020)]
    done=mine(3,'我终于实现了开一家书店的梦想。',2022)
    run([done],base+[mine(4,'我不想开书店了',2021),mine(5,'我实现了开书店的愿望？',2023),row(6,text='我实现了开书店的愿望')])
    out.get_by_text('自述已实现 · 待核对',exact=True).wait_for()
    out.get_by_text('最近线索 · 自述已实现',exact=True).click()
    assert '开书店 · 2 天' in out.inner_text() and '匹配 4 条' in out.inner_text()
    assert '2021-03-01 · 可能改口' in out.inner_text()
    run(base,[done,mine(4,'我以前想开书店',2023)])
    assert '最近线索 · 回忆当年的愿望' in out.inner_text()
    run(base,[done,mine(4,'我想开书店',2022)])
    assert '同日多种说法，先后待核对' in out.inner_text()
    run([base[0],done])
    assert '跨批找到 0 组' in out.inner_text()
    other=dict(mine(20,'我不想开书店了',2025),chat_id='c2')
    nearby=dict(mine(21,'另有安排',2025),chat_id='c2')
    run([mine(i,'我想开书店',2000+i) for i in range(1,13)],[other,nearby])
    out.get_by_text('最近线索 · 可能改口',exact=True).click()
    button=out.get_by_role('button',name='2025-03-01 · 可能改口 · 核对原话')
    latest=out.get_by_role('button',name='2012-03-01 · 当时表达愿望 · 核对原话')
    latest.click()
    marked=out.locator('article').filter(has_text='愿望线索原话')
    marked.get_by_text('我想开书店',exact=True).wait_for()
    assert '第 2 / 2 页' in out.inner_text() and '2012-03-01' in marked.inner_text()
    click('返回愿望时间线')
    assert latest.evaluate('b=>b===document.activeElement') and '第 1 / 2 页' in out.inner_text()
    click('下一页')
    out.get_by_text('我不想开书店了',exact=True).wait_for()
    out.locator('article').first.get_by_text('只看这个会话').click()
    out.get_by_text('看最近记录',exact=True).click()
    button.click()
    marked.get_by_text('我不想开书店了',exact=True).wait_for()
    assert '另有安排' not in out.inner_text()
    marked.get_by_text('查看当天前后文').click()
    marked.get_by_text('另有安排',exact=True).wait_for()
    click('返回愿望时间线')
    assert '当前会话匹配 12 条' in out.inner_text() and '第 2 / 2 页' in out.inner_text()
    assert '另有安排' not in out.inner_text() and button.evaluate('b=>b===document.activeElement')
    click('返回全部匹配')
    assert '第 2 / 2 页' in out.inner_text()
    run([mine(i+1,'我想学科目'+str(i%7),2020+i//7) for i in range(14)])
    heads=out.get_by_text('最近线索 · 当时表达愿望',exact=True)
    assert heads.count()==6,out.inner_text()
    heads.first.click()
    click('更多愿望')
    assert heads.count()==7 and heads.first.evaluate('e=>e.parentElement.open')
    click('2021-03-01 · 当时表达愿望 · 核对原话')
    marked.get_by_text('返回愿望时间线').click()
    assert heads.first.evaluate('e=>e.parentElement.open')
    assert not errors,errors
    b.close()
