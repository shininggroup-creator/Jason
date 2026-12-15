"""Crop by pointer, keys and range, verify thumbnail pixels and interruption."""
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
    assert p.locator('#list .person .face').count()==2
    click('客户甲')
    click('设置头像')
    raw=p.evaluate("""()=>{
       const c=document.createElement('canvas');c.width=240;c.height=480;
       const x=c.getContext('2d');x.fillStyle='blue';x.fillRect(0,0,240,480);
       x.fillStyle='red';x.fillRect(0,0,80,80);
       return c.toDataURL().split(',')[1]
    }""")
    def load():
        choose(dict(name='sample.png',mimeType='image/png',buffer=base64.b64decode(raw)))
        p.wait_for_selector('.photoCrop canvas')
    load()
    area=p.locator('.photoCrop canvas')
    def zoom():
        p.locator('.photoCrop input').evaluate("el=>{el.value='4';el.dispatchEvent(new Event('input'))}")
    def color():
        return p.locator('.photoRow canvas').evaluate("c=>Array.from(c.getContext('2d').getImageData(56,56,1,1).data)")
    assert color()[2]>240
    zoom()
    area.click(position={'x':16,'y':16})
    assert color()[0]>240
    for i in range(7):area.press('Shift+ArrowRight')
    assert color()[2]>240
    click('重置裁剪')
    assert color()[2]>240 and p.locator('.photoCrop input').input_value()=='1'
    zoom()
    area.click(position={'x':16,'y':16})
    assert p.evaluate("document.querySelector('#tool').scrollWidth<=document.querySelector('#tool').clientWidth")
    click('确认设置头像')
    p.wait_for_selector('#profile canvas[data-photo]')
    assert p.locator('#profile canvas').first.evaluate("c=>c.getContext('2d').getImageData(56,56,1,1).data[0]>240")
    assert p.evaluate("Object.keys(profile('客户甲')).sort().join(',')==='group,note,photo'")
    click('更换头像')
    load()
    p.evaluate('pauseScreen()')
    assert not area.count() and not p.locator('.photoRow').count()
    assert not errors,errors
    b.close()
