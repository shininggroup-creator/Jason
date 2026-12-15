"""Read same-person adjacent messages on demand from unsorted exports."""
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
    data=[
        '2013-02-01 10:03,甲,对方,第三条',
        '2013-02-01 09:40,甲,对方,太早了',
        '2013-02-01 09:50,甲,我,准备好了吗',
        '2013-02-01 09:55,甲,我,转账了',
        '2013-02-01 10:00,甲,对方,你打算做什么',
        '2013-02-01 10:00,甲,我,我想开书店',
        '2013-02-01 10:00,甲,对方,我也去',
        '2013-02-01 10:00,甲乙,我,其他人',
        '2013-02-01 10:01,甲,我,好的',
        '2013-02-01 10:04,甲,我,太晚了',
        '2013-02-02 10:00,甲,我,隔天了',
        '2014-01-01 08:00,乙,我,我希望开书店']
    text=head+'\n'.join(data)+'\n'+'2014-05-06 09:00,丙,我,无关\n'*22000
    p.get_by_label('选择回顾表格').set_input_files(dict(name='context.csv',mimeType='text/csv',buffer=text.encode()))
    p.get_by_label('表格主题').fill('书店')
    click('开始回顾')
    out=p.locator('#memoryResult')
    buttons=out.get_by_role('button',name='核对当天上下文',exact=True)
    buttons.first.click()
    area=out.locator('.memoryContext').first
    area.get_by_text('第三条',exact=True).wait_for()
    body=area.inner_text()
    words=['准备好了吗','一条受限记录已隐藏','你打算做什么','我想开书店','我也去','好的','第三条']
    assert sorted(words,key=body.index)==words,body
    assert all(x not in body for x in ['太早了','太晚了','转账','其他人','隔天了','无关'])
    assert '当前原话 · 10:00 · 我 · 第 6 条' in body
    buttons.last.click()
    out.get_by_text('当天没有其他相邻记录。').wait_for()
    assert not area.inner_text()
    click('收起上下文')
    buttons.first.click()
    p.get_by_label('表格主题').fill('新主题')
    assert not out.inner_text()
    assert not errors,errors
    b.close()
