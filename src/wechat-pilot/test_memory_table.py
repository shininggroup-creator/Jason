"""Stream historical personal statements without replacing memory or loading full exports."""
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
    query('我们的记忆')
    click('从大表回顾')
    head='时间,联系人代号,发言方,内容\n'
    first='2011-03-01 08:00,甲,我,我想开一家书店\n'
    last='2024-09-03 09:00,乙,我,我不再想开书店了\n'
    skip='2020-02-01 18:00,甲,对方,我想开书店\n'
    text=head+last+skip*21000+first+'2025-02-02 12:00,甲,我,我想开书店转账\n'
    def choose(t):
        p.get_by_label('选择回顾表格').set_input_files(dict(name='private.csv',mimeType='text/csv',buffer=t.encode()))
    def scan(t):
        choose(t)
        p.get_by_label('表格主题').fill('开书店')
        click('开始回顾')
    out=p.locator('#memoryResult')
    def check(t):
        out.get_by_text(t,exact=False).first.wait_for()
    scan(text)
    check('已检查 21003 条 · 本人陈述 2 条')
    assert out.inner_text().index('一家书店')<out.inner_text().index('我不再')
    assert '转账' not in out.inner_text()
    click('只看代号 甲')
    check('本人陈述 1 条')
    assert '我不再' not in out.inner_text()
    click('回看全部年份和代号')
    check('本人陈述 2 条')
    click('细看 2024')
    check('细看 2024-09')
    p.get_by_label('限定时间').fill('')
    scan(head+last+first*2100)
    check('超过 2000 条命中')
    click('细看 2024')
    check('本人陈述 1 条')
    p.get_by_label('限定时间').fill('')
    scan(text+'bad,row\n')
    check('需要四列')
    assert '书店' not in out.inner_text()
    click('关闭')
    p.evaluate("""()=>{initialize([['2011-03-01 08:00','甲','我','我想开一家书店']],false);memoryMarks.set(0,'误判')}""")
    query('大表回顾')
    scan(text)
    check('相同行已排除 1 条')
    assert '一家书店' not in out.inner_text() and p.evaluate('rows.length===1')
    scan(head+first*50000)
    click('停止回顾')
    check('已停止回顾')
    assert not errors,errors
    b.close()
