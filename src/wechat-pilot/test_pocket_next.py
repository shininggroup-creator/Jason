"""Pending customer navigation, wraparound, progress and receipt resume."""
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
    phone.get_by_text('读取核对回执',exact=True).click()
    phone.get_by_label('核对回执文件',exact=True).set_input_files(dict(name='Reply.jwr',mimeType='application/octet-stream',buffer=receipt))
    fill(phone,'接收交接口令',key)
    click(phone,'校验核对回执')
    phone.wait_for_selector('#toolTitle:text("随身简报 · 回执")')
    assert '其他范围有 1 项可补入' in phone.inner_text('#toolBody')
    assert phone.get_by_role('button',name='合并并继续核对',exact=True).is_disabled()
    other=phone.get_by_role('checkbox',name='补入原第 2 项 乙店 检查样品',exact=True)
    assert not other.is_checked()
    other.check()
    click(phone,'合并并继续核对')
    assert scope.input_value()=='0'
    checks.check()
    assert '未附代号 · 2 项' in next_button.inner_text()
    assert next_button.evaluate('e=>document.activeElement===e')
    next_button.click()
    assert checks.count()==2 and scope.input_value()=='2'
    checks.first.check()
    assert next_button.is_hidden()
    scope.select_option(label='甲店')
    click(phone,'显示全部事项')
    checks.uncheck()
    scope.select_option(label='未附代号')
    click(phone,'只看未核对')
    checks.check()
    phone.wait_for_selector('.nextPocket canvas[data-photo]')
    assert '甲店 · 1 项' in next_button.inner_text()
    assert phone.evaluate("document.querySelector('#tool').scrollWidth<=document.querySelector('#tool').clientWidth")
    next_button.click()
    checks.check()
    assert next_button.is_hidden() and '全部核对完毕' in phone.inner_text('#toolBody')
    assert '已核对 4 / 4' in phone.inner_text('#toolBody')
    assert not errors,errors
    browser.close()
