"""Prioritize unresolved contacts and assign local photos without leaving the directory."""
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
    p.evaluate("""()=>{
      const data=Array.from({length:4724},(_,i)=>['2026-03-04 09:15','门店'+i,'对方','好的']);
      data.push(['2026-03-01 15:15','西区','对方','有现货吗？']);
      initialize(data,false);
    }""")
    click('找人')
    click('大头像')
    scope=p.get_by_label('按头像筛选',exact=True)
    scope.select_option('no')
    assert '4725 位缺少照片' in p.inner_text('#info')
    assert '西区' in p.locator('#list .person').first.inner_text()
    assert p.locator('#list .addFace').count()==40
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
    click('补头像 · 西区')
    assert '西区' in p.inner_text('#toolBody .identity')
    choose(photo('unknown','blue'))
    click('确认设置头像')
    p.wait_for_selector('#info:has-text("4724 位缺少照片")')
    assert scope.input_value()=='no' and '西区' not in p.inner_text('#list')
    assert p.evaluate("document.activeElement.classList.contains('addFace')")
    click('列表')
    p.locator('#list .addFace').first.click()
    click('关闭')
    assert p.evaluate("profiles.size===1&&validPhoto(profile('西区').photo)")
    scope.select_option('yes')
    p.wait_for_selector('#list .face[data-photo]')
    assert '西区' in p.inner_text('#list') and not p.locator('#list .addFace').count()
    assert not errors,errors
    b.close()
