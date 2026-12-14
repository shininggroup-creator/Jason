"""Disambiguate matching aliases while keeping existing profiles and tasks."""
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
    read(example,'跳过 3 条')
    assert not p.get_by_text('确认批量导入').count()
    def choose(name,mode,new=''):
        p.get_by_label('处理代号 '+name).select_option(mode)
        if mode=='new':
            p.get_by_label('新代号 '+name).fill(new)
        click('重算导入预览')
    p.locator('#toolBody details summary').first.click()
    for alias in ['示例乙',' 示例丙','示例\u200b丙','丙'*81]:
        choose('示例甲','new',alias)
        assert not p.get_by_text('确认批量导入').count()
    choose('示例甲','new','示例丙')
    assert '新增 2 条' in p.inner_text('#toolBody')
    choose('示例乙','new','示例丙')
    assert '新代号已使用' in p.inner_text('#toolBody')
    assert not p.get_by_text('确认批量导入').count()
    more='2026-12-01 10:01,示例乙,对方,请寄样\r\n'
    read(example+(more*2).encode(),'新增 1 条')
    p.locator('#toolBody details summary').first.click()
    p.get_by_label('确认重合代号分别对应同一人').check()
    p.get_by_label('处理代号 示例甲').select_option('new')
    assert not p.get_by_text('确认批量导入').count()
    p.get_by_label('新代号 示例甲').fill('示例丙')
    search=p.get_by_placeholder('查重合代号')
    search.fill('乙')
    click('重算导入预览')
    assert p.get_by_text('确认批量导入').is_disabled()
    choose('示例乙','skip')
    assert '主动跳过 3 条' in p.inner_text('#toolBody')
    search.fill('')
    assert p.get_by_label('新代号 示例甲').input_value()=='示例丙'
    assert p.evaluate('document.querySelector("#tool").scrollWidth<=document.querySelector("#tool").clientWidth')
    click('确认批量导入')
    assert p.evaluate("rows.find(r=>r.i===1).done && profile('示例甲').note==='标签' && !profiles.has('示例丙')")
    assert p.evaluate("""contacts.size===3 && contacts.get('示例乙').length===1 &&
    JSON.stringify(snapshotData().data.slice(3))===JSON.stringify(snapshotData().data.slice(0,2).map(([d,n,a,m])=>[d,'示例丙',a,m]))""")
    assert not errors,errors
    print('PASS split identity, alias conflict, search, skip, stale consent, both directions, original profile and task')
    b.close()
