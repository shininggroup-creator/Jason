"""Verify contact selection beyond 200 and visual checks before draft review."""
import secrets
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':375,'height':820})
    p.set_default_timeout(4500)
    errors=[]
    url='https://pilot.test/'
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('dialog',lambda d:d.accept())
    p.add_init_script("window.copies=[];Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>window.copies.push(text)}})")
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(label):
        p.get_by_role('button',name=label,exact=True).click()
    p.set_viewport_size({'width':320,'height':780})
    p.evaluate("""()=>{
      const data=Array.from({length:4723},(_,i)=>['2026-04-03 09:00','店铺'+i,'对方','需要报价']);
      data.push(['2026-04-02 08:00','南店','对方','请核对'],['2026-04-01 08:00','北店','对方','请核对']);
      initialize(data,false);
      const c=document.createElement('canvas');c.width=c.height=112;
      const ctx=c.getContext('2d');ctx.fillStyle='red';ctx.fillRect(0,0,112,112);
      const pref={group:'客户',note:'',salutation:'王经理'};
      profiles.set('南店',{...pref,photo:encodePhoto(c)});profiles.set('北店',pref);
      beginWork()
    }""")
    assert p.evaluate("Array.from(contacts.keys()).indexOf('南店')>200")
    p.fill('#party','店铺')
    assert p.locator('#workIdentity button').count()==5
    p.fill('#party','王经理')
    p.wait_for_selector('#workIdentity .face[data-photo]')
    assert p.locator('#workIdentity button').count()==2
    p.locator('#workIdentity').get_by_role('button',name='南店').click()
    assert p.input_value('#party')=='南店' and '多人使用' in p.inner_text('#workIdentity')
    click('放大头像')
    assert p.locator('#workIdentity .face').bounding_box()['width']==112
    assert p.evaluate("document.querySelector('#editWork').scrollWidth<=document.querySelector('#editWork').clientWidth")
    p.fill('#party','北店')
    assert '代号占位头像' in p.inner_text('#workIdentity') and not p.locator('#workIdentity [data-photo]').count()
    p.fill('#party','未登记对象')
    assert not p.locator('#workIdentity canvas').count()
    click('取消')
    p.evaluate("openDraft(contacts.get('南店')[0])")
    p.wait_for_selector('#draftIdentity .face[data-photo]')
    assert '多人使用' in p.inner_text('#draftIdentity')
    click('放大头像')
    assert p.is_disabled('#copyDraft')
    p.fill('#draft','请核实交货时间')
    p.click('#queueDraft')
    p.wait_for_selector('#toolBody article .face[data-photo]')
    zoom=p.locator('#toolBody article .inspectFace').first
    zoom.click()
    assert zoom.locator('canvas').bounding_box()['width']==112
    assert p.evaluate('tool.scrollWidth<=tool.clientWidth')
    zoom.click()
    assert zoom.get_attribute('aria-expanded')=='false'
    click('打开核对')
    p.wait_for_selector('#draftIdentity .face[data-photo]')
    assert p.is_disabled('#copyDraft') and p.evaluate('window.copies')==[]
    p.click('#closeDraft')
    p.wait_for_selector('#draftIdentity canvas',state='detached')
    assert not errors,errors
    b.close()
