"""Repeated goals count separate days, with original statements and later revisions."""
import secrets
import json
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':375,'height':810})
    p.set_default_timeout(4500)
    errors=[]
    url='https://pilot.test/'
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    notices=[]
    def dialog(d):
        notices.append(d.message)
        if '付款关联纠错' in d.message:d.dismiss()
        else:d.accept()
    p.on('dialog',dialog)
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    def query(t):
        p.fill('section input',t)
        p.press('section input','Enter')
    data=[
        ['2014-01-01 09:00','甲','我','我的理想是开一家书店。'],
        ['2014-01-01 10:00','乙','我','我希望开书店'],
        ['2016-02-02 11:00','甲','我','我想开书店'],
        ['2017-03-03 10:00','甲','我','我不再想开书店了'],
        ['2018-04-04 09:00','甲','我','我喜欢开书店'],
        ['2019-01-03 10:00','甲','我','我想学钢琴'],
        ['2019-01-03 10:01','甲','我','我想学钢琴'],
        ['2020-03-03 10:00','乙','对方','我想学钢琴'],
        ['2020-04-04 12:00','乙','我','我想学钢琴吗？'],
        ['2021-04-04 12:00','甲','我','我想学钢琴'],
        ['2022-04-04 12:00','甲','我','我想学钢琴，但是算了'],
        ['2023-04-04 12:00','甲','我','我想学钢琴转账']]
    p.evaluate("""data=>{initialize(data,false);memoryMarks.set(0,'过往');memoryMarks.set(9,'误判')}""",data)
    query('我反复提过哪些愿望？')
    out=p.locator('#toolBody')
    assert '找到 1 组' in out.inner_text(),out.inner_text()
    assert '2 个年份 · 2 天 · 2 个代号' in out.inner_text()
    assert '之后可能改口' in out.inner_text() and '仅代表当时 1 条' in out.inner_text()
    assert '钢琴' not in out.inner_text()
    p.get_by_label('年份',exact=True).select_option('2014')
    assert '找到 0 组' in out.inner_text()
    p.get_by_label('年份',exact=True).select_option('')
    click('核对相关原话')
    assert '我不再想开书店了' in out.inner_text()
    out.locator('article').filter(has_text='我想开书店').get_by_role('button',name='识别错了').click()
    click('反复提到的愿望')
    assert '找到 0 组' in out.inner_text()
    assert not errors,errors
    b.close()
