"""Encrypted work-only day plan between isolated browsers."""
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
     const task=(subject,extra={})=>({subject,source:null,party:'客户甲',scope:'工作',stage:'待处理',startAt:'2026-01-03T23:15',note:'备注不带走',...extra});
     workItems=[task('核对交期'),task('另一个项目'),task('家庭安排',{scope:'家庭'}),task('付款'),task('聊天关联',{source:0}),task('历史事项',{stage:'已完成'})];
    }""")
    fill(pc,'简报日期','2026-01-03')
    body=pc.locator('#toolBody')
    assert body.locator('input[type=checkbox]').count()==2
    body.locator('label').filter(has_text='核对交期').locator('input').check()
    pc.get_by_text('加密随身简报',exact=True).click()
    key=secrets.token_hex(16)
    fill(pc,'导出交接口令',key)
    fill(pc,'重复交接口令',key)
    with pc.expect_download() as doc:click(pc,'下载加密简报')
    data=doc.value.path().read_bytes()
    assert data.startswith(b'JWB1') and '核对交期'.encode() not in data
    pc.close()
    phone=page('https://phone.test/','Australia/Brisbane',320)
    phone.get_by_text('读取随身简报',exact=True).click()
    def read(raw):
        phone.get_by_label('简报文件',exact=True).set_input_files(dict(name='Pocket.jwb',mimeType='application/octet-stream',buffer=raw))
        fill(phone,'接收交接口令',key)
        click(phone,'解密查看简报')
    phone.evaluate('''()=>{window.readOriginal=File.prototype.arrayBuffer;File.prototype.arrayBuffer=async()=>{throw Error('private-detail')}}''')
    read(data)
    phone.wait_for_selector('#toolBody:has-text("文件读取失败")')
    assert 'private-detail' not in phone.inner_text('#toolBody')
    phone.evaluate('()=>{File.prototype.arrayBuffer=window.readOriginal}')
    read(b'JWM1'+data[4:])
    phone.wait_for_selector('#toolBody:has-text("文件格式不符")')
    read(data[:-1]+bytes([data[-1]^1]))
    phone.wait_for_selector('#toolBody:has-text("解密校验失败")')
    # Delay a real file digest until the replacement has opened.
    phone.evaluate('''()=>{
        const original=crypto.subtle.digest.bind(crypto.subtle);
        crypto.subtle.digest=async(...args)=>{
            crypto.subtle.digest=original;
            const result=await original(...args);
            return new Promise(resolve=>{
                window.releaseDigest=()=>resolve(result);
                document.body.dataset.digestPending='yes';
            });
        };
    }''')
    read(data)
    phone.wait_for_selector('body[data-digest-pending]')
    click(phone,'停止等待简报')
    assert '本次结果已作废' in phone.inner_text('#toolBody')
    read(data)
    phone.wait_for_selector('#toolTitle:text("随身简报 · 只读")')
    body=phone.locator('#toolBody')
    assert '2026-01-04 01:15' in body.inner_text() and '原时间 2026-01-03 23:15' in body.inner_text()
    assert all(x not in body.inner_text() for x in ('客户甲','另一个项目','备注不带走'))
    body.locator('input[type=checkbox]').check()
    phone.evaluate('''async()=>{window.releaseDigest();await new Promise(resolve=>setTimeout(resolve,0))}''')
    assert '已核对 1 / 1' in body.inner_text()
    assert phone.evaluate("document.querySelector('#tool').scrollWidth<=document.querySelector('#tool').clientWidth")
    assert not errors,errors
    browser.close()
