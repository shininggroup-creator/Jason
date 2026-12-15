"""Session-local recent contacts, exact names, photos and return position."""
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
    p.evaluate("""()=>{
      initialize(Array.from({length:25},(_,i)=>['2026-01-03 09:15','店铺'+i,'对方','测试']),false);
      const c=document.createElement('canvas');c.width=c.height=112;
      profiles.set('店铺7',{group:'客户',note:'',photo:encodePhoto(c)});
      for(let i=0;i<23;i++)select(5,'店铺'+i,true);
      select(5,'店铺7',true);
    }""")
    click('找人')
    scope=p.get_by_label('按头像筛选')
    scope.select_option('recent')
    click('大头像')
    cards=p.locator('#list .person')
    assert cards.count()==20
    assert cards.first.get_attribute('aria-label')=='店铺7'
    cards.first.locator('canvas[data-photo]').wait_for()
    assert cards.nth(1).get_attribute('aria-label')=='店铺22'
    assert '店铺0' not in p.inner_text('#list')
    cards.nth(1).click()
    click('返回找人')
    assert scope.input_value()=='recent' and cards.first.get_attribute('aria-label')=='店铺22'
    click('客户')
    assert cards.count()==1 and cards.first.get_attribute('aria-label')=='店铺7'
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth&&!('recentPeople' in snapshotData())")
    p.evaluate("initialize([['2026-01-04 09:15','店铺7','对方','新的资料']],false)")
    click('找人')
    scope.select_option('recent')
    assert not cards.count()
    click('查看全部头像')
    assert cards.count()==1 and not errors,errors
    b.close()
