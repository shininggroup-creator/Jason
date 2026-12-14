"""Restore one encrypted sample and batch, then verify old backups without progress."""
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
    extra='2026-12-03 09:00,示例甲,对方,请勿联系\n2026-12-03 10:00,追加乙,我,我明天发报价\n'.encode()
    query('批量导入')
    read(example+extra,'新增 2 条')
    p.get_by_label('确认重合代号分别对应同一人').check()
    click('确认批量导入')
    click('核对本批跟进')
    click('核对档案 示例甲')
    click('标为已核对')
    click('返回本批清单')
    click('一起备份样本和进度')
    assert p.evaluate("document.activeElement.id==='pass'")
    def download():
        p.fill('#pass',key)
        p.fill('#repeat',key)
        with p.expect_download() as event:
            p.click('#export')
        return event.value.path().read_bytes()
    data=download()
    assert data[:4]==b'JSA1' and '示例甲'.encode() not in data
    p.close()
    p=b.new_page(viewport={'width':320,'height':760})
    p.set_default_timeout(12000)
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    prompts=[]
    def accept(d):
        prompts.append(d.message)
        d.accept()
    p.on('dialog',accept)
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    p.click('#vault summary')
    old=download()
    def recover(payload,expected):
        p.fill('#pass',key)
        p.set_input_files('#bundle',dict(name='sample.jsa',mimeType='application/octet-stream',buffer=payload))
        p.click('#recover')
        p.wait_for_selector('#vaultHint:has-text("'+expected+'")')
    recover(data,'继续本批核对')
    assert '已核对 1 / 2' in prompts[-1]
    assert p.evaluate("rows.length===5 && contacts.size===3 && contactHeld('示例甲') && lastBatch.start===3")
    click('继续本批核对')
    p.get_by_label('只看待核对').check()
    assert '追加乙' in p.inner_text('#toolBody') and '示例甲' not in p.inner_text('#toolBody')
    click('核对档案 追加乙')
    click('标为已核对')
    click('返回本批清单')
    click('一起备份样本和进度')
    updated=download()
    recover(updated,'已核对 2 / 2')
    assert p.evaluate('lastBatch.reviewed.size===2')
    for bad in [{'start':-1,'ids':[]},{'start':5,'ids':[]},{'start':3,'ids':[1,1]},{'start':3,'ids':[2]}]:
        assert p.evaluate("""x=>{try{readBatch(snapshotData().data,x);return false}catch{return true}}""",bad)
    recover(old,'临时视图打开')
    assert '不含本批清单' in prompts[-1]
    assert p.evaluate('lastBatch===null')
    assert not p.get_by_text('继续本批核对').count()
    assert not errors,errors
    print('PASS combined encrypted export, fresh browser, resume, re-export, invalid bounds/indices, old format')
    b.close()
