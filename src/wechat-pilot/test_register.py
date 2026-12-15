"""Fingerprint history, sample boundaries, restoration and conflict protection."""
from pathlib import Path
import secrets
import shutil
import json
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    url='https://pilot.test/'
    errors=[]
    def page():
        p=b.new_context(viewport={'width':320,'height':820}).new_page()
        p.set_default_timeout(5000)
        p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
        p.on('dialog',lambda d:d.accept())
        p.goto(url)
        p.wait_for_selector('#status:not(:empty)')
        return p
    secret=secrets.token_urlsafe(20)
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    def query(t):
        p.fill('section input',t)
        p.press('section input','Enter')
    def add(subject):
        p.click('#newWork')
        p.fill('#subject',subject)
        click('保存事项')
        p.wait_for_selector('#editWork',state='hidden')
    def vault():
        if not p.is_visible('#export'):p.click('#vault summary')
    def export():
        vault()
        p.check('#withAgenda')
        p.fill('#pass',secret)
        p.fill('#repeat',secret)
        with p.expect_download() as dl:p.click('#export')
        return dl.value.path().read_bytes()
    def load(payload,compare=False):
        vault()
        p.locator('#bundle').set_input_files(dict(name='test.jsa',mimeType='application/octet-stream',buffer=payload))
        p.fill('#pass',secret)
        p.click('#compareBackup' if compare else '#recover')
        p.wait_for_selector('#vaultHint:not(:has-text("正在处理"))')
    def save():
        p.click('#storage summary')
        p.click('#save')
        p.wait_for_selector('#source:text("自动保存")')
    p=page()
    def open_panel():
        query('找文件与版本')
        p.get_by_text('登记与核对历史版本',exact=True).click()
    def files(*values):
        picker=p.locator('#toolBody input[type=file]')
        picker.set_input_files([dict(name=name,mimeType='text/plain',buffer=value.encode()) for name,value in values])
        click('本机校验全部所选文件')
        p.wait_for_selector('#toolBody:has-text("已校验")')
    def choose():
        p.get_by_label('选择文件代号').select_option('甲厂报价')
    def matches(t):
        p.wait_for_selector('#versionFiles:has-text("'+t+'")')
    open_panel()
    files(('报价旧版.txt','测试内容一'),('报价新版.txt','测试内容二'))
    code=p.get_by_label('新增脱敏代号')
    code.fill('甲 厂')
    click('登记基准 · #1')
    assert not p.evaluate('fileMarks.length')
    code.fill('甲厂报价')
    click('登记基准 · #1')
    matches('与当前基准一致')
    assert p.evaluate("Object.keys(fileMarks[0]).sort()")==['code','hash','time']
    assert '报价旧版.txt' not in p.evaluate("JSON.stringify(snapshotData())")
    p.click('#toolClose')
    save()
    p.reload()
    p.wait_for_selector('#status:not(:empty)')
    open_panel()
    choose()
    files(('改名.txt','测试内容一'),('改名.txt','测试内容二'))
    matches('与当前基准一致')
    matches('与当前基准不同')
    other=p.context.new_page()
    other.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    other.on('dialog',lambda d:d.accept())
    other.on('pageerror',lambda e:errors.append(str(e)))
    other.goto(url)
    other.wait_for_selector('#status:not(:empty)')
    assert other.evaluate('fileMarks.length')==1
    click('更新基准 · #2')
    matches('与历史记录 #1 一致')
    assert p.evaluate('fileMarks.length')==2
    assert p.evaluate('document.querySelector("#tool").scrollWidth<=document.querySelector("#tool").clientWidth')
    p.click('#toolClose')
    main,p=p,other
    open_panel()
    choose()
    click('停用当前基准')
    p.wait_for_selector('#toolBody:has-text("其他窗口已更新")')
    assert p.evaluate('fileMarks.length')==1
    p.reload()
    p.wait_for_selector('#status:not(:empty)')
    assert p.evaluate('fileMarks.length')==2
    p.close()
    p=main
    payload=export()
    p.context.close()
    p=page()
    assert not p.evaluate('fileMarks.length')
    load(payload)
    p.wait_for_function('()=>fileMarks.length===2')
    open_panel()
    choose()
    files(('再发.txt','测试内容一'))
    matches('与历史记录 #1 一致')
    click('停用当前基准')
    assert '当前已停用' in p.inner_text('#fileHistory')
    assert '与当前基准一致' not in p.inner_text('#versionFiles')
    click('登记基准 · #1')
    matches('与当前基准一致')
    assert p.evaluate('validFileMarks(fileMarks) && !validFileMarks([...fileMarks,fileMarks.at(-1)])')
    assert p.evaluate('!validFileMarks([{...fileMarks[0],hash:"abc"}]) && !validFileMarks([{...fileMarks[0],name:"extra"}])')
    p.click('#toolClose')
    p.locator('footer input').set_input_files(dict(name='test.json',mimeType='application/json',buffer=json.dumps([['2026-12-01 10:00','乙','我','进度']]).encode()))
    p.wait_for_selector('#source:has-text("1 位联系人")')
    assert p.evaluate('fileMarks.length')==0
    assert not errors,errors
    b.close()
