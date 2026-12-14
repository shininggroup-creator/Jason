"""Exact repeats only in the currently selected brief, reversible by rule."""
import json
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':375,'height':810})
    p.set_default_timeout(4500)
    errors=[]
    url='https://pilot.test/'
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
    def count(t):
        return p.locator('#list article').filter(has_text=t).count()
    data=[['2026-12-01 09:00','甲','对方','通知 采购周刊']]
    for name in ['甲','乙']:
        for msg in ['通知 采购周刊','通知 报价','通知 发货','通知 有货吗？','通知 延期','通知 采购周刊 10 箱','通知 采购周刊 12 箱']:
            for i in range(1 if '箱' in msg else 2):
                data.append(['2026-12-02 09:%02d'%len(data),name,'对方',msg])
    p.locator('footer input').set_input_files(dict(name='demo.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("2 位联系人")')
    query('晚报')
    assert count('通知')==24
    query('简报降噪')
    p.locator('#toolBody').get_by_label('联系人代号',exact=True).fill('甲')
    p.get_by_label('通知开头',exact=True).fill('通')
    assert p.get_by_role('button',name='启用规则').is_disabled()
    p.get_by_label('通知开头',exact=True).fill('通知')
    assert '可合并 2 条' in p.inner_text('#toolBody')
    click('启用规则')
    click('关闭')
    assert count('通知')==23
    for t in ['报价','发货','有货吗','延期']:
        assert count('通知 '+t)==4
    assert count('10 箱')==count('12 箱')==2
    click('展开重复通知 1 条')
    assert count('通知')==24
    click('收起重复通知 1 条')
    query('早报')
    assert '展开重复通知 2 条' in p.inner_text('#stats')
    p.fill('#day','2026-12-01')
    p.dispatch_event('#day','change')
    assert count('通知 采购周刊')==1 and '展开重复通知' not in p.inner_text('#stats')
    query('查人 甲')
    assert count('通知')==13
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    query('晚报')
    assert count('通知')==23
    click('管理降噪')
    click('暂停规则')
    p.wait_for_selector('#toolBody:has-text("已暂停")')
    click('关闭')
    assert count('通知')==24
    query('简报降噪')
    click('恢复规则')
    p.wait_for_selector('#toolBody:has-text("生效中")')
    click('关闭')
    assert count('通知')==23
    click('展开重复通知 1 条')
    p.locator('#list article').filter(has_text='09:01').get_by_role('button',name='提醒我').click()
    p.click('#tomorrow')
    p.click('#schedule button')
    p.wait_for_selector('#pending:has-text("1")')
    query('晚报')
    assert count('通知')==24 and '展开重复通知' not in p.inner_text('#stats')
    assert not errors,errors
    b.close()
print('PASS brief folds, recipient and day isolation, changed quantities, risk and reminder protection, pause and reload')
