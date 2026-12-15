"""Self-test round trip via user-initiated clipboard with no account data."""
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
        p.goto(base+'#jason/roundtrip')
        p.wait_for_selector('#toolTitle:text("双端往返自检")')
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
    import json
    key=secrets.token_hex(16)
    second=secrets.token_hex(16)
    for p in [phone,pc]:
        p.evaluate("""Object.defineProperty(navigator,'clipboard',{value:{
            async writeText(s){window.transit=s}
        }})""")
    def copy(p,secret):
        fill(p,'导出交接口令',secret)
        fill(p,'重复交接口令',secret)
        click(p,'准备复制密文')
        click(p,'复制加密文本')
        p.wait_for_selector('#toolBody:has-text("已复制自检密文")')
        with p.expect_download() as d:click(p,'改为下载加密文件')
        assert d.value.suggested_filename==('Check-start.jwd' if p==pc else 'Check-reply.jwd')
        return p.evaluate('transit')
    def paste(p,text):
        box=p.get_by_label('粘贴自检密文')
        box.evaluate("""(el,text)=>{
          const d=new DataTransfer();d.setData('text/plain',text);
          el.dispatchEvent(new ClipboardEvent('paste',{clipboardData:d,cancelable:true,bubbles:true}));
        }""",text)
        assert box.input_value()==''
    def verify(p,secret):
        fill(p,'接收交接口令',secret)
        click(p,'校验自检文件')
    click(pc,'电脑发起自检')
    start=copy(pc,key)
    click(phone,'手机读取测试文件')
    paste(phone,start)
    paste(phone,'不应读取')
    verify(phone,key)
    phone.wait_for_selector('#toolBody:has-text("请选择有效的加密文件")')
    paste(phone,start)
    verify(phone,key)
    phone.wait_for_selector('#toolBody:has-text("测试文件已读回")')
    reply=copy(phone,second)
    paste(pc,start)
    verify(pc,key)
    pc.wait_for_selector('#toolBody:has-text("自检失败")')
    paste(pc,reply)
    verify(pc,second)
    pc.wait_for_selector('#toolBody:has-text("本轮文件往返通过")')
    assert not errors,errors
    browser.close()
