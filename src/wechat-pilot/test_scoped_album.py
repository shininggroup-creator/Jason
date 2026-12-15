"""Manual album suggestions limited to filtered contacts with no pictures."""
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
      const data=Array.from({length:4722},(_,i)=>['2026-03-04 09:15','门店'+i,'对方','好的']);
      data.push(['2026-03-04 10:15','东区','对方','好的'],['2026-03-05 10:15','东区二店','对方','好的'],['2026-03-01 15:15','东区西街','对方','有现货吗？']);
      initialize(data,false);
      const icon=document.createElement('canvas');icon.width=icon.height=112;
      profiles.set('东区',{group:'客户',note:'',salutation:'',photo:encodePhoto(icon)});
      select(8,'东区')
    }""")
    scope=p.get_by_label('按头像筛选')
    scope.select_option('no')
    click('按名单补头像')
    assert '缺照片的 2 位' in p.inner_text('#toolBody')
    choose([photo('东区','green'),photo('门店2','blue')])
    first,second=p.locator('.photoAssign').first,p.locator('.photoAssign').last
    p.wait_for_selector('.photoAssign .identityChoice')
    assert first.locator('.identityChoice').count()==2
    assert first.locator('.identityChoice').first.get_attribute('aria-label')=='东区西街'
    first.locator('.identityChoice').first.click()
    first.locator('[type=checkbox]').check()
    target=p.get_by_label('照片 2 对应代号')
    for text in ['门店2','东区']:
        target.fill(text)
        assert not second.locator('[type=checkbox]').count()
    target.fill('')
    second.get_by_role('button',name='东区二店',exact=True).click()
    assert not second.locator('[type=checkbox]').is_checked()
    second.locator('[type=checkbox]').check()
    assert p.evaluate('tool.scrollWidth<=tool.clientWidth')
    click('确认设置头像')
    p.wait_for_selector('#info:has-text("都已设置照片")')
    assert scope.input_value()=='no'
    assert p.evaluate("profiles.size===3&&['东区西街','东区二店'].every(key=>validPhoto(profile(key).photo))")
    assert not errors,errors
    b.close()
