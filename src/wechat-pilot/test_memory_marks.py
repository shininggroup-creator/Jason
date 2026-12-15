"""Select verified memory statements from a large table into the current private sample."""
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
    query('我们的记忆')
    click('从大表回顾')
    head='时间,联系人代号,发言方,内容\n'
    click('关闭')
    p.evaluate("""()=>initialize([['2013-01-01 10:00','甲','我','我想开书店'],['2010-01-01 10:00','丙','对方','无关']],false)""")
    query('大表回顾')
    text=head+'''2013-01-01 10:00,甲,我,我想开书店
2013-01-01 10:00,甲,我,我想开书店
2015-01-01 10:00,乙,我,我想开书店
2023-02-01 10:00,甲,我,我不再想开书店了
2024-03-01 10:00,甲,对方,我想开书店
'''
    p.get_by_label('选择回顾表格').set_input_files(dict(name='table.csv',mimeType='text/csv',buffer=text.encode()))
    p.get_by_label('表格主题').fill('书店')
    p.get_by_label('看双方往来').check()
    click('开始回顾')
    def mark(n,v):
        p.get_by_label('记忆标记 · 第 '+str(n)+' 条',exact=True).select_option(v)
    mark(1,'过往')
    mark(2,'认可')
    assert '不能重复记入' in p.inner_text('#memoryResult')
    mark(3,'认可')
    assert '一次只核对一位联系人' in p.inner_text('#memoryResult')
    mark(4,'认可')
    assert not p.get_by_label('记忆标记 · 第 5 条').count()
    assert '新增原话 1 条 · 更新标记 1 条' in p.inner_text('#memoryReview')
    assert p.get_by_role('button',name='确认记入本页').is_disabled()
    assert p.evaluate('!memoryMarks.size && rows.length===2')
    p.get_by_label('已核对代号和原话，确认对应同一人').check()
    click('确认记入本页')
    assert p.evaluate("rows.length===3&&memoryMarks.get(0)==='过往'&&memoryMarks.get(2)==='认可'&&dirty")
    click('查看记忆标记')
    click('认可')
    assert '不再想' in p.inner_text('#toolBody')
    click('过往')
    assert '2013' in p.inner_text('#toolBody')
    assert not errors,errors
    b.close()
