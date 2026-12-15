"""Manual mapping by photo with duplicate and privacy checks."""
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
    p.get_by_text('从通讯录名片匹配头像',exact=True).click()
    data=base64.b64encode(photo('test','red')['buffer']).decode()
    def card(key,ver='3.0',value=None):
        kind='PHOTO;ENCODING=b;TYPE=PNG:' if ver=='3.0' else 'PHOTO:data:image/png;base64,'
        value=value or kind+data[:42]+'\r\n '+data[42:]
        return f'BEGIN:VCARD\r\nVERSION:{ver}\r\nFN:{key}\r\nNOTE:PRIVATE_SENTINEL\r\n{value}\r\nEND:VCARD\r\n'
    def load(text):
        p.get_by_label('选择通讯录名片').set_input_files(dict(name='contacts.vcf',mimeType='text/vcard',buffer=text.encode()))
    p.get_by_label('按照片手动指定代号').check()
    one=card('外部同名')
    data=base64.b64encode(photo('test','green')['buffer']).decode()
    load(one+card('外部同名','4.0'))
    p.wait_for_selector('#toolBody:has-text("可指定 2 张")')
    assert '外部同名' not in p.inner_text('#toolBody')
    first,second=p.locator('.photoAssign').all()
    def target(box,name):
        box.locator('input:not([type=checkbox])').fill(name)
    def select(box):
        box.locator('input[type=checkbox]').check()
    target(first,'客户')
    first.get_by_role('button',name='客户甲',exact=True).click()
    select(first)
    target(second,'客户甲')
    select(second)
    click('确认设置头像')
    assert '同一位联系人' in p.inner_text('#toolBody') and p.evaluate('profiles.size===0')
    target(second,'客户乙')
    assert not second.locator('input[type=checkbox]').is_checked()
    select(second)
    assert p.evaluate("document.querySelector('#tool').scrollWidth<=document.querySelector('#tool').clientWidth")
    click('确认设置头像')
    assert p.evaluate("profiles.size===2&&!JSON.stringify([...profiles]).includes('外部同名')")
    for key,i in [('客户甲',0),('客户乙',1)]:
        c=p.get_by_role('button',name=key,exact=True).locator('canvas[data-photo]')
        assert c.evaluate('(c,i)=>c.getContext("2d").getImageData(50,50,1,1).data[i]',i)>115
    assert not errors,errors
    b.close()
