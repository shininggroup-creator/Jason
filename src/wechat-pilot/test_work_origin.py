"""Inspect exact source without leaking it on pause, reassignment or close."""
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
    summary=p.locator('#workOrigin summary')
    assert '09:00:07' in summary.inner_text()
    assert not p.locator('#workOrigin .originExcerpt').count()
    summary.click()
    p.wait_for_selector('#workOrigin .originExcerpt')
    assert '周二交货' in p.inner_text('#workOrigin') and '周三' not in p.inner_text('#workOrigin')
    p.fill('#party','乙店')
    assert '仍关联「甲店」' in p.inner_text('#workOrigin')
    summary.click()
    p.wait_for_selector('#workOrigin canvas[data-photo]')
    assert p.evaluate("document.querySelector('#editWork').scrollWidth<=document.querySelector('#editWork').clientWidth")
    p.evaluate('pauseScreen()')
    assert not p.locator('#workOrigin .originExcerpt').count()
    p.click('#resume')
    p.click('#cancelWork')
    p.wait_for_selector('#workOrigin summary',state='detached')
    p.evaluate("beginWork(byRow.get(dataset+'/2'))")
    summary.click()
    p.wait_for_selector('#workOrigin .originExcerpt')
    assert '已隐藏正文' in p.inner_text('#workOrigin') and '付款' not in p.inner_text('#workOrigin')
    assert not errors,errors
    browser.close()
