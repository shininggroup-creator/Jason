"""One file selection from month audit to explicit preview, change and cancellation."""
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
    p.evaluate("""initialize([['2026-01-01 09:00','示例甲','对方','请报价']],false)""")
    def source(who):
        text=f'时间,联系人代号,发言方,内容\n2026-01-01 09:00,示例甲,对方,请报价\n2026-01-02 11:00,{who},我,稍后答复\n2026-02-05 11:00,示例丁,我,稍后答复\n'
        return dict(name='private-file.csv',mimeType='text/csv',buffer=text.encode())
    def audit():
        query('微信备份')
        click('核对表格导入范围')
        p.get_by_label('选择待比对的脱敏表格').set_input_files(source('示例乙'))
        click('开始比对')
        click('复核 2026-01 的表格')
        p.get_by_text('待补录 1 条',exact=False).wait_for()
        assert p.evaluate('rows.length===1 && tool.scrollWidth<=tool.clientWidth')
        assert 'private-file' not in p.inner_text('#toolBody')
        assert not p.get_by_label('选择脱敏对话表格').is_visible()
    audit()
    click('更换表格')
    picker=p.get_by_label('选择脱敏对话表格')
    assert picker.is_visible() and not picker.input_value() and not p.get_by_text('确认批量导入').count()
    picker.set_input_files(source('示例丙'))
    click('检查表格')
    click('确认批量导入')
    assert p.evaluate("rows.length===2 && contacts.has('示例丙') && !contacts.has('示例乙')")
    p.evaluate("""initialize([['2026-01-01 09:00','示例甲','对方','请报价']],false)""")
    audit()
    p.keyboard.press('Escape')
    query('批量导入')
    assert picker.is_visible() and not picker.input_value() and not p.get_by_text('确认批量导入').count()
    p.keyboard.press('Escape')
    audit()
    click('确认批量导入')
    assert p.evaluate("rows.length===2 && contacts.has('示例乙') && !contacts.has('示例丁')")
    assert not errors,errors
    b.close()
