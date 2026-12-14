"""Versioned knowledge, review expiry and scope boundaries."""
from datetime import datetime
import secrets
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':375,'height':820},timezone_id='Australia/Brisbane')
    p.set_default_timeout(4500)
    errors=[]
    url='https://pilot.test/'
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('dialog',lambda d:d.accept())
    def day(n):
        p.clock.set_fixed_time(datetime.fromisoformat(f'2026-12-{n:02d}T11:00:00+10:00'))
    day(7)
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    def query(t):
        p.fill('section input',t)
        p.press('section input','Enter')
    def make(category,title,note,scope='工作',name=''):
        p.click('#newWork')
        p.fill('#subject',title)
        p.fill('#workNote',note)
        p.select_option('#category',category)
        p.fill('#party',name)
        p.select_option('#scope',scope)
        click('保存事项')
        p.wait_for_selector('#editWork',state='hidden')
    def expand():
        p.get_by_text('核对内容与版本',exact=True).click()
        p.wait_for_selector('#libraryResults pre:visible')
    make('产品资料','蓝盒','防水 2 级')
    make('知识笔记','蓝盒私记','家用','家庭')
    make('决策','蓝盒记录','朋友','工作','小夏')
    query('查资料 蓝盒')
    result=p.locator('#libraryResults')
    assert result.locator('article').count()==1
    p.get_by_label('资料范围').select_option('家庭')
    assert '蓝盒私记' in result.inner_text()
    p.get_by_label('资料范围').select_option('工作')
    expand()
    def verify(date):
        p.get_by_label('核实有效至').fill(date)
        click('确认本版已核实')
    verify('2026-12-06')
    assert '有效期须' in result.inner_text()
    verify('2026-12-07')
    assert '已核实 · 有效至' in result.inner_text()
    p.click('#toolClose')
    day(8)
    query('资料库 蓝盒 防水')
    assert '已过期' in result.inner_text()
    expand()
    verify('2026-12-31')
    expand()
    click('修订资料')
    p.fill('#workNote','耐磨 3 级')
    click('保存事项')
    query('查资料 防水')
    assert result.locator('article').count()==0
    p.get_by_label('资料关键词').fill('蓝盒')
    assert '第 2 版 · 待核实' in result.inner_text()
    expand()
    p.get_by_text('旧版 1 · 蓝盒 · 已被替代').click()
    click('用此正文修订')
    assert p.input_value('#workNote')=='防水 2 级'
    click('保存事项')
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    p.click('#vault summary')
    secret=secrets.token_urlsafe(20)
    p.fill('#pass',secret)
    p.fill('#repeat',secret)
    with p.expect_download() as dl:p.click('#export')
    payload=dl.value.path().read_bytes()
    p.click('#demo')
    p.locator('#bundle').set_input_files(dict(name='test.jsa',mimeType='application/octet-stream',buffer=payload))
    p.fill('#pass',secret)
    p.click('#recover')
    p.wait_for_selector("#vaultHint:text('已在临时视图')")
    query('查资料 蓝盒')
    assert '第 3 版 · 待核实' in result.inner_text()
    expand()
    assert '旧版 2' in result.inner_text()
    verify('2026-12-31')
    expand()
    click('撤回核实')
    assert '第 3 版 · 待核实' in result.inner_text()
    assert not errors,errors
    b.close()
print('PASS library current-only search, scope, expiry, invalidation, old revision, encrypted restore and revocation')
