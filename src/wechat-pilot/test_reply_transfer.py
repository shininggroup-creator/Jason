"""Explicit priority question handoff from PC to mobile, with exclusions."""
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
    phone=page('https://phone.test/','Australia/Brisbane',320)
    pc=page('http://127.0.0.1:8765/','Asia/Shanghai',1200)
    click(phone,'关闭')
    click(pc,'关闭')
    import base64
    pc.evaluate("""()=>{
      const data=['订单 A1 有现货吗？','订单 B1 运费多少？','谢谢','订单 A2 和订单 B3 可以发货吗？'].map((msg,i)=>['2026-01-20 08:1'+i,'客户甲','对方',msg]);
      data.push(['2026-01-20 08:15','客户乙','对方','需要加急，能否发货？']);
      initialize(data,false,[],{data,messageSeconds:[[0,59]]});
      select(3,'我先回复谁');
    }""")
    click(pc,'按人核对 · 2 位')
    click(pc,'核对 客户甲')
    click(pc,'带到手机核对')
    out=pc.locator('#toolBody')
    assert '可选 2 条 · 已选 0 条' in out.inner_text(),out.inner_text()
    assert all(x not in out.inner_text() for x in ['客户乙','谢谢','A2'])
    out.locator('label').filter(has_text='现货').locator('input').check()
    pc.get_by_text('加密选中的消息',exact=True).click()
    key=secrets.token_hex(16)
    fill(pc,'导出交接口令',key)
    fill(pc,'重复交接口令',key)
    pc.evaluate("ignored.add(0)")
    click(pc,'下载多条加密文件')
    assert '重新核对' in out.inner_text()
    pc.evaluate('ignored.delete(0)')
    with pc.expect_download() as doc:click(pc,'下载多条加密文件')
    data=doc.value.path().read_bytes()
    assert data.startswith(b'JWM3') and '客户甲'.encode() not in data
    phone.evaluate("""initialize([['2026-01-19 06:15','客户丙','对方','谢谢']],false)""")
    def receive(raw,valid=True):
        click(phone,'接收交接文件')
        phone.get_by_label('选择交接文件',exact=True).set_input_files(dict(name='batch.txt',mimeType='text/plain',buffer=b'JASON-ENCRYPTED-1\n'+base64.b64encode(raw)))
        phone.wait_for_selector('#toolBody strong:text("已选交接文件")')
        fill(phone,'接收交接口令',key)
        click(phone,'解密并预览')
        if not valid:
            phone.wait_for_selector('#toolBody:has-text("无法读取")')
            click(phone,'关闭')
            assert phone.evaluate('rows.length')==1
            return
        phone.wait_for_selector('#toolTitle:text("核对收到的消息")')
        return phone.inner_text('#toolBody')
    text=receive(data)
    assert '现货' in text and '运费' not in text and '08:10:59' in text,text
    click(phone,'确认追加 1 条')
    assert phone.evaluate('snapshotData().messageSeconds')==[[1,59]]
    assert not errors,errors
    browser.close()
