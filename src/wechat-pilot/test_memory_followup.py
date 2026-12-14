"""Manual private task creation with duplicate guard, cancellation and local persistence."""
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
    run([line(1,'订单A1 我明天发报价',1),line(2,'订单B2 我明天提交方案',2)])
    def mark(index,value):
        p.get_by_label('标记这条承诺').nth(index).select_option(value)
    mark(0,'keep')
    out.get_by_text('建立个人待办',exact=True).click()
    assert p.evaluate('workItems.length===0')
    title=p.get_by_label('待办短标题')
    assert title.input_value()==''
    title.fill('验证码测试')
    click('确认建立个人待办')
    assert '非敏感短标题' in out.inner_text()
    title.fill('核实样品交期')
    at=p.get_by_label('下次核对时间（选填）',exact=True)
    at.fill('2020-01-01T10:00')
    click('确认建立个人待办')
    assert '未来的本机时间' in out.inner_text()
    at.fill('2099-01-01T10:00')
    p.evaluate('window.confirm=()=>false')
    click('确认建立个人待办')
    assert p.evaluate('workItems.length===0')
    p.evaluate('window.confirm=()=>true')
    click('确认建立个人待办')
    out.get_by_text('已暂存到跟进',exact=False).wait_for()
    w=p.evaluate('workItems[0]')
    assert w['party']==w['project']==w['workNote']=='' and w['source'] is None
    assert w['subject']=='核实样品交期' and w['scope']=='个人' and '订单A1' not in str(w)
    assert p.evaluate('dirty&&rows.length===1&&checkWork(workItems[0],1)')
    mark(0,'done')
    mark(0,'keep')
    out.get_by_text('本次查询已建个人待办',exact=False).wait_for()
    mark(1,'keep')
    out.get_by_text('建立个人待办',exact=True).click()
    title.fill('核实样品交期')
    click('确认建立个人待办')
    assert '已有同名' in out.inner_text() and p.evaluate('workItems.length===1')
    p.evaluate("""async()=>{
        snapshot=snapshotData();
        if(!await write('sample',snapshot))throw Error('test storage unavailable');
        active=true;
    }""")
    title.fill('确认交付日期')
    click('确认建立个人待办')
    out.get_by_text('已保存到跟进',exact=False).wait_for()
    assert p.evaluate("""async()=>{
        const local=await access('sample');
        return local.workItems.length===2&&local.workItems[1].subject==='确认交付日期'&&
            !JSON.stringify(local).includes('订单B2')&&local.data.length===1;
    }""")
    first=out.locator('article').first
    first.get_by_text('调整个人待办',exact=True).click()
    title=first.get_by_label('调整待办标题')
    at=first.get_by_label('调整核对时间（留空取消时间）')
    assert title.input_value()==w['subject'] and at.input_value()==w['startAt']
    click('确认调整个人待办')
    assert '标题和时间没有变化' in first.inner_text()
    title.fill('确认交付日期')
    click('确认调整个人待办')
    assert '已有同名' in first.inner_text()
    title.fill('核实新交期')
    at.fill('2099-03-04T08:20')
    p.evaluate('window.confirm=()=>false')
    click('确认调整个人待办')
    assert p.evaluate('workItems[0].subject')==w['subject']
    p.evaluate('window.confirm=()=>true')
    click('确认调整个人待办')
    first.get_by_text('核实新交期 · 2099-03-04 08:20').wait_for()
    assert first.get_by_label('标记这条承诺').input_value()=='keep'
    assert p.evaluate("""async id=>{
        const local=await access('sample'),updated=local.workItems.find(w=>w.id===id);
        return local.workItems.length===2&&updated.subject==='核实新交期'&&updated.log.length===2&&
            updated.startAt==='2099-03-04T08:20'&&updated.source===null&&!updated.party&&
            !JSON.stringify(updated.log).includes('核实样品交期');
    }""",w['id'])
    first.get_by_text('调整个人待办',exact=True).click()
    at.fill('')
    click('确认调整个人待办')
    first.get_by_text('核实新交期 · 未安排时间').wait_for()
    first.get_by_text('调整个人待办',exact=True).click()
    title.fill('不应覆盖')
    p.evaluate("id=>{workItems=workItems.map(x=>x.id===id?{...x}:x)}",w['id'])
    click('确认调整个人待办')
    assert '事项已变化' in first.inner_text()
    assert p.evaluate("workItems.every(x=>x.subject!=='不应覆盖')")
    assert not errors,errors
    b.close()
