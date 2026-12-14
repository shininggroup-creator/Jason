"""Meeting judgments are sample-specific and do not leak into table rows."""
import secrets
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
        ['2009-01-01 08:00','甲','我','你好'],
        ['2010-05-03 08:00','甲','对方','我们是在广州展会认识的'],
        ['2011-05-03 08:00','甲','对方','我们是通过老许介绍认识的'],
        ['2012-01-01 09:00','甲','我','我们在读书会加了微信'],
        ['2009-01-04 13:00','甲','我','我们是在别处认识的吗？'],
        ['2009-01-05 12:00','甲','我','我们不是在这里认识的'],
        ['2009-01-06 12:00','甲','我','我们是在转账时认识的'],
        ['2009-01-07 12:00','甲乙','对方','我是错误代号介绍来的'],
        ['2010-01-01 08:00','乙','对方','很高兴认识你']]
    p.evaluate('data=>initialize(data,false)',data)
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    query('我和甲怎么认识的')
    def mark(i,v):
        p.get_by_label('相识核对 #'+str(i),exact=True).select_option(v)
        p.wait_for_selector('main:not([inert])',state='attached')
    mark(2,'我认可')
    mark(3,'认错人')
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    query('我和甲怎么认识的')
    assert p.get_by_label('相识核对 #2',exact=True).input_value()=='我认可'
    assert p.get_by_label('相识核对 #3',exact=True).input_value()=='认错人'
    click('关闭')
    p.click('#vault summary')
    secret=secrets.token_urlsafe(20)
    p.fill('#pass',secret)
    p.fill('#repeat',secret)
    with p.expect_download() as dl:p.click('#export')
    payload=dl.value.path().read_bytes()
    p.click('#demo')
    assert p.evaluate('meetingMarks.size===0')
    p.locator('#bundle').set_input_files(dict(name='test.jsa',mimeType='application/octet-stream',buffer=payload))
    p.fill('#pass',secret)
    p.click('#recover')
    p.wait_for_selector("#vaultHint:text('已在临时视图')")
    assert p.evaluate("meetingMarks.size===2&&meetingMarks.get(2)==='认错人'")
    query('我和甲怎么认识的')
    p.locator('.rejectedMeetings summary').click()
    mark(3,'')
    assert p.evaluate('meetingMarks.size===1&&dirty')
    assert not p.evaluate("validMeetingMarks([[0,'我认可'],[0,'认错人']],snapshotData().data)")
    click('关闭')
    query('大表回顾')
    text='时间,联系人代号,发言方,内容\n'+'\n'.join(','.join(row) for row in reversed(data))
    p.get_by_label('选择回顾表格').set_input_files(dict(name='history.csv',mimeType='text/csv',buffer=text.encode()))
    p.get_by_label('看双方往来').check()
    p.get_by_label('限定联系人代号').fill('甲')
    click('开始回顾')
    p.locator('.meetingEvidence summary').click()
    assert not p.locator('.meetingEvidence select').count()
    assert not errors,errors
    b.close()
