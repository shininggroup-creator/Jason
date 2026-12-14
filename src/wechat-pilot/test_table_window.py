"""Streaming CSV and TSV import with explicit bounds, invalidation and cancellation."""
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
    click('批量导入对话')
    picker=p.get_by_label('选择脱敏对话表格')
    p.get_by_label('按日期或联系人筛选大表').check()
    def load(data,name='history.csv'):
        picker.set_input_files(dict(name=name,mimeType='text/plain',buffer=data))
    def inspect(text):
        click('检查表格')
        p.wait_for_selector('#toolBody:has-text("'+text+'")',timeout=12000)
    head='时间,联系人代号,发言方,内容\r\n'
    old='2024-01-01 12:02,门店甲,我,"'+('历史记录'*20)+'"\r\n'
    recent='2026-12-01 08:00,门店甲,对方,"交期,可以""确定""吗？\r\n请回复"\r\n'
    data=(head+old*21000+recent+recent.replace('甲','乙')).encode()
    assert len(data)>5000000
    load(data)
    inspect('请提供有效')
    target=p.get_by_label('指定联系人代号',exact=True)
    target.fill('门店甲')
    inspect('未截断导入')
    p.get_by_label('起始日期',exact=True).fill('2026-12-01')
    p.get_by_label('结束日期',exact=True).fill('2026-12-01')
    inspect('全表 21002 条 · 范围内 1 条')
    assert p.evaluate('tool.scrollWidth<=tool.clientWidth')
    target.fill('门店丙')
    assert not p.get_by_text('确认批量导入').count()
    inspect('范围内 0 条')
    target.fill('门店甲')
    p.evaluate("""()=>{[...tool.querySelectorAll('button')].find(b=>b.textContent==='检查表格').click();[...tool.querySelectorAll('button')].find(b=>b.textContent==='停止检查').click()}""")
    assert '已停止检查' in p.inner_text('#toolBody')
    load(data+b'bad,record')
    inspect('第 21006 行')
    assert not p.get_by_text('确认批量导入').count()
    load(data)
    inspect('新增 1 条')
    click('确认批量导入')
    assert p.evaluate("""rows.length===1&&rows[0].name==='门店甲'&&rows[0].msg.includes('"确定"')""")
    assert not errors,errors
    b.close()
