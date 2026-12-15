"""Sample-bound wish sets and encrypted restore."""
import secrets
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
    data=[
        ['2017-01-01 10:00','甲','我','我想开书店'],
        ['2017-01-01 10:30','甲','我','我打算经营书屋'],
        ['2021-01-01 10:30','乙','我','我想开一家书店'],
        ['2022-01-01 10:30','乙','我','我不再想开书店了'],
        ['2023-01-01 10:30','丙','对方','我想开书店'],
        ['2023-01-01 10:30','丙','我','我希望周游世界']]
    p.evaluate('data=>initialize(data,false)',data)
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    def open_groups():
        query('反复提到的愿望')
        p.get_by_text('合并查看不同说法',exact=True).click()
    open_groups()
    click('合看 · 经营书屋')
    click('合看 · 开书店')
    click('保存到当前样本')
    p.get_by_text('已保存到本机样本。',exact=True).wait_for()
    click('关闭')
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    open_groups()
    click('复用组合 · 开书店｜经营书屋')
    assert '合看 2 种说法' in p.inner_text('#toolBody')
    assert not p.get_by_role('button',name='保存到当前样本').count()
    click('关闭')
    p.click('#vault summary')
    secret=secrets.token_urlsafe(20)
    p.fill('#pass',secret)
    p.fill('#repeat',secret)
    with p.expect_download() as dl:p.click('#export')
    payload=dl.value.path().read_bytes()
    p.click('#demo')
    assert p.evaluate('wishSets.length===0')
    p.locator('#bundle').set_input_files(dict(name='test.jsa',mimeType='application/octet-stream',buffer=payload))
    p.fill('#pass',secret)
    p.click('#recover')
    p.wait_for_selector("#vaultHint:text('已在临时视图')")
    open_groups()
    click('复用组合 · 开书店｜经营书屋')
    assert '2 个年份 · 2 天' in p.inner_text('#toolBody')
    click('解除组合 · 开书店｜经营书屋')
    assert p.evaluate('wishSets.length===0 && rows.length===6 && dirty')
    assert not p.evaluate("validWishSets([['书屋','书屋']])")
    assert not p.evaluate("validWishSets([['书屋','付款']])")
    assert not errors,errors
    b.close()
