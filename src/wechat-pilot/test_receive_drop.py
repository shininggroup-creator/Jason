"""Explicit paste or drop of encrypted handoffs with real browser crypto."""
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
    pc=page('http://127.0.0.1:8765/','Asia/Shanghai',1200)
    msg='订单A 需要十箱\n周三可以发货吗'
    prepare(phone,msg)
    phone.get_by_text('加密带到另一台设备',exact=True).click()
    key=secrets.token_hex(16)
    fill(phone,'导出交接口令',key)
    fill(phone,'重复交接口令',key)
    with phone.expect_download() as doc:click(phone,'下载单条加密文件')
    data=doc.value.path().read_bytes()
    assert data.startswith(b'JWM1') and msg.encode() not in data and '客户甲'.encode() not in data
    import base64
    click(pc,'关闭')
    click(pc,'接收交接文件')
    box=pc.get_by_label('粘贴加密交接文本')
    def paste(text):
        box.evaluate("""(el,text)=>{
          const d=new DataTransfer();d.setData('text/plain',text);
          if(el.dispatchEvent(new ClipboardEvent('paste',{clipboardData:d,bubbles:true,cancelable:true})))throw Error();
        }""",text)
    paste('普通文字不应显示')
    assert box.input_value()=='' and '普通文字' not in pc.inner_text('#toolBody')
    paste('JASON-ENCRYPTED-1\r\n'+base64.b64encode(data).decode()+'\r\n')
    pc.wait_for_selector('#toolBody strong:text("已选交接文件")')
    fill(pc,'接收交接口令',key)
    click(pc,'解密并预览')
    pc.wait_for_selector('#toolBody:has-text("来自加密文件")')
    assert pc.get_by_label('微信文字',exact=True).input_value()==msg
    click(pc,'关闭')
    click(pc,'接收交接文件')
    def drop(n):
        box.evaluate("""(el,[n,raw])=>{
          const d=new DataTransfer();
          for(let i=0;i<n;i++)d.items.add(new File([new Uint8Array(raw)],'msg.jwm'));
          if(el.dispatchEvent(new DragEvent('drop',{dataTransfer:d,bubbles:true,cancelable:true})))throw Error();
        }""",[n,list(data)])
    drop(2)
    assert '单个交接文件' in pc.inner_text('#toolBody')
    drop(1)
    pc.wait_for_selector('#toolBody strong:text("已选交接文件")')
    fill(pc,'接收交接口令',key)
    click(pc,'解密并预览')
    pc.wait_for_selector('#toolBody:has-text("来自加密文件")')
    assert pc.get_by_label('微信文字',exact=True).input_value()==msg
    assert not errors,errors
    browser.close()
