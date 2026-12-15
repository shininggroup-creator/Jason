"""Annual memory coverage across a bounded sample and an unsorted streaming export."""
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
    p.evaluate("""()=>{
      const data=[['2016-02-01 09:00','甲','我','我希望开书店'],['2019-01-03 12:00','乙','我','再见'],['2019-01-03 12:00','乙','我','再见'],['2019-01-03 12:00','乙','我','再见']];
      initialize(data,false,[],{data,messageSeconds:[[1,0],[2,1],[3,1]]});
    }""")
    query('我们的记忆')
    p.get_by_text('本页历年覆盖',exact=True).click()
    local=p.locator('#toolBody details').first.inner_text()
    assert '本页未见的年份 · 2017 至 2018' in local and '疑似重复 1 条' in local,local
    click('核对多年导入范围')
    head='时间,联系人代号,发言方,内容\n'
    text=head+'2021-11-03 09:01,丙,我,样例\n'+'2016-02-01 09:00,甲,我,我希望开书店\n'*21000+'2021-02-28 08:00,乙,对方,样例\n'*2
    def scan(data):
        p.get_by_label('选择待比对的脱敏表格').set_input_files(dict(name='private.csv',mimeType='text/csv',buffer=data.encode()))
        click('开始比对')
    scan(text)
    p.get_by_text('按年核对表格和本页',exact=True).click()
    result=p.locator('#tableAudit details').inner_text()
    for part in ['两边均未见的年份 · 2020、2017 至 2018','2019 年 · 本页 3 条','表格未见该年记录','表格 3 条 · 未见 1、3–10、12 月 · 疑似重复 1 条','匹配 1 · 未匹配 0 · 超出次数 20999','疑似重复 20999 条']:
        assert part in result,result
    assert all(t not in result for t in ['开书店','样例','private.csv'])
    assert p.evaluate('tool.scrollWidth<=tool.clientWidth && rows.length===4')
    scan(text+'bad,row\n')
    p.wait_for_selector('#tableAudit:has-text("需要四列")')
    assert not p.locator('#tableAudit details').count()
    scan(text)
    p.get_by_text('按年核对表格和本页',exact=True).click()
    click('复核 2021 年的差异')
    assert p.get_by_label('起始日期').input_value()=='2021-02-28'
    assert p.get_by_label('结束日期').input_value()=='2021-11-03'
    assert p.evaluate('rows.length===4')
    assert not errors,errors
    b.close()
