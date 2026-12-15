"""Delay evidence and calendar preview."""
import json
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':860})
    p.set_default_timeout(4000)
    url='https://pilot.test/'
    errors=[]
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('dialog',lambda d:d.accept())
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    data=[]
    def thread(name,*messages):
        for i,m in enumerate(messages):
            data.append(['2026-12-02 09:%02d'%i,name,'我' if m.startswith('>') else '对方',m.lstrip('>')])
    thread('甲','订单A 延期到明天','订单A 延期至后天','订单B 推迟到明天','订单B 恢复原计划','订单C 不延期','订单D 延期到明天吗？','订单A 和订单B 延期到明天','型号A 推迟到后天','订单A/B 推迟至明天','>订单A 推迟到明天')
    thread('乙','订单A 延期到明天')
    thread('丙','订单A 推迟到明天')
    data.append(['2026-12-03 09:10','甲','对方','订单A 取消'])
    p.locator('footer input').set_input_files(dict(name='sample.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("3 位联系人")')
    p.evaluate("profiles.set('丙',{group:'家人',note:''});render()")
    def query(q):
        p.fill("section input",q)
        p.press("section input","Enter")
    def field(s):
        return p.get_by_label(s,exact=True)
    query('流程 交货验收')
    field('订单或项目代号').fill('A')
    field('联系人代号（选填）').fill('甲')
    field('第 0 天').fill('2026-12-01')
    p.get_by_role('button',name='确认建立事项').click()
    p.wait_for_selector('#tool',state='hidden')
    before=p.evaluate("workItems")
    p.locator('nav button').first.click()
    p.fill('#day','2026-12-02')
    query('延期核对')
    box=p.locator('#delayList')
    card=box.locator('article').filter(has_text='甲 · 订单 A')
    assert '晚 3 天' in card.inner_text(),box.inner_text()
    assert '较早记录 1 条' in card.inner_text()
    assert '丙' not in box.inner_text() and '订单 C' not in box.inner_text()
    assert box.get_by_text('预览流程改期').count()==2
    assert box.get_by_text('编号不明确',exact=False).count()==3
    assert '未匹配' in box.locator('article').filter(has_text='乙 · 订单 A').inner_text()
    assert p.evaluate("delayGroups('2026-12-02').filter(g=>g.order&&g.day).length")==2
    card.get_by_text('预览流程改期').first.click()
    assert field('这一步改到哪天').input_value()=='2026-12-04'
    assert '2026-12-04' in p.inner_text('#shiftPreview')
    p.click('#toolClose')
    assert before==p.evaluate('workItems')
    p.fill('#day','2026-12-03')
    query('延期核对')
    assert '取消' in card.inner_text() and not box.get_by_text('预览流程改期').count()
    for text in ['延期到2027-02-29','推迟至明天或后天','预计延期到明天','延期至2027-01-033','延期到昨天','延期到明天还是后天']:
        assert not p.evaluate("msg=>newDeliveryDay({msg,at:'2026-12-02'})",text)
    assert p.evaluate("msg=>newDeliveryDay({msg,at:'2026-12-02'})",'推迟至2027年1月3日')=='2027-01-03'
    for text in ['不会推迟','没有延期','不再延迟']:
        assert not p.evaluate("s=>delaySignal(s)",text)
    p.evaluate("rows.find(x=>x.name==='甲'&&x.msg==='订单A 延期到明天').at=rows.find(x=>x.msg==='订单A 延期至后天').at")
    assert not p.evaluate("delayGroups('2026-12-02').find(g=>g.order==='A'&&g.history[0].name==='甲').day")
    assert not errors,errors
    b.close()
