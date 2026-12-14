"""Exact-photo groups, scope, manual correction and profile isolation."""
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
      initialize(Array.from({length:4725},(_,i)=>['2026-01-01 09:00','客户'+i,'对方','正文不显示']),false,[],{profiles:new Map()});
      const image=color=>{const c=document.createElement('canvas');c.width=c.height=112;
       const ctx=c.getContext('2d');ctx.fillStyle=color;ctx.fillRect(0,0,112,112);return c.toDataURL('image/jpeg').split(',')[1]};
      const red=image('red'),blue=image('blue');
      for(let i=0;i<14;i++)profiles.set('客户'+i,{...profile('客户'+i),photo:i<12?red:blue,salutation:'同名称呼'});
    }""")
    click('找人')
    click('大头像')
    click('核对共用头像 · 2 组')
    assert '正文不显示' not in p.inner_text('#toolBody')
    if '12 位共用' not in p.inner_text('#toolBody'):click('下一组')
    assert p.locator('#toolBody .identity').count()==10
    click('更多同图联系人')
    assert p.locator('#toolBody .identity').count()==12
    assert p.evaluate('tool.scrollWidth<=tool.clientWidth')
    click('更换头像 · 客户0')
    assert '这张头像也用于其他联系人' in p.inner_text('#toolBody')
    choose(photo('new','green'))
    click('确认设置头像')
    p.wait_for_selector('#toolBody:has-text("11 位共用")')
    assert p.evaluate("profile('客户0').photo!==profile('客户1').photo&&contacts.size===4725")
    click('更多同图联系人')
    click('查看档案 · 客户1')
    click('返回找人')
    p.get_by_label('按头像筛选').select_option('no')
    assert not p.get_by_text('核对共用头像 · 2 组').count()
    assert not errors,errors
    b.close()
