"""Import issue list, privacy, logical rows and atomic correction."""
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
    def read(data,match,name='text.csv'):
        p.get_by_label('选择脱敏对话表格').set_input_files(dict(name=name,mimeType='text/plain',buffer=data))
        click('检查表格')
        p.wait_for_selector('#toolBody:has-text("'+match+'")')
    click('批量导入对话')
    header='时间,联系人代号,发言方,内容\r\n'
    good='2026-12-03 13:14,测试代号,对方,"第一行\r\n第二行"\r\n'
    bad='2026-02-29 13:14, 不应显示,未知发言人,不可披露的内容\r\n'
    before=p.evaluate('JSON.stringify(rows)')
    data=(header+good+bad*5+'a,b,c\r\n').encode()
    read(data,'共 16 个问题','do-not-print.csv')
    out=p.locator('#toolBody')
    assert '第 4 行 · 表格第 3 行' in out.inner_text()
    assert '6 条记录需修正' in out.inner_text()
    assert not p.get_by_text('确认批量导入').count()
    click('下一页问题')
    assert '第 9 行 · 表格第 8 行' in out.inner_text()
    click('上一页问题')
    p.get_by_label('按问题筛选').select_option('时间')
    assert '第 1–5 个' in out.inner_text() and '发言方只能' not in out.inner_text()
    with p.expect_download() as dl:
        click('下载纠错清单')
    report=dl.value.path().read_bytes().decode('utf-8-sig')
    assert '共 16 个问题' in report and '需要四列' in report and '发言方只能' in report
    for secret in ['do-not-print','测试代号','不应显示','未知发言人','不可披露的内容','第一行','2026-02-29']:
        assert secret not in report and secret not in out.inner_text()
    read((header+bad+'"未结束\n'+good).encode(),'后续内容尚未检查')
    assert '第 3 行' in out.inner_text() and '第 2 行' in out.inner_text()
    assert p.evaluate('JSON.stringify(rows)')==before
    read((header+good).encode(),'新增 1 条')
    assert not p.get_by_text('下载纠错清单').count()
    click('确认批量导入')
    assert p.evaluate('rows.length')==1
    assert not errors,errors
    print('PASS field counts, multiline location, filtered list, clean report, incomplete quote, atomic import')
    b.close()
