"""Restore the linked or saved contact without changing work fields."""
from pathlib import Path
import shutil
import secrets
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=shutil.which('chromium'))
    errors=[]
    def page(base,zone,width):
        p=browser.new_page(viewport={'width':width,'height':800},timezone_id=zone,is_mobile=width<400)
        p.set_default_timeout(5000)
        p.route(base,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.on('request',lambda r:errors.append(r.url) if r.url!=base else None)
        p.on('dialog',lambda d:d.accept())
        p.goto(base+'#jason/wechat')
        p.wait_for_selector('#toolTitle:text("微信单条")')
        return p
    def click(p,t):
        p.get_by_role('button',name=t,exact=True).click()
    def fill(p,t,v):
        p.get_by_label(t,exact=True).fill(v)
    def prepare(p,text):
        fill(p,'微信文字',text)
        fill(p,'微信联系人代号','客户甲')
        fill(p,'微信消息时间','2026-01-20T08:15')
        click(p,'预览微信消息')
    phone=page('https://phone.test/','Australia/Brisbane',320)
    p=phone
    click(p,'关闭')
    p.evaluate("""()=>{
      const data=[['2026-01-01 09:00','甲店','我','周二交货'],['2026-01-01 09:00','甲店','我','周三交货'],['2026-01-02 11:00','乙店','对方','请核对付款']];
      initialize(data,false,[],{data,messageSeconds:[[0,7],[1,17]]});
      const c=document.createElement('canvas');c.width=c.height=112;
      profiles.set('甲店',{group:'客户',note:'',photo:encodePhoto(c)});
      beginWork(byRow.get(dataset+'/0'));
    }""")
    p.fill('#subject','核对交货数量')
    p.fill('#project','项目乙')
    p.fill('#party','乙店')
    click(p,'使用原消息联系人 · 甲店')
    p.wait_for_selector('#workIdentity canvas[data-photo]')
    assert p.evaluate("document.activeElement.id==='party'&&workSource===0&&!workItems.length")
    assert p.input_value('#project')=='项目乙' and p.input_value('#subject')=='核对交货数量'
    p.fill('#party','乙店')
    p.click('#workForm button[type=submit]')
    p.wait_for_selector('#editWork',state='hidden')
    p.evaluate('beginWork(null,workItems[0])')
    click(p,'使用原消息联系人 · 甲店')
    click(p,'恢复已保存的联系人 · 乙店')
    assert p.input_value('#party')=='乙店'
    assert p.evaluate("workItems[0].party==='乙店'&&workSource===0")
    p.evaluate("window.oldButton=document.querySelector('.restoreParty')")
    p.fill('#party','丙店')
    p.evaluate("oldButton.click()")
    assert p.input_value('#party')=='丙店'
    assert p.evaluate("document.querySelector('#editWork').scrollWidth<=document.querySelector('#editWork').clientWidth")
    p.click('#cancelWork')
    p.evaluate("beginWork(null,{...workItems[0],delivery:{}})")
    assert not p.locator('.restoreParty').count()
    p.fill('#party','甲店')
    click(p,'恢复已保存的联系人 · 乙店')
    assert not errors,errors
    browser.close()
