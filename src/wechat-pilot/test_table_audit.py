"""Read-only comparison against a selected deidentified four-column export."""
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
    p.evaluate("""initialize([['2026-01-01 09:00','示例甲','对方','请报价'],['2026-02-01 11:00','示例乙','我','稍后答复']],false)""")
    before=p.evaluate('JSON.stringify(snapshotData().data)')
    query('微信备份')
    click('核对表格导入范围')
    head='时间,联系人代号,发言方,内容\n'
    first='2026-01-01 09:00,示例甲,对方,请报价\n'
    last='2026-02-02 11:00,示例乙,我,"多行\n内容"\n'
    def run(text,expected):
        p.get_by_label('选择待比对的脱敏表格').set_input_files(dict(name='confidential.csv',mimeType='text/csv',buffer=text.encode()))
        click('开始比对')
        p.wait_for_selector('#tableAudit:has-text("'+expected+'")')
        assert p.evaluate('JSON.stringify(snapshotData().data)')==before
        assert not p.get_by_label('选择待比对的脱敏表格').input_value()
        output=p.inner_text('#tableAudit')
        assert all(x not in output for x in ['confidential','示例甲','请报价','多行'])
        return output
    out=run(head+first*21000+'bad,row\n','需要四列')
    assert '匹配' not in out
    out=run(head+first*21000+last,'表内 21001 条')
    assert '匹配 1 条 · 未匹配 1 条 · 超出本页次数 20999 条' in out and '1 条未在表内配对' in out
    assert p.evaluate('tool.scrollWidth<=tool.clientWidth')
    click('复核 2026-02 的表格')
    assert p.get_by_label('起始日期').input_value()==p.get_by_label('结束日期').input_value()=='2026-02-02'
    assert p.get_by_label('按日期或联系人筛选大表').is_checked()
    assert not errors,errors
    b.close()
