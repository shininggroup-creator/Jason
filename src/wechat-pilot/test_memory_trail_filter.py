"""Local promise filtering with overlapping evidence and scoped navigation."""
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
    run([line(1,'订单A1 我明天发报价',1),line(2,'订单A1 报价改到周五',2),
         line(3,'订单A1 我已经发送报价',3),line(4,'订单A1 报价取消',4)],
        [line(5,'订单B2 我明天提交方案',1,chat_id='c2'),line(6,'订单B2 我已经提交方案',2,chat_id='c2'),
         line(7,'我明天发报价',2),line(8,'订单C3 我明天提交方案',2)])
    trail=p.get_by_label('按后续线索筛选')
    trail.wait_for()
    assert '提到完成 · 2 条' in trail.inner_text()
    assert '提到取消 · 1 条' in trail.inner_text()
    for value,n,first in [('mixed',1,'订单A1 我明天发报价'),('none',1,'订单C3 我明天提交方案'),
                          ('unclear',1,'我明天发报价'),('有完成表述',2,'订单B2 我明天提交方案')]:
        trail.select_option(value)
        out.get_by_text(first,exact=True).wait_for()
        assert out.locator('article').count()==n
        assert f'当前显示 {n} / 4 条承诺线索' in out.inner_text()
    out.locator('article').last.get_by_text('只看这个会话').click()
    trail.select_option('有取消表述')
    out.get_by_text('订单A1 我明天发报价',exact=True).wait_for()
    assert '返回全部匹配' not in out.inner_text() and '按会话查看 · 1 个' in out.inner_text()
    trail.select_option('')
    out.get_by_text('订单C3 我明天提交方案',exact=True).wait_for()
    assert out.locator('article').count()==4 and p.evaluate('window.batchReads')==2
    assert not errors,errors
    b.close()
