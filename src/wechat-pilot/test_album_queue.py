"""Scoped photo queue excludes checked profiles and allows correction."""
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
    p.evaluate("""initialize(Array.from({length:4},(_,i)=>['2026-03-01 11:00','店铺'+i,'对方','好的']),false)""")
    click('找人')
    p.get_by_label('按头像筛选').select_option('no')
    click('按名单补头像')
    choose([photo(str(i),'blue') for i in range(5)])
    cards=p.locator('.photoAssign')
    def options(i):
        return cards.nth(i).locator('.identityChoice').evaluate_all("els=>els.map(e=>e.getAttribute('aria-label'))")
    def box(i):
        return cards.nth(i).locator('[type=checkbox]')
    p.wait_for_selector('.photoAssign .identityChoice')
    before=options(0)
    assert len(before)==3
    cards.first.locator('.identityChoice').first.click()
    assert options(1)==before
    box(0).check()
    assert options(1)[:2]==before[1:] and len(options(1))==3
    target=p.get_by_label('照片 2 对应代号')
    target.fill('店铺')
    assert before[0] not in options(1)
    target.fill(before[0])
    assert not box(1).count()
    click('已勾选此人 · 查看原图')
    assert box(0).evaluate('el=>el===document.activeElement')
    box(0).uncheck()
    assert not box(1).is_checked()
    box(1).check()
    for i in (2,3,4):
        cards.nth(i).locator('.identityChoice').first.click()
        box(i).check()
    p.get_by_label('照片 1 对应代号').fill('')
    assert '每个人都已勾选' in cards.first.inner_text()
    assert not p.locator('.photoConflict').count()
    box(2).uncheck()
    assert len(options(0))==1
    assert p.evaluate('tool.scrollWidth<=tool.clientWidth')
    click('确认设置头像')
    assert p.evaluate('profiles.size===3')
    assert not errors,errors
    b.close()
