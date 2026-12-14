"""Evidence, avatar and alias review for mixed and unknown roles."""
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
        initialize(['我是你部门的新同事，明天见','我是你的同事。我需要采购纸箱','我是你的同事介绍来的','你好','我们是厂家','我不是你的同事','我是你的同事'].map((msg,i)=>['2026-01-01 08:00','代号'+i,'对方',msg]),false)
        const c=document.createElement('canvas');c.width=c.height=112;
        profiles.set('代号0',{group:'未分类',salutation:'小田',note:'隐私备注',photo:encodePhoto(c)});
        profiles.set('代号6',{group:'未分类',note:'',muted:true});
        render()
    }""")
    query('分类核对')
    out=p.locator('#classificationList')
    assert out.locator('article').count()==3,out.inner_text()
    assert '多种身份' in out.inner_text() and '隐私备注' not in out.inner_text()
    click('勾选本页单向建议')
    assert out.locator('input:checked').count()==1
    p.get_by_label('筛选联系人代号').fill('小田')
    out.locator('canvas[data-photo]').wait_for()
    assert out.locator('input').is_disabled()
    assert p.evaluate('tool.scrollWidth<=tool.clientWidth')
    p.get_by_label('核对分类 代号0').select_option('同事')
    click('确认分类 1 人')
    assert p.evaluate("profile('代号0').group==='同事'&&profile('代号0').note==='隐私备注'&&!!profile('代号0').photo")
    click('撤销上批 1 人')
    p.get_by_label('筛选联系人代号').fill('')
    p.get_by_label('按分类建议筛选').select_option('待手动分类')
    assert out.locator('article').count()==3 and '代号6' not in out.inner_text()
    assert p.get_by_text('勾选本页单向建议').is_disabled()
    p.get_by_label('核对分类 代号3').select_option('其他')
    click('确认分类 1 人')
    assert p.evaluate("profile('代号3').group==='其他'&&profile('代号0').group==='未分类'")
    assert not errors,errors
    b.close()
