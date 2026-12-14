"""Follow up an older WeChat message without duplicating records or work."""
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
      initialize([['2026-02-01 10:30','客户甲','对方','另一条']],false);
      const c=document.createElement('canvas');c.width=c.height=112;
      profiles.set('客户甲',{group:'客户',note:'',photo:encodePhoto(c)});
    }""")
    def preview():
        click(p,'微信单条')
        prepare(p,'请安排交货')
    preview()
    plan=p.get_by_label('导入后记录下一步')
    assert not plan.is_checked()
    plan.check()
    click(p,'确认导入这条消息')
    p.wait_for_selector('#workIdentity canvas[data-photo]')
    assert p.input_value('#party')=='客户甲' and p.input_value('#category')=='交货'
    assert p.evaluate('workSource===1&&workItems.length===0&&rows.length===2')
    p.click('#cancelWork')
    preview()
    click(p,'为已有消息记录下一步')
    p.fill('#subject','确认时间')
    p.click('#workForm button[type=submit]')
    p.wait_for_selector('#editWork',state='hidden')
    assert p.evaluate('workItems.length===1&&workItems[0].source===1&&rows.length===2')
    preview()
    click(p,'查看已有跟进')
    assert p.input_value('#subject')=='确认时间'
    assert p.evaluate("workItems.length===1&&editing===workItems[0]&&rows.length===2")
    p.click('#cancelWork')
    p.evaluate("workItems.push({...workItems[0],id:newId(),subject:'确认地址'})")
    preview()
    click(p,'查看已有跟进')
    p.get_by_role('button',name='确认地址 · 待处理').click()
    assert p.evaluate("editing===workItems[1]&&workItems.length===2&&rows.length===2")
    p.click('#cancelWork')
    p.evaluate("initialize(Array(2).fill(['2026-01-20 08:15','客户甲','对方','请安排交货']),false)")
    preview()
    assert '匹配多条记录' in p.inner_text('#toolBody')
    assert not p.get_by_role('button',name='为已有消息记录下一步').count()
    assert not errors,errors
    browser.close()
