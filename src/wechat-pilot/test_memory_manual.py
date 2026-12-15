"""Session-only manual review, scope, paging and undo."""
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
    def line(i,msg,day,**kw):
        return row(i,text=msg,time=f'2024-03-{day:02d}T08:00:00',direction='self',sender_id='self',**kw)
    p.evaluate("""()=>{
      const original=File.prototype.arrayBuffer;
      window.batchReads=0;
      File.prototype.arrayBuffer=function(){window.batchReads++;return original.call(this)}
    }""")
    items=[line(i,'订单A'+str(i)+' 我明天发报价',i) for i in range(1,12)]
    items.append(line(12,'订单B1 我明天提交方案',12,chat_id='c2'))
    run(items)
    review=p.get_by_label('按人工标记筛选')
    marks=p.get_by_label('标记这条承诺')
    review.select_option('pending')
    out.locator('article').first.get_by_text('只看这个会话').click()
    click('下一页')
    out.get_by_text('订单A11 我明天发报价',exact=True).wait_for()
    marks.first.select_option('skip')
    out.get_by_text('订单A1 我明天发报价',exact=True).wait_for()
    assert '当前会话匹配 10 条' in out.inner_text() and '误判 1' in out.inner_text()
    click('撤销上次标记')
    out.get_by_text('订单A11 我明天发报价',exact=True).wait_for()
    assert '当前会话匹配 11 条' in out.inner_text()
    marks.first.select_option('keep')
    review.select_option('keep')
    out.get_by_text('报价 · 需跟进',exact=True).wait_for()
    assert marks.count()==1 and marks.first.input_value()=='keep'
    marks.first.select_option('done')
    assert '当前筛选下没有承诺线索' in out.inner_text()
    review.select_option('done')
    out.get_by_text('报价 · 已核对',exact=True).wait_for()
    assert '待核对 11 · 需跟进 0 · 已核对 1 · 误判 0' in out.inner_text()
    assert p.evaluate('window.batchReads')==1
    run(items)
    assert '待核对 12 · 需跟进 0 · 已核对 0 · 误判 0' in out.inner_text()
    review.select_option('pending')
    click('下一页')
    out.get_by_text('订单B1 我明天提交方案',exact=True).wait_for()
    out.locator('article').last.get_by_text('只看这个会话').click()
    out.get_by_text('方案 · 待核对',exact=True).wait_for()
    marks.first.select_option('skip')
    assert '这个会话在当前筛选下已没有记录' in out.inner_text() and not marks.count()
    click('返回全部匹配')
    out.get_by_text('订单A11 我明天发报价',exact=True).wait_for()
    assert not errors,errors
    b.close()
