"""Explicit ciphertext clipboard, denial, reset, recovery and device handoff."""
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
    phone.evaluate("""()=>{
      window.copies=[];window.allowCopy=false;
      Object.defineProperty(navigator,'clipboard',{value:{
        readText(){throw Error('unexpected read')},
        async writeText(text){if(!allowCopy)throw Error('denied');copies.push(text)}
      }});
    }""")
    def prepare_copy():
        fill(phone,'导出交接口令',key)
        fill(phone,'重复交接口令',key)
        click(phone,'准备复制密文')
        phone.get_by_role('button',name='复制加密文本').wait_for()
    prepare_copy()
    click(phone,'复制加密文本')
    phone.wait_for_selector('#toolBody:has-text("未能复制")')
    with phone.expect_download() as dl:click(phone,'改为下载加密文件')
    encrypted=dl.value.path().read_bytes()
    assert not phone.evaluate('copies.length')
    phone.evaluate('allowCopy=true')
    click(phone,'复制加密文本')
    phone.wait_for_selector('#toolBody:has-text("密文已复制")')
    import base64
    data=phone.evaluate('copies[0]')
    assert data=='JASON-ENCRYPTED-1\n'+base64.b64encode(encrypted).decode()
    assert key not in data and msg not in data and '客户甲' not in data
    fill(phone,'导出交接口令',key)
    assert not phone.get_by_role('button',name='复制加密文本').count()
    prepare_copy()
    phone.evaluate('pauseScreen()')
    phone.click('#resume')
    assert not phone.get_by_role('button',name='复制加密文本').count()
    assert phone.evaluate('copies.length')==1
    phone.close()
    click(pc,'关闭')
    click(pc,'接收交接文件')
    pc.get_by_label('粘贴加密交接文本').evaluate("""(e,text)=>{
      const d=new DataTransfer();d.setData('text/plain',text);
      e.dispatchEvent(new ClipboardEvent('paste',{clipboardData:d,cancelable:true,bubbles:true}));
    }""",data)
    pc.wait_for_selector('#toolBody strong:text("已选交接文件")')
    fill(pc,'接收交接口令',key)
    click(pc,'解密并预览')
    pc.wait_for_selector('#toolBody:has-text("来自加密文件")')
    assert pc.get_by_label('微信文字',exact=True).input_value()==msg
    assert not errors,errors
    browser.close()
