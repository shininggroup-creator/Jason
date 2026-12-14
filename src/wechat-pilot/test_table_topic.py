"""Find contacts by message topic without showing matching text or importing fragments."""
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
    click('批量导入对话')
    picker=p.get_by_label('选择脱敏对话表格')
    p.get_by_label('按日期或联系人筛选大表').check()
    raw='\n'.join(['时间,联系人代号,发言方,内容',
        '2025-03-01 09:00,甲,对方,蓝盒 ＡＢＣ 交期如何',
        '2025-03-02 09:20,甲,我,预计下周',
        '2025-03-03 09:00,乙,我,蓝盒 abc 交期已更新',
        '2025-03-04 09:00,丙,对方,蓝盒 ABC',
        '2025-03-05 09:00,丙,对方,交期如何',
        '2025-03-06 09:00,丁,对方,蓝盒 abc 交期和转账',
        '2024-03-07 09:00,戊,对方,蓝盒 abc 交期'])
    picker.set_input_files(dict(name='sample.csv',mimeType='text/csv',buffer=raw.encode()))
    p.get_by_label('起始日期',exact=True).fill('2025-01-01')
    p.get_by_text('只记得聊过什么？',exact=True).click()
    topic=p.get_by_label('按消息关键词找人')
    topic.fill('转账')
    click('从表格中找人')
    assert '脱敏关键词' in p.inner_text('#toolBody')
    topic.fill('交期 abc 蓝盒')
    click('检查表格')
    p.wait_for_selector('.tablePeople .identityChoice')
    assert p.locator('.tablePeople .identityChoice').count()==2
    assert p.locator('.tablePeople button').first.get_attribute('aria-label')=='预览 乙'
    p.get_by_label('查谁说过的话').select_option('对方')
    assert not p.locator('.tablePeople').count()
    click('从表格中找人')
    p.wait_for_selector('.tablePeople .identityChoice')
    assert p.locator('.tablePeople .identityChoice').count()==1
    assert '匹配 1 条 · 最近 2025-03-01' in p.inner_text('.tablePeople')
    assert '交期如何' not in p.inner_text('#toolBody')
    assert p.evaluate('tool.scrollWidth<=tool.clientWidth')
    click('预览 甲')
    p.wait_for_selector('#toolBody:has-text("范围内 2 条")')
    click('确认批量导入')
    assert p.evaluate("rows.length===2&&rows.every(r=>r.name==='甲')&&rows[0].msg==='预计下周'")
    assert not errors,errors
    b.close()
