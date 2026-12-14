"""Single message avatar opt-in, reset and direct receipt."""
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
    click(phone,'关闭')
    phone.evaluate("""()=>{
      const data=['确认','确认','旧记录','缺秒'].map(x=>['2026-01-20 08:15','客户甲','对方',x]);
      initialize(data,false,[],{data,messageSeconds:[[0,59],[1,0],[3,21]]});
    }""")
    def photo(p,color):
        return p.evaluate('''color=>{
          const c=document.createElement("canvas");c.width=c.height=112;
          const ctx=c.getContext("2d");ctx.fillStyle=color;ctx.fillRect(0,0,112,112);
          const photo=encodePhoto(c);
          profiles.set("客户甲",{group:"客户",note:"本地备注",photo});
          return photo;
        }''',color)
    blue=photo(phone,'blue')
    click(phone,'微信单条')
    prepare(phone,'周一请核对样品')
    opt=phone.get_by_label('随消息带上头像',exact=True)
    assert not opt.is_checked()
    opt.check()
    fill(phone,'微信联系人代号','客户乙')
    click(phone,'预览微信消息')
    assert not opt.count()
    prepare(phone,'周一请核对样品')
    assert not opt.is_checked()
    def export(with_photo):
        opt.set_checked(with_photo)
        phone.get_by_text('加密带到另一台设备',exact=True).click()
        key=secrets.token_hex(16)
        fill(phone,'导出交接口令',key)
        fill(phone,'重复交接口令',key)
        with phone.expect_download() as doc:click(phone,'下载单条加密文件')
        data=doc.value.path().read_bytes()
        assert data.startswith(b'JWM4' if with_photo else b'JWM1')
        assert blue.encode() not in data and '客户甲'.encode() not in data
        return key,data
    export(False)
    key,data=export(True)
    assert phone.evaluate("document.querySelector('#tool').scrollWidth<=document.querySelector('#tool').clientWidth")
    pc.get_by_text('接收另一台设备的消息',exact=True).click()
    pc.locator('.singleTransfer input[type=file]').set_input_files(dict(name='msg.jwm',mimeType='application/octet-stream',buffer=data))
    fill(pc,'接收交接口令',key)
    click(pc,'解密并预览')
    pc.wait_for_selector('.faceCompare canvas[data-photo=true]')
    assert '06:15' in pc.inner_text('#toolBody')
    adopt=pc.get_by_label('为此联系人使用收到的头像')
    assert not adopt.is_checked()
    adopt.check()
    pc.get_by_label('跟进来源消息').select_option('0')
    click(pc,'确认追加 1 条')
    assert pc.evaluate("profile('客户甲').photo")==blue
    assert pc.evaluate("profile('客户甲').note")=='' and pc.evaluate('rows.length')==1
    pc.wait_for_selector('#workIdentity canvas[data-photo]')
    assert pc.evaluate('workSource===0&&workItems.length===0')
    pc.click('#cancelWork')
    click(pc,'接收交接文件')
    pc.get_by_label('选择交接文件',exact=True).set_input_files(dict(name='single.jwm',mimeType='application/octet-stream',buffer=data))
    pc.wait_for_selector('#toolBody strong:text("已选交接文件")')
    fill(pc,'接收交接口令',key)
    click(pc,'解密并预览')
    pc.wait_for_selector('#toolBody:has-text("新增 0 条")')
    assert pc.evaluate('rows.length')==1 and not errors,errors
    browser.close()
