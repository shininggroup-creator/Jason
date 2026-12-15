"""Separate scan metadata, backup attestation and local sample without reading files."""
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
      window.reads=0;
      for(const k of ['text','stream','arrayBuffer','slice'])File.prototype[k]=()=>{reads++;throw Error('read')};
    }""")
    query('微信备份')
    board=p.locator('.scanBoard')
    assert '仍是演示' in board.inner_text()
    choice=p.get_by_label('微信中看到的结果')
    choice.select_option(index=3)
    assert '本人已核对' in board.inner_text() and '未验证恢复' in board.inner_text()
    pick=p.get_by_label('扫描产物')
    def f(ext,data=b'not for output'):
        return dict(name='private.'+ext,mimeType='application/octet-stream',buffer=data)
    pick.set_input_files([f('DB'),f('csv'),f('txt',b''),f('xyz'),f('json'),f('tsv')])
    report=board.inner_text()
    assert '表格 · 2 个' in report and '数据库或备份 · 1 个' in report
    assert '空文件 1 个' in report and '未导入' in report
    assert not any(x in report for x in ['private','not for output','选择脱敏单聊 TXT'])
    assert p.evaluate("!reads&&tool.scrollWidth<=tool.clientWidth")
    assert pick.evaluate('el=>!el.files.length')
    click('检查脱敏 CSV 或 TSV')
    assert p.inner_text('#toolTitle')=='批量导入对话'
    click('关闭')
    p.evaluate("initialize([['2026-01-01 09:10','测试店','对方','能否发货？']],false)")
    click('微信单条')
    click('微信扫描结果')
    assert '待核实' in board.inner_text() and '1 位联系人 · 1 条消息' in board.inner_text()
    assert '测试店' not in board.inner_text()
    click('查看缺照片的人')
    assert p.get_by_label('按头像筛选').input_value()=='no'
    query('扫描结果')
    click('我先回复谁')
    assert p.evaluate('mode===3&&rows.length===1')
    assert not errors,errors
    b.close()
