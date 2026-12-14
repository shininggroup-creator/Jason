"""Simulated file-only share and matching binary original for receipt review."""
import base64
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
    pc.evaluate("""()=>{
     const task=(subject,extra={})=>({subject,source:null,party:'客户甲',scope:'工作',stage:'待处理',startAt:'2026-01-03T23:15',note:'备注不带走',...extra});
     workItems=[task('核对交期'),task('另一个项目'),task('家庭安排',{scope:'家庭'}),task('付款'),task('聊天关联',{source:0}),task('历史事项',{stage:'已完成'})];
    }""")
    fill(pc,'简报日期','2026-01-03')
    body=pc.locator('#toolBody')
    assert body.locator('input[type=checkbox]').count()==2
    body.locator('label').filter(has_text='核对交期').locator('input').check()
    body.locator('label').filter(has_text='另一个项目').locator('input').check()
    pc.get_by_text('加密随身简报',exact=True).click()
    key=secrets.token_hex(16)
    def share(p,filename):
        p.evaluate("""()=>{
          window.sent=[];
          Object.defineProperty(navigator,'canShare',{value:d=>d.files.length===1});
          Object.defineProperty(navigator,'share',{value:async d=>{
            if(Object.keys(d).join()!=='files')throw Error();
            const f=d.files[0];window.sent.push([f.name,f.type,await f.text()]);
          }});
        }""")
        fill(p,'导出交接口令',key)
        fill(p,'重复交接口令',key)
        click(p,'准备系统分享')
        p.get_by_text('打开系统分享菜单',exact=True).wait_for()
        assert p.evaluate('sent.length')==0
        click(p,'打开系统分享菜单')
        p.wait_for_selector('#toolBody:has-text("系统菜单已结束")')
        name,mime,text=p.evaluate('sent[0]')
        assert name==filename and mime=='text/plain' and key not in text and '核对交期' not in text
        return text.encode()
    encoded=share(pc,'Pocket.txt')
    with pc.expect_download() as download:click(pc,'保存本次简报原件')
    original=download.value.path().read_bytes()
    assert original.startswith(b'JWB1') and base64.b64decode(encoded.splitlines()[1])==original
    def load(p,raw,reply=False):
        p.get_by_text('读取核对回执' if reply else '读取随身简报',exact=True).click()
        p.get_by_label('核对回执文件' if reply else '简报文件',exact=True).set_input_files(dict(name='transfer.txt',mimeType='text/plain',buffer=raw))
        fill(p,'接收交接口令',key)
        click(p,'校验核对回执' if reply else '解密查看简报')
        if not reply:p.wait_for_selector('#toolTitle:text("随身简报 · 只读")')
    # Simulate saving the encrypted text with Windows newlines before opening.
    load(phone,b'\xef\xbb\xbf'+encoded.replace(b'\n',b'\r\n')+b'\r\n')
    phone.locator('#toolBody input[type=checkbox]').first.check()
    phone.get_by_text('导出核对回执',exact=True).click()
    reply=share(phone,'Pocket-reply.txt')
    load(pc,original)
    load(pc,reply+b'\n',True)
    pc.wait_for_selector('#toolTitle:text("随身简报 · 回执")')
    assert '已核对 1 项 · 未核对 1 项' in body.inner_text()
    assert not errors,errors
    browser.close()
