"""Find recurring goals in an unsorted streaming table with no keyword."""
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
    data=['2023-05-01 12:30,甲,我,我不再想开书店了',
          '2018-02-01 11:30,甲,我,我想开书店',
          '2011-02-01 11:30,乙,我,我的理想是开一家书店',
          '2012-02-02 11:30,甲,对方,我希望学钢琴',
          '2012-02-01 11:30,甲,我,我想学钢琴',
          '2012-02-02 11:30,甲,我,我想学钢琴转账']
    text=head+'\n'.join(data)+'\n'+(data[4]+'\n')*21000
    picker=p.get_by_label('选择回顾表格')
    def load(t):
        picker.set_input_files(dict(name='goals.csv',mimeType='text/csv',buffer=t.encode()))
        click('找反复提到的愿望')
    p.get_by_label('看双方往来').check()
    load(text)
    out=p.locator('#memoryResult')
    def check(t):
        out.get_by_text(t,exact=False).first.wait_for()
    check('已检查 21006 条 · 找到 1 组')
    body=out.inner_text()
    assert '2 个年份 · 2 天 · 2 个代号' in body and '钢琴' not in body
    assert body.index('2011')<body.index('2018')<body.index('2023')
    assert '之后可能改口' in body
    click('核对原话 · 开书店')
    check('本人陈述 3 条')
    assert not p.get_by_label('看双方往来').is_checked()
    p.get_by_label('限定联系人代号').fill('甲')
    click('找反复提到的愿望')
    check('找到 0 组')
    load(text+'bad,row\n')
    check('需要四列')
    assert '书店' not in out.inner_text()
    assert not errors,errors
    b.close()
