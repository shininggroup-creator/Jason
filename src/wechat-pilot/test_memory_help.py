"""Separate help evidence from intent and requests."""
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
    msgs=['谢谢你上次帮我找到了书店','我已经帮你把合同寄好了','我明天帮你找书店','你能帮我找书店吗？','我没帮你寄好了','我帮你找到了吗？','他说：“我帮你找到了”','谢谢你愿意帮我','谢谢你帮我订好了，后来取消了','我帮你联系了，没成功','我曾经帮过你']
    data=[['2012-02-01 09:%02d'%i,'乙' if i==1 else '甲','我' if i in [0,3,7,8,10] else '对方',m] for i,m in enumerate(msgs)]
    data.append(['2015-01-02 09:00','甲','我','收到'])
    data.extend([['2016-01-01 08:%02d'%i,'丙','对方' if i in (0,3) else '我',m] for i,m in enumerate(msgs[:4])])
    p.evaluate('data=>initialize(data,false)',data)
    query('谁曾经帮过我？')
    out=p.locator('#toolBody')
    click('我帮过谁')
    for label in ['对方的回顾','我自述完成','我表示愿意','对方的求助']:
        click(label+' · 1')
        assert '丙' in out.inner_text() and '甲' not in out.inner_text()
    click('谁帮过我')
    assert '最近往来 2015-01-02' in out.inner_text()
    for i,label in enumerate(['我的回顾','对方自述完成','对方表示愿意','我的求助']):
        click(label+' · 1')
        assert msgs[i] in out.inner_text()
        assert out.get_by_text('核对人情往来',exact=True).count()==int(i<2)
    click('我的回顾 · 1')
    out.locator('summary').filter(has_text='核对当天上下文').click()
    out.get_by_text(msgs[2],exact=False).first.wait_for()
    assert msgs[1] not in out.inner_text()
    p.get_by_label('回顾一个主题').fill('合同')
    click('对方自述完成 · 1')
    assert '我的回顾 · 0' in out.inner_text()
    click('核对人情往来')
    assert '人情往来 · 乙' in p.locator('body').inner_text()
    assert not errors,errors
    b.close()
