"""Stage an avatar while capturing text and reset it on identity changes."""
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
    import base64
    data=phone.evaluate("""()=>{
      const c=document.createElement('canvas');c.width=224;c.height=160;
      c.getContext('2d').fillRect(0,0,224,160);return c.toDataURL().split(',')[1]
    }""")
    def attach():
        phone.get_by_label('选择微信联系人头像').set_input_files(dict(name='sample.png',mimeType='image/png',buffer=base64.b64decode(data)))
        phone.wait_for_selector('.pocketBadge canvas[data-photo]')
        assert not phone.get_by_label('随消息带上头像').is_checked()
    def expand():
        phone.get_by_text('为此人补头像（可选）',exact=True).click()
    prepare(phone,'请核对尺寸')
    expand()
    attach()
    assert phone.evaluate("!profiles.has('客户甲')&&tool.scrollWidth<=tool.clientWidth")
    phone.get_by_label('随消息带上头像').check()
    click(phone,'取消附图')
    assert not phone.locator('.attachFace').count()
    attach()
    fill(phone,'微信联系人代号','客户乙')
    click(phone,'预览微信消息')
    assert not phone.locator('.attachFace').count()
    expand()
    attach()
    click(phone,'确认导入这条消息')
    phone.wait_for_selector('#profile canvas[data-photo]')
    assert phone.evaluate("validPhoto(profile('客户乙').photo)&&!profiles.has('客户甲')&&rows.length===1")
    click(phone,'微信单条')
    fill(phone,'微信文字','请确认收到')
    fill(phone,'微信联系人代号','客户乙')
    click(phone,'预览微信消息')
    assert not phone.get_by_label('选择微信联系人头像').count()
    assert not phone.get_by_label('随消息带上头像').is_checked()
    assert not errors,errors
    browser.close()
