"""Selective receipt, seconds, alias change, skipped rows and source binding."""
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
    p=phone
    click(p,'关闭')
    p.evaluate("""()=>{
      initialize([['2026-01-20 06:15','客户甲','对方','已收到']],false);
      const items=['已收到','请确认报价','请安排交货','请安排交货'].map((text,i)=>[
       ['2026-01-20 08:15','客户甲','对方',text],'2026-01-20T06:15',i||null]);
      reviewMessages(items)
    }""")
    target=p.get_by_label('跟进来源消息')
    assert target.input_value()=='' and target.locator('option').count()==4
    target.select_option('1')
    assert p.locator('.planSource').inner_text()=='请确认报价'
    p.locator('label.planned input').uncheck()
    assert target.input_value()=='' and p.locator('.planSource').is_hidden()
    target.select_option('3')
    fill(p,'本机联系人代号','客户乙')
    assert target.input_value()==''
    fill(p,'本机联系人代号','客户甲')
    target.select_option('3')
    assert p.evaluate("tool.scrollWidth<=tool.clientWidth")
    click(p,'确认追加 2 条')
    p.wait_for_selector('#editWork[open]')
    assert p.input_value('#party')=='客户甲'
    assert p.evaluate("rows.length===3&&workSource===2&&byRow.get(dataset+'/2').second===3")
    assert not errors,errors
    browser.close()
