"""Resume a verified range, preserving only pending aliases and a digest."""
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
    head='时间,联系人代号,发言方,内容\n'
    raw=(head+''.join('2026-12-05 11:00,'+n+',我,暂缓测试'+n+'\n' for n in ['示例甲','示例乙','示例丙'])+'2026-12-09 11:00,示例乙,我,范围外\n').encode()
    def pick(data):
        p.get_by_label('选择脱敏对话表格').set_input_files(dict(name='file.csv',mimeType='text/plain',buffer=data))
    pick(raw)
    p.get_by_label('按日期或联系人筛选大表').check()
    p.get_by_label('结束日期').fill('2026-12-05')
    click('检查表格')
    p.get_by_label('跳过未逐个核对的重合代号').check()
    click('确认批量导入')
    for name,left in [('示例甲',2),('示例乙',1)]:
        assert p.evaluate('lastBatch.pendingTable.names.size')==left
        assert '暂缓测试示例乙' not in p.evaluate('JSON.stringify(lastBatch.pendingTable)')
        click('批量导入对话')
        click('继续核对暂缓代号')
        assert '请先重新选择原表' in p.inner_text('#toolBody')
        pick(raw.replace(b'11:00',b'11:01'))
        click('继续核对暂缓代号')
        p.wait_for_selector('#toolBody:has-text("不一致")')
        assert not p.get_by_text('确认批量导入').count()
        pick(raw)
        click('继续核对暂缓代号')
        p.wait_for_selector('#toolBody:has-text("仅核对上次暂缓")')
        assert p.get_by_label('结束日期').input_value()=='2026-12-05'
        assert p.get_by_label('处理代号 ').count()==left
        assert not p.get_by_text('确认批量导入').count()
        p.get_by_label('处理代号 '+name).select_option('same')
        click('重算导入预览')
        click('确认批量导入')
    assert p.evaluate('!lastBatch.pendingTable && rows.length===6 && !rows.some(r=>r.msg==="范围外")')
    assert not errors,errors
    b.close()
