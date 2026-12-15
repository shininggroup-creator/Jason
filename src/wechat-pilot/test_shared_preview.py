"""Warn for same thumbnails before saving, account for replacements and unchecking."""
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
    p.evaluate("initialize([['2026-01-01 01:01','客户甲','对方','秘密正文'],['2026-01-02 01:01','客户乙','我','收到'],['2026-01-03 01:01','客户丙','我','收到']],false)")
    click('找人')
    click('批量匹配头像')
    choose([photo('客户甲','red'),photo('客户乙','red'),photo('客户丙','blue')])
    click('客户乙 · 共 2 人')
    assert p.evaluate("document.activeElement.type==='checkbox'&&document.activeElement.checked")
    p.keyboard.press('Space')
    assert '保存后有' not in p.inner_text('#toolBody')
    assert p.evaluate("!profile('客户甲').photo")
    click('确认设置头像')
    click('批量匹配头像')
    choose([photo('客户乙','red'),photo('客户甲','green')])
    p.get_by_text('客户乙 · 共 2 人').wait_for()
    assert '秘密正文' not in p.inner_text('#toolBody')
    checks=p.locator('#toolBody .photoRow input[type=checkbox]')
    checks.nth(1).check()
    assert '保存后有' not in p.inner_text('#toolBody')
    checks.nth(1).uncheck()
    click('客户乙 · 共 2 人')
    click('确认设置头像')
    click('核对共用头像 · 1 组')
    assert p.locator('#toolBody .identity').count()==2
    click('关闭')
    click('批量匹配头像')
    p.get_by_label('照片匹配方式').select_option('pick')
    choose([photo('source','blue')])
    p.get_by_label('照片 1 对应代号').fill('客户乙')
    p.locator('.photoAssign input[type=checkbox]').check()
    click('客户乙 · 共 2 人')
    assert p.evaluate("tool.scrollWidth<=tool.clientWidth")
    p.get_by_label('照片 1 对应代号').fill('')
    assert '保存后有' not in p.inner_text('#toolBody')
    assert not errors,errors
    b.close()
