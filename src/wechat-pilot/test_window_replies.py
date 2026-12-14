"""Cutoff warning, out-of-order follow-up rows and explicit per-person recheck."""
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
    raw='\n'.join([
        '时间,联系人代号,发言方,内容',
        '2026-01-06 08:02,客户甲,对方,后续内容甲',
        '2026-01-04 08:05,其他人,我,不在筛选范围',
        '2026-01-03 08:04,客户甲,我,后续内容乙',
        '2026-01-01 08:00,客户甲,对方,本周能发货吗？',
        '2026-01-01 08:03,客户乙,对方,有样品吗？',
        '2025-10-03 08:01,客户甲,对方,早期记录'])
    picker.set_input_files(dict(name='history.csv',mimeType='text/csv',buffer=raw.encode()))
    p.get_by_label('起始日期',exact=True).fill('2026-01-01')
    end=p.get_by_label('结束日期',exact=True)
    end.fill('2026-01-01')
    click('检查表格')
    p.get_by_text('按人核对后续记录',exact=True).click()
    body=p.inner_text('#toolBody')
    assert '有 1 位在本表中另有 2 条' in body and '我发出 1 条' in body
    assert all(x not in body for x in ('后续内容','其他人','早期记录'))
    assert p.evaluate('tool.scrollWidth<=tool.clientWidth')
    click('只检查 客户甲 至 2026-01-06')
    p.wait_for_selector('#toolBody:has-text("范围内 3 条")')
    assert '结束日期后还有往来' not in p.inner_text('#toolBody')
    assert end.input_value()=='2026-01-06'
    click('确认批量导入')
    assert p.evaluate("rows.length===3&&rows.every(x=>x.name==='客户甲')&&rows[0].msg==='后续内容甲'")
    assert not errors,errors
    b.close()
