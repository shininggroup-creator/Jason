"""Hold unresolved collisions and import selected contacts only."""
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
    read(example,'新增 3 条')
    click('确认批量导入')
    assert p.evaluate('contacts.size')==2
    p.evaluate("profiles.set('示例甲',{group:'客户',note:'标签'});rows.find(r=>r.i===1).done=true")
    query('批量导入')
    extra='2026-12-05 11:00,示例甲,我,稍后确认样品\n2026-12-05 12:00,示例乙,对方,报价呢\n2026-12-05 13:00,示例丙,我,待确认\n'
    read(example+extra.encode(),'新增 3 条')
    guard=p.get_by_label('跳过未逐个核对的重合代号')
    guard.check()
    body=p.locator('#toolBody')
    assert '未核对暂缓 5 条' in body.inner_text() and '新增 1 条' in body.inner_text()
    body.locator('details summary').first.click()
    assert '表内往来 2026-12-01 至 2026-12-05' in body.inner_text()
    def choose(mode):
        p.get_by_label('处理代号 示例甲').select_option(mode)
        assert not p.get_by_text('确认批量导入').count()
        if mode=='new':
            p.get_by_label('新代号 示例甲').fill('示例丁')
        click('重算导入预览')
    choose('same')
    assert '未核对暂缓 2 条' in body.inner_text() and '新增 2 条' in body.inner_text()
    guard.uncheck()
    assert p.get_by_text('确认批量导入').is_disabled()
    guard.check()
    assert '未核对暂缓 5 条' in body.inner_text()
    choose('new')
    assert '新增 4 条' in body.inner_text()
    choose('same')
    assert p.evaluate('tool.scrollWidth<=tool.clientWidth')
    click('确认批量导入')
    assert p.evaluate("[...['示例甲','示例乙','示例丙'].map(n=>contacts.get(n).length)]")==[3,1,1]
    assert p.evaluate("profile('示例甲').note==='标签' && rows.find(r=>r.i===1).done")
    assert not errors,errors
    b.close()
