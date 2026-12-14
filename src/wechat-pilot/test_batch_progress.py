"""Batch review progress, filtered navigation, return focus and reset."""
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
    with p.expect_download() as dl:
        click('下载四列示例')
    example=dl.value.path().read_bytes()
    raw=example+''.join('2026-12-03 09:00,测试%02d,对方,我明天发报价\n'%i for i in range(25)).encode()
    read(raw,'新增 28 条')
    click('确认批量导入')
    before=p.evaluate('JSON.stringify(snapshotData())')
    click('核对本批跟进')
    body=p.locator('#toolBody')
    scope=p.get_by_label('筛选本批联系人')
    search=p.get_by_label('查本批代号')
    pending=p.get_by_label('只看待核对')
    scope.select_option('对方承诺')
    search.fill('测试')
    click('再看 20 位')
    click('核对档案 测试22')
    assert '已核对 0 / 27' in p.inner_text('#profile')
    click('返回本批清单')
    assert scope.input_value()=='对方承诺' and search.input_value()=='测试'
    assert p.evaluate('document.activeElement.textContent')=='核对档案 测试22'
    click('前 20 位')
    assert p.evaluate('document.activeElement.textContent')=='核对档案 测试00'
    click('再看 20 位')
    click('核对档案 测试22')
    click('标为已核对')
    click('撤销本次核对')
    assert '已核对 0 / 27' in p.inner_text('#profile')
    click('核对并看下一位')
    assert '测试23' in p.inner_text('#profile')
    click('核对并看下一位')
    assert '测试24' in p.inner_text('#profile')
    click('核对并看下一位')
    assert '测试00' in p.inner_text('#profile')
    click('返回本批清单')
    pending.check()
    search.fill('测试2')
    assert '匹配 2 位' in body.inner_text()
    click('核对档案 测试20')
    click('核对并看下一位')
    click('标为已核对')
    assert '当前筛选范围已核对完' in p.inner_text('#profile')
    click('返回本批清单')
    assert pending.is_checked() and '匹配 0 位' in body.inner_text()
    pending.uncheck()
    assert '本批已核对 5 / 27' in body.inner_text()
    assert p.evaluate('JSON.stringify(snapshotData())')==before
    click('关闭')
    query('批量导入')
    read(example+'2026-12-04 10:00,新样本,我,你好'.encode(),'新增 1 条')
    click('确认批量导入')
    click('核对本批跟进')
    assert '本批已核对 0 / 1' in body.inner_text() and '测试22' not in body.inner_text()
    assert not errors,errors
    print('PASS mark, undo, filter, wrap, next pending, restore exact focus, unchanged sample, reset on append')
    b.close()
