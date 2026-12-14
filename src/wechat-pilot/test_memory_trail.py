"""Order trail isolation across batch, time, party and topic."""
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
    p.get_by_label('原话关键词').fill('明天')
    first=[line(1,'订单A1 我明天发报价',1),line(2,'订单A1 报价改到周五',2),
           line(3,'订单A1 我已经发送报价',3),line(4,'订单A1 报价取消',4)]
    next_batch=[line(5,'订单A2 报价取消',2),line(6,'订单A1 发票取消',2),
                line(7,'订单A1 报价取消了',2,chat_id='c2'),
                row(8,text='订单A1 取消报价',time='2024-03-02T09:00:00'),
                line(9,'订单A1 报价延期',1),line(10,'订单A1 报价未取消',2),
                line(11,'订单A1 我下周提交报价',5),line(12,'订单A1 报价作废',6),
                line(13,'订单A1 报价停止',3,tz='+08:00')]
    run(next_batch,first)
    fold=out.get_by_text('核对同单后续 · 3 条',exact=True)
    fold.click()
    out.get_by_text('订单A1 报价取消',exact=True).wait_for()
    assert out.locator('article details p').all_text_contents()==[r['text'] for r in first[1:]]
    fold.click()
    out.get_by_text('订单A1 报价取消',exact=True).wait_for(state='detached')
    p.get_by_label('原话关键词').fill('')
    run([line(1,'Order #AX1 I will send the quote tomorrow.',1),line(2,'Order #AX1 I sent the quote.',2)])
    out.get_by_text('核对同单后续 · 1 条',exact=True).click()
    out.get_by_text('Order #AX1 I sent the quote.',exact=True).wait_for()
    run([line(1,'订单A1 我明天发报价',1),line(2,'订单A1 报价取消',2),
         line(3,'订单A1 我下周发送报价',2),line(4,'订单A1 我保证发送报价',2),
         line(5,'订单A1 报价作废',3)])
    out.locator('article').first.wait_for()
    assert out.locator('article').count()==3 and '核对同单后续' not in out.inner_text()
    assert not errors,errors
    b.close()
