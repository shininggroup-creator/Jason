"""Encrypted alias-only handoff, photo isolation and filtered progress."""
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
        p.goto(base+'#jason/pocket')
        p.wait_for_selector('#toolTitle:text("随身简报")')
        return p
    def click(p,t):
        p.get_by_role('button',name=t,exact=True).click()
    def fill(p,t,v):
        p.get_by_label(t,exact=True).fill(v)
    pc=page('http://127.0.0.1:8765/','Asia/Shanghai',1200)
    pc.evaluate("""()=>{
      initialize(['南店','北店','东店','西店'].map(name=>['2026-01-02 08:15',name,'对方','原消息']),false);
      const canvas=document.createElement('canvas');canvas.width=canvas.height=112;
      profiles.set('南店',{group:'客户',note:'内部资料',photo:encodePhoto(canvas)});
      profiles.set('西店',{group:'客户',note:'',muted:true});
      workItems=['南店','北店','东店','西店'].map((party,i)=>({subject:'核对交期',source:null,party,scope:'工作',stage:'待处理',startAt:'2026-01-03T10:0'+i}));
    }""")
    fill(pc,'简报日期','2026-01-03')
    assert '西店' not in pc.inner_text('#toolBody')
    for box in pc.locator('#toolBody label').filter(has_text='核对交期').locator('input').all():box.check()
    pc.get_by_label('仅附代号 · 北店').check()
    pc.get_by_label('附上头像和代号 · 南店').check()
    pc.get_by_text('加密随身简报',exact=True).click()
    key=secrets.token_hex(16)
    fill(pc,'导出交接口令',key)
    fill(pc,'重复交接口令',key)
    with pc.expect_download() as doc:click(pc,'下载加密简报')
    data=doc.value.path().read_bytes()
    assert data.startswith(b'JWB3') and '北店'.encode() not in data
    pc.close()
    phone=page('https://phone.test/','Australia/Brisbane',320)
    phone.evaluate("""()=>{
      const canvas=document.createElement('canvas');canvas.width=canvas.height=112;
      profiles.set('北店',{group:'客户',note:'保留',photo:encodePhoto(canvas)});
    }""")
    click(phone,'关闭')
    click(phone,'接收交接文件')
    phone.get_by_label('选择交接文件').set_input_files(dict(name='Brief.jwb',mimeType='application/octet-stream',buffer=data))
    fill(phone,'接收交接口令',key)
    click(phone,'解密查看简报')
    phone.wait_for_selector('.pocketBadge canvas[data-photo]')
    body=phone.locator('#toolBody')
    assert body.locator('.pocketBadge').count()==2 and body.locator('canvas[data-photo]').count()==1
    assert all(x not in body.inner_text() for x in ['内部资料','东店','西店'])
    scope=phone.get_by_label('按联系人查看',exact=True)
    scope.select_option(label='北店')
    assert body.locator('input[type=checkbox]:visible').count()==1
    assert body.locator('canvas:visible').get_attribute('title')=='代号占位头像'
    click(phone,'只看未核对')
    body.locator('input[type=checkbox]:visible').check()
    assert '当前联系人已核对完毕' in body.inner_text()
    scope.select_option(label='南店')
    assert body.locator('canvas[data-photo]:visible').count()==1
    assert '已核对 1 / 4 · 当前 0 / 1' in body.inner_text()
    scope.select_option(label='未附代号')
    assert body.locator('input[type=checkbox]:visible').count()==2
    scope.select_option(label='全部联系人')
    assert body.locator('input[type=checkbox]:visible').count()==3
    assert phone.evaluate("profile('北店').note==='保留'")
    assert not errors,errors
    browser.close()
