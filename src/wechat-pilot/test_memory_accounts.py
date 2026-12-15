"""Keep distinct introduction accounts and speakers without inferring contradiction."""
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
        ['2011-06-03 08:00','甲','对方','我们是通过老陈介绍认识的'],
        ['2010-03-02 09:00','甲','我','我们是通过老许介绍认识的。'],
        ['2012-03-02 09:00','甲','我','我们是通过老许介绍认识的'],
        ['2008-01-03 10:00','甲','对方','你好'],
        ['2010-04-02 09:00','甲','对方','我们是通过老许介绍认识的'],
        ['2017-10-03 10:00','甲','我','我是小林介绍来的'],
        ['2018-03-03 10:00','甲','对方','我是小李介绍来的'],
        ['2022-06-03 10:00','甲','我','我是小张介绍来的吗？']]
    p.evaluate('data=>initialize(data,false)',data)
    query('我和甲怎么认识的')
    box=p.locator('.meetingEvidence')
    def verify():
        text=box.inner_text()
        assert '4 种说法' in text and '同样措辞共 3 条' in text,text
        assert '2012-03' not in text and '小张' not in text
        assert text.index('2010-03')<text.index('2010-04')<text.index('2011-06')
        assert '小李' not in text
        click('更多介绍人线索')
        assert '小李' in box.inner_text()
    verify()
    click('关闭')
    query('大表回顾')
    text='时间,联系人代号,发言方,内容\n'+'\n'.join(','.join(row) for row in reversed(data))
    p.get_by_label('选择回顾表格').set_input_files(dict(name='sample.csv',mimeType='text/csv',buffer=text.encode()))
    p.get_by_label('看双方往来').check()
    p.get_by_label('限定联系人代号').fill('甲')
    click('开始回顾')
    box.locator('summary').click()
    verify()
    assert box.get_by_role('button',name='核对当天上下文').count()==6
    assert not errors,errors
    b.close()
