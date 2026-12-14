"""Navigate unchecked, conflicting and replacement photos without changing selection."""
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
    p.evaluate("""()=>{
      const c=document.createElement('canvas');c.width=c.height=112;
      profiles.set('客户甲',{group:'客户',note:'',photo:encodePhoto(c)})
    }""")
    click('找人')
    click('批量匹配头像')
    p.get_by_label('照片匹配方式').select_option('pick')
    choose([photo('test','red')]*10)
    cards=p.locator('.photoAssign')
    def jump(label,index):
        click(label)
        assert cards.nth(index).evaluate("e=>e===document.activeElement")
    jump('未选 10',0)
    jump('未选 10',1)
    for i in [0,9]:
        p.get_by_label(f'照片 {i+1} 对应代号').fill('客户甲')
        cards.nth(i).locator('input[type=checkbox]').check()
    jump('重复 2',0)
    jump('重复 2',9)
    jump('重复 2',0)
    jump('替换 2',0)
    cards.first.locator('input[type=checkbox]').uncheck()
    assert p.get_by_role('button',name='重复 0').is_disabled()
    jump('替换 1',9)
    assert p.evaluate("tool.scrollWidth<=tool.clientWidth&&profiles.size===1")
    assert p.locator('.photoAssign input:checked').count()==1
    p.get_by_label('照片匹配方式').select_option('auto')
    assert not p.locator('.photoJump').count() and not errors,errors
    b.close()
