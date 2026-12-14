"""Resume most recent pending person from the brief and an encrypted backup."""
import json
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':800})
    p.set_default_timeout(12000)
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
    import secrets
    key=secrets.token_hex(16)
    def brief():
        p.locator('nav button').first.click()
    brief()
    stats=p.locator('#stats')
    assert '本批待核对 2 人' in stats.inner_text()
    p.fill('#day','2026-11-30')
    assert '本批待核对' not in stats.inner_text()
    p.fill('#day','2026-12-01')
    click('本批待核对 2 人 · 继续')
    assert p.evaluate("term==='示例甲' && !lastBatch.reviewed.size")
    click('返回本批清单')
    click('核对档案 示例乙')
    brief()
    query('继续核对')
    assert p.evaluate("term==='示例乙' && !lastBatch.reviewed.size")
    click('返回本批清单')
    click('一起备份样本和进度')
    p.fill('#pass',key)
    p.fill('#repeat',key)
    with p.expect_download() as event:
        p.click('#export')
    data=event.value.path().read_bytes()
    p.reload()
    p.wait_for_selector('#status:not(:empty)')
    query('继续核对')
    assert '还没有本批核对清单' in p.inner_text('#status')
    p.click('#vault summary')
    p.fill('#pass',key)
    p.set_input_files('#bundle',dict(name='check.jsa',mimeType='application/octet-stream',buffer=data))
    p.click('#recover')
    p.wait_for_selector('#vaultHint:has-text("继续本批核对")')
    brief()
    click('本批待核对 2 人 · 继续')
    assert p.evaluate("term==='示例乙' && !lastBatch.reviewed.size")
    click('标为已核对')
    brief()
    click('本批待核对 1 人 · 继续')
    assert p.evaluate("term==='示例甲' && lastBatch.reviewed.size===1")
    click('标为已核对')
    brief()
    assert '本批待核对' not in stats.inner_text()
    query('继续核对')
    assert '已核对 2 / 2' in p.inner_text('#toolBody')
    click('核对档案 示例乙')
    click('撤销本次核对')
    brief()
    assert '本批待核对 1 人' in stats.inner_text()
    assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
    assert p.evaluate("()=>{try{readBatch(snapshotData().data,{start:0,ids:[],position:2});return false}catch{return true}}")
    assert not errors,errors
    print('PASS date cutoff, command, bookmark, backup, skip reviewed, completion, undo and invalid position')
    b.close()
