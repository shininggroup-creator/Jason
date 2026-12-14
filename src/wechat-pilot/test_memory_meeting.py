"""Meeting evidence never infers first contact from the earliest available message."""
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
    query('我和甲最早是怎么认识的？')
    box=p.locator('.meetingEvidence')
    def check():
        body=box.inner_text()
        assert '3 类线索' in body and '最早留存' in body and '无法确认' in body,body
        assert all(t in body for t in ['你好','广州展会','老许','读书会'])
        assert all(t not in body for t in ['错误代号','别处','转账','不是在这里'])
    check()
    click('关闭')
    query('我跟乙怎么认识的')
    assert '未找到明确的相识说法' in box.inner_text()
    click('关闭')
    query('我和丙怎么认识的')
    assert '没有这个完整代号' in p.inner_text('#toolBody') and not box.count()
    click('关闭')
    query('大表回顾')
    head='时间,联系人代号,发言方,内容\n'
    text=head+'\n'.join(','.join(row) for row in reversed(data))
    p.get_by_label('选择回顾表格').set_input_files(dict(name='history.csv',mimeType='text/csv',buffer=text.encode()))
    p.get_by_label('看双方往来').check()
    p.get_by_label('限定联系人代号').fill('甲')
    click('开始回顾')
    box.locator('summary').click()
    check()
    box.get_by_role('button',name='核对当天上下文').first.click()
    box.get_by_text('当天没有其他相邻记录。').wait_for()
    click('细看 2010')
    p.wait_for_selector('#memoryResult:has-text("双方往来 1 条")')
    assert not box.count()
    assert not errors,errors
    b.close()
