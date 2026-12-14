"""Restore mobile customer context and invalidate stale exports on undo."""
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
      const c=document.createElement('canvas');c.width=c.height=112;
      const tasks=[['甲店',encodePhoto(c)],['乙店',null],null,null].map((person,i)=>{
        const at='2026-01-03T11:0'+i;
        return [at,Date.parse(at),'检查样品',person];
      });
      content.replaceChildren();
      messageTransfer(content,tasks,null,false,false,true)
    }""")
    key=secrets.token_hex(16)
    def save(summary,button):
        pc.get_by_text(summary,exact=True).click()
        fill(pc,'导出交接口令',key)
        fill(pc,'重复交接口令',key)
        with pc.expect_download() as doc:click(pc,button)
        return doc.value.path().read_bytes()
    data=save('加密随身简报','下载加密简报')
    def read(p,data):
        click(p,'关闭')
        click(p,'接收交接文件')
        p.get_by_label('选择交接文件').set_input_files(dict(name='Brief.jwb',mimeType='application/octet-stream',buffer=data))
        fill(p,'接收交接口令',key)
        click(p,'解密查看简报')
        p.wait_for_selector('#toolTitle:text("随身简报 · 只读")')
    read(pc,data)
    pc.locator('#toolBody input[type=checkbox]').nth(1).check()
    receipt=save('导出核对回执','下载加密回执')
    read(phone,data)
    next_button=phone.locator('.nextPocket')
    scope=phone.get_by_label('按联系人查看')
    checks=phone.locator('#toolBody input[type=checkbox]:visible')
    assert '逐人核对' in next_button.inner_text()
    next_button.click()
    assert scope.input_value()=='0' and checks.count()==1 and next_button.is_hidden()
    undo=phone.get_by_role('button',name='撤销上次核对')
    assert undo.is_hidden()
    checks.check()
    next_button.click()
    assert scope.input_value()=='1'
    checks.check()
    phone.get_by_text('导出核对回执',exact=True).click()
    fill(phone,'导出交接口令',key)
    next_button.click()
    undo.click()
    assert scope.input_value()=='1' and not checks.is_checked()
    assert phone.locator('#toolBody :focus').evaluate('e=>e.type')=='checkbox'
    assert phone.get_by_label('导出交接口令',exact=True).input_value()==''
    assert '已核对 1 / 4' in phone.inner_text('#toolBody')
    assert phone.evaluate("document.querySelector('#tool').scrollWidth<=document.querySelector('#tool').clientWidth")
    undo.click()
    assert scope.input_value()=='0' and not checks.is_checked() and undo.is_hidden()
    assert phone.get_by_text('导出核对回执',exact=True).count()==0
    click(phone,'显示全部事项')
    checks.check()
    checks.uncheck()
    click(phone,'只看未核对')
    undo.click()
    assert checks.is_checked()
    read(phone,data)
    assert undo.is_hidden() and checks.count()==4 and not errors,errors
    browser.close()
