"""Check encrypted progress round trip, mismatch and tampering."""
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
    click('保存核对进度')
    password=p.get_by_label('核对进度口令',exact=True)
    password.fill(key)
    click('加密下载进度')
    assert '两次输入须一致' in p.inner_text('#toolBody')
    p.get_by_label('再次输入进度口令').fill(key)
    with p.expect_download() as dl:
        click('加密下载进度')
    data=dl.value.path().read_bytes()
    assert data[:4]==b'JBP1' and not password.input_value()
    assert all(s.encode() not in data for s in ['请勿联系','示例甲',key])
    click('关闭')
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    before=p.evaluate('JSON.stringify(snapshotData().data)')
    def start():
        query('批量导入')
        click('恢复核对进度')
    def restore(buf,secret,expected):
        p.get_by_label('选择核对进度文件').set_input_files(dict(name='test.jbp',mimeType='application/octet-stream',buffer=buf))
        password.fill(secret)
        click('校验并恢复进度')
        p.wait_for_selector('#toolBody:has-text("'+expected+'")')
    start()
    restore(data,secrets.token_hex(16),'校验失败')
    restore(data[:-1]+bytes([data[-1]^1]),key,'校验失败')
    assert p.evaluate('lastBatch===null')
    restore(data,key,'本批已核对 1 / 2')
    assert '含新出现拒联或退订线索 1 人' in p.inner_text('#toolBody')
    p.get_by_label('只看待核对').check()
    assert '追加乙' in p.inner_text('#toolBody') and '示例甲' not in p.inner_text('#toolBody')
    assert p.evaluate('JSON.stringify(snapshotData().data)')==before
    click('关闭')
    query('批量导入')
    read(example+extra+'2026-12-04 10:00,追加丙,对方,你好'.encode(),'新增 1 条')
    click('确认批量导入')
    start()
    restore(data,key,'不匹配')
    assert p.evaluate("lastBatch.list.length===1 && lastBatch.list[0].name==='追加丙'")
    click('关闭')
    query('批量导入')
    p.get_by_label('追加并保留当前档案和跟进').uncheck()
    read(example+extra,'新增 5 条')
    click('确认批量导入')
    start()
    restore(data,key,'不匹配')
    assert p.evaluate('lastBatch.list.length===3 && lastBatch.reviewed.size===0')
    assert not errors,errors
    print('PASS encrypted batch restore after reload, no plain names, mismatched pass, tamper, changed data, same rows different boundaries')
    b.close()
