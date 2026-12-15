"""Reassign handoff photos without changing alias, notes or message history."""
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
    click('找人')
    click('批量匹配头像')
    choose([photo('客户乙','green')])
    click('确认设置头像')
    click('头像交接')
    click('全选本组')
    p.get_by_text('加密选中头像',exact=True).click()
    key=secrets.token_hex(16)
    p.get_by_label('导出交接口令',exact=True).fill(key)
    p.get_by_label('重复交接口令',exact=True).fill(key)
    with p.expect_download() as doc:click('下载加密头像包')
    data=doc.value.path().read_bytes()
    assert data.startswith(b'JWP1') and '客户甲'.encode() not in data
    p.close()
    p= b.new_page(viewport={'width':320,'height':800},is_mobile=True)
    p.set_default_timeout(5000)
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    p.evaluate("initialize([['2026-01-03 09:15','客户甲','对方','本机消息'],['2026-01-04 09:15','客户乙','对方','本机记录']],false)")
    click('找人')
    click('客户甲')
    click('设置头像')
    choose(photo('test','blue'))
    click('确认设置头像')
    click('找人')
    def receive(raw):
        click('头像交接')
        p.get_by_text('接收头像包',exact=True).click()
        p.get_by_label('头像包文件',exact=True).set_input_files(dict(name='Photos.jwp',mimeType='application/octet-stream',buffer=raw))
        p.get_by_label('接收交接口令',exact=True).fill(key)
        click('解密核对头像')
    p.evaluate("""()=>{
      const before=profile('客户甲').photo;
      const data=[['2026-01-03 09:15','客户甲','对方','本机消息'],['2026-01-04 09:15','北店','对方','本机记录'],['2026-01-05 09:15','南店','对方','请核对']];
      initialize(data,false,[],{profiles:new Map([['客户甲',{photo:before,group:'客户',note:'保留'}],['北店',{group:'客户',note:'保留备注'}]])});
      select(8)
    }""")
    receive(data)
    p.wait_for_selector('#toolBody:has-text("需指定 1 张")')
    first=p.locator('.photoAssign').filter(has_text='客户甲')
    other=p.locator('.photoAssign').filter(has_text='客户乙')
    assert not first.locator('input[type=checkbox]').is_checked()
    assert '本机无同名' in other.inner_text()
    click('改选联系人')
    assert not first.locator('input[type=checkbox]').count()
    def assign(alias,target):
        p.get_by_label('为 '+alias+' 选择本机代号',exact=True).fill(target)
    assign('客户甲','北店')
    first.locator('input[type=checkbox]').check()
    assign('客户乙','北店')
    other.locator('input[type=checkbox]').check()
    assert p.locator('.photoConflict').count()==2
    click('确认设置头像')
    assert p.evaluate("!profile('北店').photo")
    assign('客户乙','店')
    other.get_by_role('button',name='南店',exact=True).click()
    assert not other.locator('input[type=checkbox]').is_checked()
    other.locator('input[type=checkbox]').check()
    assert not p.locator('.photoConflict').count()
    assert '已选 2 张 · 替换 0 张 · 未指定 0 张' in p.inner_text('#toolBody')
    assert p.evaluate("document.querySelector('#tool').scrollWidth<=document.querySelector('#tool').clientWidth")
    click('确认设置头像')
    assert p.evaluate("contacts.size===3&&!contacts.has('客户乙')&&profile('北店').note==='保留备注'&&profile('客户甲').note==='保留'&&rows.length===3")
    for alias,i in [('客户甲',2),('北店',0),('南店',1)]:
        c=p.get_by_role('button',name=alias,exact=True).locator('canvas[data-photo]')
        assert c.evaluate('(c,i)=>c.getContext("2d").getImageData(50,50,1,1).data[i]',i)>115
    receive(data)
    p.wait_for_selector('#toolBody:has-text("需指定 1 张")')
    assign('客户乙','南店')
    assert other.locator('input[type=checkbox]').is_disabled()
    assert not errors,errors
    b.close()
