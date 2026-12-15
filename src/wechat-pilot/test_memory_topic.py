"""Topic timelines with scoped two-way relationship counts and evidence."""
import secrets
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
    notices=[]
    def dialog(d):
        notices.append(d.message)
        if '付款关联纠错' in d.message:d.dismiss()
        else:d.accept()
    p.on('dialog',dialog)
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    def query(t):
        p.fill('section input',t)
        p.press('section input','Enter')
    data=[
        ['2024-01-01 08:00','丙','我','我不再想开书店了'],
        ['2012-02-01 12:00','甲','我','我想开一家书店'],
        ['2012-02-01 12:01','甲','对方','我想开书店，很有意思'],
        ['2012-02-01 12:02','甲','对方','最近还好吗'],
        ['2018-05-06 13:00','甲乙','我','我打算开书屋'],
        ['2023-01-01 08:00','甲','我','我希望开书店'],
        ['2025-01-01 08:00','甲','我','我希望开书店，转账'],
        ['2026-01-01 08:00','甲','我','我想开书店吗？']]
    p.evaluate('data=>initialize(data,false)',data)
    query('这些年我对开书店的想法有什么变化？')
    out=p.locator('#toolBody')
    assert '在 3 个年份、3 天提到 · 涉及 2 个代号' in out.inner_text(),out.inner_text()
    assert '可能改口 1 条' in out.inner_text()
    cards=out.locator('article')
    assert cards.count()==3 and '2012' in cards.first.inner_text() and '2024' in cards.last.inner_text()
    out.get_by_text('核对可能改口的原话').click()
    assert '我不再想开书店了' in out.locator('details').filter(has_text='核对可能改口').inner_text()
    out.get_by_label('回顾一个主题').fill('书店｜书屋')
    assert cards.count()==4
    click('人物关系')
    click('甲')
    assert '我发 1 条 · 对方发 1 条' in out.inner_text()
    assert '甲乙' not in out.inner_text()
    click('我的原话')
    assert cards.count()==2
    cards.first.get_by_role('button',name='识别错了').click()
    assert cards.count()==1 and '2012' not in cards.first.inner_text()
    out.get_by_label('回顾一个主题').fill('付款')
    assert '非敏感主题' in out.inner_text() and not cards.count()
    click('关闭')
    query('回顾主题 书店')
    assert cards.count()==2
    click('关闭')
    p.evaluate('''()=>initialize(Array.from({length:15},(_,i)=>['2021-02-01 12:'+String(i).padStart(2,'0'),'甲','我','我想开书店']),false)''')
    query('回顾主题 开一家书店')
    assert cards.count()==12 and '1 个年份、1 天提到' in out.inner_text()
    click('看最近一条')
    assert '12:14' in out.inner_text()
    click('再看 12 条')
    assert cards.count()==15
    click('清除主题')
    assert '12:14' in cards.first.inner_text()
    assert not errors,errors
    b.close()
