"""Batch table intake with append, deduplication and strict identity handling."""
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
    before=p.evaluate('JSON.stringify(rows)')
    head='时间,联系人代号,发言方,内容\n'
    for bad,msg in [('2027-02-29 09:00,甲,对方,测试','时间请'),('2027-01-01 09:00, 甲,对方,文本','代号为空'),('2027-01-01 09:00,甲,商户,测试','发言方只能'),('2027-01-01 09:00,甲,我,密码','敏感信息'),('2027-01-01 09:00,甲,我,"缺失','双引号未闭合'),('x,y,z','需要四列')]:
        read((head+'2027-01-01 09:00,甲,我,早上好\n'+bad).encode(),msg)
        assert '第 3 行' in p.inner_text('#toolBody')
        assert not p.get_by_text('确认批量导入').count()
    assert p.evaluate('JSON.stringify(rows)')==before
    read(example,'跳过 3 条')
    assert not p.get_by_text('确认批量导入').count()
    raw=example+b'\r\n'+'2026-12-01 12:00,示例甲,对方,"中文,含""引号""\n下一行"\n'.encode()
    read(raw,'新增 1 条')
    assert p.get_by_text('确认批量导入').is_disabled()
    p.locator('#toolBody details summary').click()
    assert '原有 2 条 · 新增 1 条' in p.inner_text('#toolBody')
    p.get_by_label('确认重合代号分别对应同一人').check()
    click('确认批量导入')
    assert p.evaluate("rows.find(r=>r.i===1).done && profile('示例甲').note==='标签'")
    assert p.evaluate("rows[0].msg")=='中文,含"引号"\n下一行'
    click('批量导入对话')
    raw=(head.replace(',','\t')+''.join('2026-12-02 09:00\t用户%04d\t对方\t你好\n'%i for i in range(4723))).encode()
    read(raw,'新增 4723 条','text.tsv')
    assert p.evaluate('document.querySelector("#tool").scrollWidth<=document.querySelector("#tool").clientWidth')
    click('确认批量导入')
    assert p.evaluate('contacts.size')==4725
    query('批量导入对话')
    read(example+'2026-12-03 09:00,示例乙,对方,您好'.encode(),'新增 1 条')
    p.get_by_label('追加并保留当前档案和跟进').uncheck()
    assert not p.get_by_text('确认批量导入').count()
    click('关闭')
    assert p.evaluate('contacts.size')==4725
    assert not errors,errors
    print('PASS CSV quoted multiline, TSV 4725, validation, duplicates, identity confirmation, retained profile and progress')
    b.close()
