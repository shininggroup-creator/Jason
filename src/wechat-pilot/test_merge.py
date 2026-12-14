"""Divergent browser archives, additive import and independent encryption."""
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
        p=b.new_page(viewport={'width':375,'height':820})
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
    data=[['2026-12-01 10:00','甲','我','我明天发样品']]
    p.locator('footer input').set_input_files(dict(name='sample.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("1 位联系人")')
    query('我的承诺')
    click('提醒我')
    p.click('#tomorrow')
    p.click('#schedule button')
    p.wait_for_selector('#pending:text("1")')
    add('原始事项')
    initial=export()
    other=export()
    assert initial!=other
    add('另一端新增')
    add('两端重复')
    incoming=export()
    p.close()
    p=page()
    load(initial)
    load(other)
    assert p.text_content('#pending')=='1' and '来源样本未打开' not in p.text_content('#agenda')
    query('查事项 原始事项')
    click('更新')
    p.fill('#workNote','本机新进展')
    click('保存事项')
    add('本机独有')
    add('两端重复')
    save()
    load(incoming,True)
    assert '仅本机 2' in p.inner_text('#toolBody') and '同编号有差异 1' in p.inner_text('#toolBody')
    assert '可补入 1 项' in p.inner_text('#toolBody')
    p.locator('#toolBody summary').click()
    assert '本机新进展' in p.inner_text('#toolBody')
    click('补入临时视图')
    assert '临时' in p.inner_text('#source')
    query('事项')
    assert p.locator('#list article').count()==4 and '本机新进展' in p.inner_text('#list')
    assert p.inner_text('#list').count('两端重复')==1
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    query('事项')
    assert p.locator('#list article').count()==3 and '另一端新增' not in p.inner_text('#list')
    load(incoming,True)
    click('补入临时视图')
    save()
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    query('事项')
    assert p.locator('#list article').count()==4
    load(initial)
    p.click('#storage summary')
    p.evaluate("window.confirm=message=>{window.warning=message;return false}")
    p.click('#save')
    assert '原存档中有 3 项' in p.evaluate('window.warning')
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    query('事项')
    assert p.locator('#list article').count()==4 and '本机新进展' in p.inner_text('#list')
    p.click('#demo')
    load(incoming,True)
    assert '无法安全关联' in p.inner_text('#vaultHint')
    assert not errors,errors
    b.close()
print('PASS cross-browser additive merge, conflicts, duplicate and reminder identity, separate view, mismatch rejection')
