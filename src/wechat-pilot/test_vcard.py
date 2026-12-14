"""Local vCard photo intake with folded lines, duplicate isolation and no external loads."""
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
    load(card('客户甲')+card('客户甲')+card('客户乙',value='PHOTO;VALUE=uri:https://example.invalid/a.png'))
    p.wait_for_selector('#toolBody:has-text("匹配 0 张")')
    assert not p.locator('.photoRow').count()
    load(card('客户甲')+'BEGIN:VCARD')
    p.wait_for_selector('#toolBody:has-text("名片文件无法读取")')
    load(card('客户甲')+card('客户乙','4.0')+card('未知'))
    p.wait_for_selector('#toolBody:has-text("匹配 2 张")')
    assert p.locator('.photoRow input:checked').count()==2
    assert p.evaluate("!profiles.size")
    click('确认设置头像')
    p.wait_for_selector('#list .face[data-photo]')
    assert p.evaluate("profiles.size===2 && !JSON.stringify([...profiles]).includes('PRIVATE_SENTINEL') && rows.length===2")
    click('批量匹配头像')
    p.get_by_text('从通讯录名片匹配头像',exact=True).click()
    load(card('客户乙'))
    p.wait_for_selector('#toolBody:has-text("匹配 1 张")')
    assert not p.locator('.photoRow input:checked').count()
    assert not errors,errors
    b.close()
