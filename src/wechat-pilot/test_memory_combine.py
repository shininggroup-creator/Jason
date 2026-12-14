"""Temporary manual grouping of different expressions, from sample and source."""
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
        ['2017-01-01 10:00','甲','我','我想开书店'],
        ['2017-01-01 10:30','甲','我','我打算经营书屋'],
        ['2021-01-01 10:30','乙','我','我想开一家书店'],
        ['2022-01-01 10:30','乙','我','我不再想开书店了'],
        ['2023-01-01 10:30','丙','对方','我想开书店'],
        ['2023-01-01 10:30','丙','我','我希望周游世界']]
    p.evaluate('data=>initialize(data,false)',data)
    def combine():
        summary=p.get_by_text('合并查看不同说法',exact=True)
        summary.click()
        click('合看 · 开书店')
        p.get_by_label('筛选愿望说法').fill('书屋')
        click('合看 · 经营书屋')
        panel=summary.locator('..')
        text=panel.inner_text()
        assert '合看 2 种说法 · 2 个年份 · 2 天 · 2 个代号' in text,text
        assert '我不再想开书店了' in text and '丙' not in text
        click('取消合看 · 经营书屋')
        assert '我不再想开书店了' not in panel.inner_text()
        click('合看 · 经营书屋')
        click('查看各说法的相关原话')
    query('反复提到的愿望')
    combine()
    assert '我的原话 · 4 条' in p.inner_text('#toolBody')
    click('关闭')
    query('大表回顾')
    text='时间,联系人代号,发言方,内容\n'+'\n'.join(','.join(row) for row in reversed(data))
    p.get_by_label('选择回顾表格').set_input_files(dict(name='table.csv',mimeType='text/csv',buffer=text.encode()))
    click('找反复提到的愿望')
    combine()
    p.wait_for_selector('#memoryResult:has-text("本人陈述 4 条")')
    assert p.evaluate("snapshotData().data")==data
    assert not errors,errors
    b.close()
