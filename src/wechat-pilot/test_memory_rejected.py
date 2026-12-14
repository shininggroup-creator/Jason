"""Recompute identity evidence, wishes and statistics after judgment changes."""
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
    data=[
        ['2011-01-01 09:00','甲','我','我想开书店'],
        ['2012-01-01 09:00','甲','对方','我是小陈介绍来的'],
        ['2014-01-01 09:00','甲','我','我希望开书店'],
        ['2018-01-01 09:00','甲','对方','我们是在展会认识的']]
    p.evaluate('data=>initialize(data,false)',data)
    query('我和甲怎么认识的')
    out=p.locator('#toolBody')
    def mark(i,v):
        p.get_by_label('相识核对 #'+str(i),exact=True).select_option(v)
    mark(1,'认错人')
    assert '按年回看 · 3 个年份' in out.inner_text()
    mark(2,'说法有误')
    ev=out.locator('.meetingEvidence')
    assert '2011' not in ev.inner_text() and '小陈' not in ev.inner_text()
    assert '2014' in ev.inner_text() and '2012 年' in out.inner_text()
    click('反复提到的愿望')
    assert '找到 0 组' in out.inner_text()
    click('人物关系')
    out.locator('.rejectedMeetings summary').click()
    mark(1,'')
    click('反复提到的愿望')
    assert '找到 1 组' in out.inner_text()
    click('关闭')
    p.evaluate("meetingMarks.set(0,'认错人')")
    query('大表回顾')
    text='时间,联系人代号,发言方,内容\n'+'\n'.join(','.join(row) for row in reversed(data))
    p.get_by_label('选择回顾表格').set_input_files(dict(name='source.csv',mimeType='text/csv',buffer=text.encode()))
    p.get_by_label('看双方往来').check()
    p.get_by_label('限定联系人代号').fill('甲')
    click('开始回顾')
    ev.locator('summary').click()
    assert '小陈' not in ev.inner_text() and '2011' not in ev.inner_text()
    assert '双方往来 3 条' in out.inner_text() and '小陈' in out.inner_text()
    assert not errors,errors
    b.close()
