"""Follow-up drafts only live inside the active query."""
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
    p.evaluate("""()=>initialize([['2024-03-01 10:00','本机甲','我','示例']],false)""")
    query('我答应了谁')
    out=p.locator('#toolBody')
    def run(*parts):
        p.get_by_label('选择多份记忆文件').set_input_files([dict(name=str(i)+'.jsonl',mimeType='application/json',buffer='\n'.join(map(json.dumps,part)).encode()) for i,part in enumerate(parts)])
        click('开始跨批查询')
        p.wait_for_selector('#toolBody:has-text("可查私聊"),#toolBody:has-text("冲突")')
    def line(i,msg,day,**kw):
        return row(i,text=msg,time=f'2024-03-{day:02d}T08:00:00',direction='self',sender_id='self',**kw)

    run([line(i,'订单A'+str(i)+' 我明天发报价',i) for i in range(1,13)])
    click('下一页')
    marks=p.get_by_label('标记这条承诺')
    marks.first.select_option('keep')
    out.get_by_text('建立个人待办',exact=True).click()
    title=p.get_by_label('待办短标题')
    at=p.get_by_label('下次核对时间（选填）',exact=True)
    title.fill('验证码示例')
    assert '疑似敏感标题' in out.inner_text()
    resume=out.get_by_text('继续待办草稿',exact=True)
    assert not resume.is_visible()
    title.fill('核实新方案')
    at.fill('2099-01-02T10:00')
    assert resume.is_visible()
    click('上一页')
    out.get_by_text('订单A1 我明天发报价',exact=True).wait_for()
    assert not title.count()
    p.get_by_label('按人工标记筛选').select_option('done')
    click('继续待办草稿')
    title.wait_for()
    assert title.input_value()=='核实新方案' and at.input_value()=='2099-01-02T10:00'
    assert '第 2 / 2 页' in out.inner_text()
    assert not p.evaluate("JSON.stringify(snapshotData()).includes('核实新方案')")
    click('撤销上次标记')
    title.wait_for()
    assert title.is_disabled() and '标记尚未核实保存' not in out.inner_text()
    p.evaluate("window.confirm=()=>false")
    p.locator('#toolClose').click()
    click('开始跨批查询')
    click('放弃这条草稿')
    assert title.input_value()=='核实新方案'
    marks.first.select_option('keep')
    title.wait_for()
    assert title.is_enabled() and title.input_value()=='核实新方案'
    p.evaluate('window.confirm=()=>true')
    click('确认建立个人待办')
    out.get_by_text('已暂存到跟进',exact=False).wait_for()
    assert not resume.is_visible()
    out.get_by_text('调整个人待办',exact=True).click()
    edit=p.get_by_label('调整待办标题')
    edit.fill('核实另一方案')
    click('上一页')
    click('继续待办草稿')
    edit.wait_for()
    assert edit.input_value()=='核实另一方案'
    click('放弃这条草稿')
    assert not resume.is_visible()
    assert p.evaluate("workItems.length===1&&workItems[0].subject==='核实新方案'")
    assert not errors,errors
    b.close()
