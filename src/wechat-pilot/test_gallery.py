"""Grid, filter, profile update, pagination and return position."""
import base64, secrets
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
    p.add_init_script("""Object.defineProperty(navigator,'clipboard',{value:{readText(){throw Error('unexpected read')}}})""")
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    def photo(name,c):
        data=p.evaluate("""c=>{let a=document.createElement('canvas');a.width=180;a.height=240;let x=a.getContext('2d');x.fillStyle=c;x.fillRect(0,0,180,240);return a.toDataURL()}""",c)
        return dict(name=name+'.png',mimeType='image/png',buffer=base64.b64decode(data.split(',')[1]))
    def choose(files):
        p.get_by_label('选择头像',exact=True).set_input_files(files)
    p.evaluate("initialize([['2026-01-03 09:15','客户甲','对方','需要报价'],['2026-01-04 09:15','客户乙','对方','请确认']],false)")
    click('找人')
    click('大头像')
    scope=p.get_by_label('按头像筛选',exact=True)
    scope.select_option('no')
    assert p.locator('#list.gallery article').count()==2
    click('客户甲')
    click('设置头像')
    choose(photo('test','red'))
    click('确认设置头像')
    click('返回找人')
    assert p.locator('#list.gallery article').count()==1 and scope.input_value()=='no'
    scope.select_option('yes')
    p.wait_for_selector('#list.gallery .face[data-photo]')
    assert '客户甲' in p.inner_text('#list') and '客户乙' not in p.inner_text('#list')
    click('客户甲')
    click('返回找人')
    click('列表')
    assert p.locator('.contactRow').count()==1
    p.evaluate("""initialize(Array.from({length:4725},(_,i)=>['2026-01-03 09:15','客户'+i,'对方','测试']),false,[],{profiles:new Map()})""")
    click('找人')
    click('大头像')
    assert p.locator('#list article').count()==40
    click('显示更多')
    assert p.locator('#list article').count()==80
    card=p.locator('#list .person').nth(55)
    card.scroll_into_view_if_needed()
    y=p.evaluate('scrollY')
    card.click()
    click('返回找人')
    assert p.locator('#list article').count()==80
    assert abs(p.evaluate('scrollY')-y)<5
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
    click('简报')
    assert not p.locator('#list.gallery').count() and not scope.count()
    assert not errors,errors
    b.close()
