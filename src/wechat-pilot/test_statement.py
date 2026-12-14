"""Compare fictional statements without changing the local ledger."""
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':375,'height':820},timezone_id='Australia/Brisbane')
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
    def fill(t,v):
        p.get_by_label(t,exact=True).fill(v)
    def add(code,total):
        fill('往来代号','甲')
        fill('单据代号',code)
        fill('单据总额',total)
        fill('到期日','2025-01-01')
        click('登记单据')
    def part(ref,amount):
        fill('本次核对代号',ref)
        fill('本次金额',amount)
        click('确认已核对')
    def summary():
        return p.inner_text('#billSummary')
    query('应收')
    add('Box-A','100.10')
    add('box-A','200')
    assert '已有' in p.inner_text('#billNotice')
    p.click('#billList summary')
    part('首批','25.09')
    assert '未核清 75.01' in summary()
    add('Box-B','12')
    add('Box-C','10')
    before=p.evaluate('JSON.stringify(bills)')
    p.get_by_text('比对脱敏清单',exact=True).click()
    out=p.locator('#statementResult')
    line='甲,box-a,应收,AUD,100.10,25.09'
    def check(raw):
        fill('清单内容',raw)
        assert not out.text_content()
        click('只读比对')
        return out.inner_text()
    assert '一致 1 · 不符 0 · 仅清单 0 · 仅当前筛选 2' in check(line.replace(',','\t'))
    assert '重复' in check(line+'\n'+line.upper())
    for bad in ['-1','25.091','101','1e2','NaN','']:
        assert '金额无效' in check(line.rsplit(',',1)[0]+','+bad)
    for bad in ['=甲','甲乙12345678','@甲']:
        assert '格式错误' in check(line.replace('甲',bad))
        assert bad not in out.inner_text()
    assert '仅清单 1' in check(line.replace('应收','应付'))
    src='\ufeff往来代号,单据代号,方向,币种,总额,已核\r\n甲,Box-A,应收,AUD,100.09,25.10\r\n甲,Box-B,应收,USD,12,0\r\n甲,Box-D,应收,CNY,10,0'
    def upload(raw):
        p.get_by_label('选择脱敏清单').set_input_files(dict(name='mock.csv',mimeType='text/csv',buffer=raw))
        click('只读比对')
    upload('\n'.join(line.replace('box-a','A'+str(i)) for i in range(2001)).encode())
    out.get_by_text('超出',exact=False).wait_for()
    upload(b'\xff')
    out.get_by_text('未能读取',exact=False).wait_for()
    upload(src.encode())
    out.get_by_text('一致 0',exact=False).wait_for()
    for word in ['不符 2 · 仅清单 1 · 仅当前筛选 1','总额 -0.01','已核 +0.01','余额 -0.02','币种不同','Box-D','Box-C']:
        assert word in out.inner_text(),out.inner_text()
    click('查看单据 · Box-A')
    assert '1 笔' in summary() and not out.text_content()
    assert '首批' in p.inner_text('#billList')
    click('当前单据 · 返回全部')
    p.get_by_text('比对脱敏清单',exact=True).click()
    assert '一致 1' in check(line)
    fill('查往来方或单据','Box-B')
    assert not out.text_content()
    assert p.evaluate('JSON.stringify(bills)')==before
    assert not errors,errors
    b.close()
    print('PASS read-only statement totals, cents, scope, rejected rows, currency and navigation')
