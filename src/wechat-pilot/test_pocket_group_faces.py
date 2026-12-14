"""Explicit bulk photos, revocation, selection changes and receipt-side privacy."""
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
    phone=page('https://phone.test/','Australia/Brisbane',320)
    pc.set_viewport_size({'width':320,'height':780})
    pc.evaluate("""()=>{
      const names=['南店','北店','东店','西店','新店','亲友'];
      initialize(names.map(name=>['2026-01-02 08:15',name,'对方','原消息']),false);
      const canvas=document.createElement('canvas');canvas.width=canvas.height=112;
      for(const name of names){
        if(name==='东店')continue;
        profiles.set(name,{group:name==='亲友'?'家人':'客户',note:'内部资料',photo:encodePhoto(canvas),muted:name==='西店'});
      }
      workItems=names.map((party,i)=>({subject:'核对交期',source:null,party,scope:'工作',stage:'待处理',startAt:'2026-01-03T10:0'+i}));
    }""")
    fill(pc,'简报日期','2026-01-03')
    body=pc.locator('#toolBody')
    assert '西店' not in body.inner_text() and '亲友' not in body.inner_text()
    tasks=body.locator('label').filter(has_text='核对交期').locator('input')
    for i in range(3):tasks.nth(i).check()
    bulk='为已选工作附上头像和代号'
    def opt(name):
        return pc.get_by_label('附上头像和代号 · '+name)
    alias=pc.get_by_label('仅附代号 · 东店')
    assert not opt('南店').is_checked()
    click(pc,bulk)
    assert opt('南店').is_checked() and opt('北店').is_checked() and not alias.is_checked()
    tasks.nth(3).check()
    assert not opt('新店').is_checked()
    alias.check()
    assert '仅代号 1 项' in body.inner_text()
    click(pc,'全部改为不附身份')
    assert all(not opt(n).is_checked() for n in ['南店','北店','新店']) and not alias.is_checked()
    click(pc,bulk)
    tasks.nth(3).uncheck()
    tasks.nth(3).check()
    assert not opt('新店').is_checked()
    assert '未附身份 2 项' in body.inner_text()
    assert pc.evaluate("tool.scrollWidth<=tool.clientWidth")
    pc.get_by_text('加密随身简报',exact=True).click()
    key=secrets.token_hex(16)
    fill(pc,'导出交接口令',key)
    fill(pc,'重复交接口令',key)
    with pc.expect_download() as doc:click(pc,'下载加密简报')
    data=doc.value.path().read_bytes()
    assert data.startswith(b'JWB2')
    click(phone,'关闭')
    click(phone,'接收交接文件')
    phone.get_by_label('选择交接文件').set_input_files(dict(name='Brief.jwb',mimeType='application/octet-stream',buffer=data))
    fill(phone,'接收交接口令',key)
    click(phone,'解密查看简报')
    phone.locator('.pocketBadge canvas[data-photo]').nth(1).wait_for()
    body=phone.locator('#toolBody')
    assert body.locator('.pocketBadge').count()==2
    assert all(x not in body.inner_text() for x in ['内部资料','东店','新店','亲友','西店','原消息'])
    assert all(x in body.inner_text() for x in ['南店','北店'])
    assert not errors,errors
    browser.close()
