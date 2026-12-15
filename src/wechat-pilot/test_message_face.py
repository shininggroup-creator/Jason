"""Opt-in JWM4 avatar and identity conflicts on narrow screens."""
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
    import base64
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
    click(phone,'微信多条交接')
    fill(phone,'选择联系人代号','客户甲')
    out=phone.locator('#toolBody')
    opt=phone.get_by_label('随消息带上头像',exact=True)
    assert not opt.is_checked()
    out.locator('label').filter(has_text='08:15:59').locator('input').check()
    assert '保留秒数' in out.inner_text()
    opt.check()
    assert '含一张头像' in out.inner_text()
    phone.get_by_text('加密选中的消息',exact=True).click()
    key=secrets.token_hex(16)
    fill(phone,'导出交接口令',key)
    fill(phone,'重复交接口令',key)
    with phone.expect_download() as doc:click(phone,'下载多条加密文件')
    data=doc.value.path().read_bytes()
    assert data.startswith(b'JWM4') and '客户甲'.encode() not in data
    phone.close()
    click(pc,'关闭')
    pc.evaluate("""initialize([['2026-01-20 06:15','客户甲','对方','缺秒']],false)""")
    pc.set_viewport_size(dict(width=320,height=800))
    green=photo(pc,'green')
    def receive(raw,valid=True):
        click(pc,'接收交接文件')
        pc.get_by_label('选择交接文件',exact=True).set_input_files(dict(name='batch.txt',mimeType='text/plain',buffer=b'JASON-ENCRYPTED-1\n'+base64.b64encode(raw)))
        pc.wait_for_selector('#toolBody strong:text("已选交接文件")')
        fill(pc,'接收交接口令',key)
        click(pc,'解密并预览')
        if not valid:
            pc.wait_for_selector('#toolBody:has-text("无法读取")')
            click(pc,'关闭')
            assert pc.evaluate('rows.length')==1
            return
        pc.wait_for_selector('#toolTitle:text("核对收到的消息")')
        return pc.inner_text('#toolBody')
    assert blue.encode() not in data
    receive(b'JWM3'+data[4:],False)
    assert '两张头像不同' in receive(data)
    pc.wait_for_selector('.faceCompare canvas[data-photo=true]:visible')
    pc.wait_for_selector('.faceCompare>div:nth-child(2) canvas[data-photo=true]')
    assert pc.evaluate("document.querySelector('#tool').scrollWidth<=document.querySelector('#tool').clientWidth")
    btn=pc.get_by_role('button',name='确认追加 1 条')
    assert btn.is_disabled()
    pc.get_by_label('已核实是同一人').check()
    assert btn.is_enabled()
    click(pc,'同名不同人')
    adopt=pc.get_by_label('为此联系人使用收到的头像')
    assert not adopt.is_checked()
    adopt.check()
    click(pc,'恢复原设备代号')
    assert btn.is_disabled()
    click(pc,'同名不同人')
    assert not adopt.is_checked()
    adopt.check()
    btn.click()
    assert pc.evaluate("profile('客户甲 · 2').photo")==blue
    assert pc.evaluate("profile('客户甲 · 2').note")=='' and pc.evaluate('rows[0].second')==59
    assert pc.evaluate("profile('客户甲').photo")==green
    receive(data)
    pc.get_by_label('已核实是同一人').check()
    btn.click()
    assert pc.evaluate("profile('客户甲').photo")==green
    assert pc.evaluate("rows.length")==3 and not errors,errors
    browser.close()
