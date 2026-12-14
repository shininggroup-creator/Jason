"""Mock the OS file picker only. No live sharing or external destination."""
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
      window.transfers=[];
      window.allowFile=false;
      Object.defineProperty(navigator,'canShare',{value:p=>allowFile&&p.files.length===1});
      Object.defineProperty(navigator,'share',{value:async p=>{
        if(Object.keys(p).join()!=='files')throw Error();
        transfers.push([p.files[0].name,await p.files[0].text()]);
        if(transfers.length===1)throw new DOMException('cancel','AbortError');
      }});
    }""")
    def prepare_share():
        fill(phone,'导出交接口令',key)
        fill(phone,'重复交接口令',key)
        click(phone,'准备系统分享')
    prepare_share()
    phone.wait_for_selector('#toolBody:has-text("不支持系统文件分享")')
    with phone.expect_download() as dl:click(phone,'改为下载加密文件')
    assert dl.value.path().read_bytes().startswith(b'JWM1')
    phone.evaluate('allowFile=true')
    prepare_share()
    share='打开系统分享菜单'
    phone.get_by_role('button',name=share).wait_for()
    assert not phone.evaluate('transfers.length')
    phone.evaluate("pauseScreen()")
    phone.click('#resume')
    assert not phone.get_by_role('button',name=share).count()
    prepare_share()
    click(phone,share)
    phone.wait_for_selector('#toolBody:has-text("已取消")')
    click(phone,share)
    phone.wait_for_selector('#toolBody:has-text("无法确认是否送达")')
    assert phone.evaluate('transfers.length')==2
    filename,data=phone.evaluate('transfers[1]')
    assert filename=='Single-message.txt' and data.startswith('JASON-ENCRYPTED-1')
    assert msg not in data and '客户甲' not in data and key not in data
    pc.get_by_text('接收另一台设备的消息',exact=True).click()
    def receive(blob):
        pc.locator('.singleTransfer input[type=file]').set_input_files(dict(name=filename,mimeType='text/plain',buffer=blob))
        fill(pc,'接收交接口令',key)
        click(pc,'解密并预览')
    receive((data[:-6]+'######').encode())
    pc.wait_for_selector('#toolBody:has-text("无法读取")')
    receive(data.encode())
    pc.wait_for_selector('#toolBody:has-text("来自加密文件")')
    click(pc,'确认导入这条消息')
    assert pc.evaluate('snapshotData().data')==[['2026-01-20 06:15','客户甲','对方',msg]]
    assert pc.evaluate("""()=>{
      const bytes=Uint8Array.from({length:130001},(_,i)=>i%255);
      return portableMessage(bytes,'Selected-messages.txt').arrayBuffer().then(b=>readMessageBytes(b,200000).every((v,i)=>v===bytes[i]));
    }""")
    assert not errors,errors
    print('PASS simulated share, file-only ciphertext, cancel, fallback, pause, tamper and roundtrip')
    browser.close()
