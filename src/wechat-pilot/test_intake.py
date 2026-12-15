"""Check offline paste issue selection, date and clock parsing, atomicity and deduplication."""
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
    p.click('#paste')
    original=p.evaluate("JSON.stringify(rows)")
    text=p.locator('#conversation')
    def preview(s):
        text.fill(s)
        p.click('#previewText')
        return p.inner_text('#notice')
    bad=['甲：第一行🙂','','2027-02-29 甲：错误日期','上午 00:30 甲：时间','甲：','09:5 甲：不完整','乙：另一人','发言缺冒号','2026/12-1 甲：日期','12:60 甲：时间','12:14:70 甲：时间','25:15 甲：时间','09:00 没冒号','10:00甲：时间后无空格']
    assert '12 行需修正' in preview('\n'.join(bad)),p.inner_text('#notice')
    assert p.is_disabled('#acceptText') and '另一人' not in p.inner_text('#sampleRows')
    click('继续查看错误')
    assert p.locator('#sampleRows button').count()==12
    p.locator('#sampleRows button').last.click()
    assert text.evaluate('e=>e.value.slice(e.selectionStart,e.selectionEnd)')==bad[-1]
    assert p.evaluate('document.querySelector("#intake").scrollWidth<=document.querySelector("#intake").clientWidth')
    assert p.evaluate("JSON.stringify(rows)")==original
    assert '20 万字符' in preview('甲：'+'测'*200000)
    assert len(text.input_value())==200002 and p.is_disabled('#acceptText')
    assert '1 行需修正' in preview('甲：'+'测'*4001)
    p.fill('#baseDate','2028-02-29')
    valid=['2028年2月29日 上午12：03 甲：你好','2028/2/29 下午12:02 我：收到','下午 3：05：01 甲：请报价','15:05:59 甲：请报价','甲：备注：明天']
    report=preview('\n'.join(valid))
    assert all(v in report for v in ['新增 4 条','跳过 1 条','1 行未提供时间','2 行包含秒']),report
    text.press('End')
    text.press('x')
    assert p.is_disabled('#acceptText') and not p.inner_text('#sampleRows')
    preview('\n'.join(valid))
    p.click('#acceptText')
    p.wait_for_selector('#intake',state='hidden')
    assert p.evaluate("rows.map(r=>r.at)") == ['2028-02-29 '+t for t in ['15:05','12:02','00:03','00:00']]
    assert p.evaluate("rows[3].msg")=='备注：明天'
    p.click('#paste')
    assert '1 行需修正' in preview('甲：下一条\n12:99 甲：错')
    p.click('#cancelText')
    assert p.evaluate('rows.length')==4
    assert not errors,errors
    print('PASS paste diagnostics, selection, privacy, size, invalidation, noon, leap date, seconds and duplicates')
    b.close()
