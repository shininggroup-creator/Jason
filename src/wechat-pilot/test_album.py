"""Album mapping with duplicate filenames and reassignment."""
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
    click('批量匹配头像')
    mode=p.get_by_label('照片匹配方式')
    mode.select_option('pick')
    choose([photo('私密文件','red'),photo('私密文件','green')])
    p.wait_for_selector('#toolBody:has-text("可指定 2 张")')
    assert '私密文件' not in p.inner_text('#toolBody')
    first,second=p.locator('.photoAssign').all()
    first.locator('.inspectFace').click()
    assert first.locator('canvas').bounding_box()['width']==112
    for i,card in enumerate([first,second],1):
        p.get_by_label(f'照片 {i} 对应代号').fill('客户甲')
        card.locator('input[type=checkbox]').check()
    assert p.locator('.photoConflict').count()==2
    click('确认设置头像')
    assert p.evaluate('profiles.size===0')
    p.get_by_label('照片 2 对应代号').fill('客户乙')
    assert not second.locator('input[type=checkbox]').is_checked()
    assert p.locator('.photoConflict').count()==0
    second.locator('input[type=checkbox]').check()
    assert p.evaluate("tool.scrollWidth<=tool.clientWidth")
    click('确认设置头像')
    for key,i in [('客户甲',0),('客户乙',1)]:
        c=p.get_by_role('button',name=key,exact=True).locator('canvas[data-photo]')
        assert c.evaluate('(c,i)=>c.getContext("2d").getImageData(50,50,1,1).data[i]',i)>115
    assert not errors,errors
    b.close()
