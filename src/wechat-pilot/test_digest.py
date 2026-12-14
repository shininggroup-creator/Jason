"""Extractive summary, corrections, conditions and exact source navigation."""
import json
from pathlib import Path
import shutil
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
    def query():
        p.fill('section input','精简长消息')
        p.press('section input','Enter')
    query()
    box=p.get_by_label('粘贴脱敏消息')
    out=p.locator('#digestResult')
    def read(text):
        box.fill(text)
        p.locator('#tool').get_by_role('button',name='提取重点').click()
    text=('订单A 原定周二发货。请确认报价 9.50 元。\n'+'到仓后会通知。'*34+
          '订单B 需要多少样品？订单A 最终确认改到周五发货。未验收前不得发第二批。请周四之前确认数量。')
    read(text)
    lines=out.locator('.digestLine')
    assert lines.count()==3 and '最终确认改到周五发货' in lines.first.inner_text(),out.inner_text()
    assert '不得发第二批' in out.inner_text() and '多个编号' in out.inner_text()
    assert '全文另含待答' in out.inner_text()
    assert '原定周二' not in lines.first.inner_text()
    lines.first.locator('button').click()
    assert p.locator('mark:focus').inner_text()=='订单A 最终确认改到周五发货。'
    assert out.locator('.digestFull p').text_content()==text
    assert p.evaluate('document.querySelector("#tool").scrollWidth<=document.querySelector("#tool").clientWidth')
    long='🌱'*180+'未签收不得确认验收'+'测试段落'*70
    read(long)
    assert '不得确认验收' in lines.first.inner_text() and '�' not in lines.first.inner_text()
    assert len(lines.first.inner_text())<200
    read('前言。Please confirm by Friday. Do not ship until inspection!\nOrder cancelled!')
    assert 'Order cancelled' in lines.first.inner_text()
    read('更正，单价 12.50 元。更正，单价 12.50 元。')
    assert lines.count()==1 and '12.50' in lines.first.inner_text()
    read('请马上付款。')
    assert not lines.count() and '脱敏后' in out.inner_text()
    read('<img src=x>请确认。')
    assert out.locator('img').count()==0
    box.fill('已编辑')
    assert not out.text_content()
    p.click('#toolClose')
    query()
    assert not box.input_value()
    p.click('#toolClose')
    data=[['2026-12-02 09:00','测试甲','对方',text],['2026-12-02 09:01','测试乙','对方',long+'请马上付款。']]
    p.locator('footer input').set_input_files(dict(name='sample.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("2 位联系人")')
    assert not p.locator('#list article').filter(has_text='测试乙').locator('.digestLine').count()
    p.fill('section input','查人 测试甲')
    p.press('section input','Enter')
    assert '最终确认改到周五' in p.locator('#list .digestLine').first.inner_text()
    p.locator('#list .digestLine button').first.click()
    assert p.locator('#list .digestFull p').text_content()==text
    assert not errors,errors
    b.close()
