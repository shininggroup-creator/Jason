"""One review across all gap months with duplicate removal and recalculated counts."""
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
    p.evaluate("""initialize([['2025-04-01 09:00','示例甲','对方','请报价']],false)""")
    query('微信备份')
    click('核对表格导入范围')
    text='时间,联系人代号,发言方,内容\n2025-04-01 09:00,示例甲,对方,请报价\n'
    text+='2025-05-01 09:00,示例甲,我,收到\n'*3
    text+=''.join(f'2026-{i:02d}-01 09:00,示例乙,对方,请报价\n' for i in range(12,0,-1))
    text+='2026-02-01 10:00,示例乙,我,稍后回复\n'
    p.get_by_label('选择待比对的脱敏表格').set_input_files(dict(name='test.csv',mimeType='text/csv',buffer=text.encode()))
    click('开始比对')
    click('一起复核 13 个月的差异')
    p.get_by_text('按月核对预计新增 · 13 个月').click()
    click('查看更多月份')
    assert '2025-05 · 新增 1 条' in p.inner_text('#toolBody')
    assert '2026-02 · 新增 2 条' in p.inner_text('#toolBody')
    assert '2025-04 · 新增' not in p.inner_text('#toolBody')
    assert p.get_by_text('确认批量导入').is_disabled()
    p.get_by_label('跳过未逐个核对的重合代号').check()
    p.get_by_text('按月核对预计新增 · 13 个月').click()
    click('查看更多月份')
    assert '2025-05 · 新增 0 条 · 暂缓 1 条' in p.inner_text('#toolBody')
    assert p.evaluate('rows.length===1 && tool.scrollWidth<=tool.clientWidth')
    click('确认批量导入')
    assert p.evaluate("rows.length===14 && contacts.get('示例甲').length===1 && lastBatch.pendingTable.names.size===1")
    assert not errors,errors
    b.close()
