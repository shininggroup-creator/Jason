"""Bilateral topic and exact-person chronology across unsorted table records."""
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
    rows=['2021-09-03 09:00,乙,我,书店还有位置吗',
          '2009-03-01 08:00,甲,对方,书店见',
          '2012-05-02 10:00,甲,我,改天去书店',
          '2012-05-02 11:00,甲,对方,好的',
          '2010-01-01 11:00,甲乙,对方,新书店',
          '2007-01-01 11:00,甲,我,书店付款',
          '2099-01-01 11:00,甲,我,未来书店']
    text=head+'\n'.join(rows)+'\n'+'2010-02-01 09:00,丙,对方,无关\n'*21000
    p.get_by_label('选择回顾表格').set_input_files(dict(name='table.csv',mimeType='text/csv',buffer=text.encode()))
    p.get_by_label('表格主题').fill('书店')
    both=p.get_by_label('看双方往来')
    both.check()
    click('开始回顾')
    out=p.locator('#memoryResult')
    def check(t):
        out.get_by_text(t,exact=False).first.wait_for()
    check('双方往来 4 条')
    people=out.locator('.memoryPeople article')
    assert people.locator('strong').all_inner_texts()==['甲','甲乙','乙']
    assert '我发 1 条 · 对方发 1 条' in people.first.inner_text()
    assert all(s not in out.inner_text() for s in ['付款','未来','无关'])
    click('查看往来 · 甲')
    check('双方往来 2 条')
    assert '甲乙' not in out.inner_text() and '甲 发给我' in out.inner_text() and '我发给 甲' in out.inner_text()
    click('查看此人全部主题')
    check('双方往来 3 条')
    assert '好的' in out.inner_text()
    click('细看 2012')
    check('双方往来 2 条')
    click('回看此人全部年份')
    check('双方往来 3 条')
    both.uncheck()
    assert not out.inner_text()
    click('开始回顾')
    check('非敏感主题')
    assert not errors,errors
    b.close()
