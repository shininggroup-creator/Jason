"""Local avatars in contact and task views, batch matching, encrypted recovery."""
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
    choose(photo('test','red'))
    click('确认设置头像')
    p.wait_for_selector('#profile .face[data-photo]')
    click('找人')
    click('批量匹配头像')
    choose([photo('客户甲','blue'),photo('客户乙','green'),photo('未知','pink')])
    p.wait_for_selector('#toolBody:has-text("匹配 2 张")')
    assert p.locator('.photoRow input:checked').count()==1
    click('确认设置头像')
    p.wait_for_selector('#list .face[data-photo]')
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
    key=secrets.token_hex(16)
    with p.expect_download() as doc:p.evaluate('key=>backup(key)',key)
    data=doc.value.path().read_bytes()
    p.evaluate('profiles.clear()')
    p.locator('#bundle').set_input_files(dict(name='test.jsa',mimeType='application/octet-stream',buffer=data))
    assert p.evaluate("k=>recover(k,document.querySelector('#bundle').files[0])",key)
    click('找人')
    p.wait_for_selector('#list .contactRow:nth-child(2) .face[data-photo]')
    assert p.get_by_role('button',name='客户甲',exact=True).locator('canvas').evaluate("c=>c.getContext('2d').getImageData(50,50,1,1).data[0]>240")
    assert p.get_by_role('button',name='客户乙',exact=True).locator('canvas').evaluate("c=>c.getContext('2d').getImageData(50,50,1,1).data[1]>110")
    assert not errors,errors
    b.close()
