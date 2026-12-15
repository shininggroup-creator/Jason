"""Compare encrypted return receipts to local task state without changing tasks."""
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
     initialize([['2026-01-02 08:15','客户甲','对方','原消息'],['2026-01-02 08:15','家属乙','对方','信息']],false);
     const canvas=document.createElement('canvas');canvas.width=canvas.height=112;
     const ctx=canvas.getContext('2d');ctx.fillStyle='red';ctx.fillRect(0,0,112,112);
     profiles.set('客户甲',{group:'客户',note:'备注不带走',photo:encodePhoto(canvas)});
     profiles.set('家属乙',{group:'家人',note:'',photo:encodePhoto(canvas)});
     const task=(subject,extra={})=>({subject,source:null,party:'客户甲',scope:'工作',stage:'待处理',startAt:'2026-01-03T23:15',note:'备注不带走',...extra});
     workItems=[task('核对交期'),task('另一个项目',{party:'另一位'}),task('亲友',{party:'家属乙'}),task('家庭安排',{scope:'家庭'}),task('付款'),task('聊天关联',{source:0}),task('历史事项',{stage:'已完成'})];
    }""")
    fill(pc,'简报日期','2026-01-03')
    body=pc.locator('#toolBody')
    assert body.locator('input[type=checkbox]').count()==3
    opt=pc.get_by_label('附上头像和代号 · 客户甲')
    assert opt.is_disabled() and '家属乙' not in body.inner_text()
    body.locator('label').filter(has_text='核对交期').locator('input').check()
    body.locator('label').filter(has_text='另一个项目').locator('input').check()
    pc.get_by_text('加密随身简报',exact=True).click()
    key=secrets.token_hex(16)
    def save(p,label):
        fill(p,'导出交接口令',key)
        fill(p,'重复交接口令',key)
        with p.expect_download() as doc:click(p,label)
        return doc.value.path().read_bytes()
    assert save(pc,'下载加密简报').startswith(b'JWB1')
    opt.check()
    item=body.locator('label').filter(has_text='核对交期').locator('input')
    item.uncheck()
    assert not opt.is_checked() and opt.is_disabled()
    item.check()
    opt.check()
    pc.get_by_text('加密随身简报',exact=True).click()
    original=save(pc,'下载加密简报')
    assert original.startswith(b'JWB2') and '客户甲'.encode() not in original
    other=save(pc,'下载加密简报')
    def load(p,raw,reply=False):
        p.get_by_text('读取核对回执' if reply else '读取随身简报',exact=True).click()
        p.get_by_label('核对回执文件' if reply else '简报文件',exact=True).set_input_files(dict(name='test.jwr' if reply else 'test.jwb',mimeType='application/octet-stream',buffer=raw))
        fill(p,'接收交接口令',key)
        click(p,'校验核对回执' if reply else '解密查看简报')
        if not reply:p.wait_for_selector('#toolTitle:text("随身简报 · 只读")')
    click(phone,'关闭')
    click(phone,'接收交接文件')
    phone.get_by_label('选择交接文件').set_input_files(dict(name='Pocket.jwb',mimeType='application/octet-stream',buffer=original))
    fill(phone,'接收交接口令',key)
    click(phone,'解密查看简报')
    badge=phone.locator('.pocketBadge')
    assert badge.locator('canvas[data-photo]').evaluate('c=>c.getContext("2d").getImageData(56,56,1,1).data[0]>240')
    assert badge.count()==1 and '客户甲' in badge.inner_text()
    assert all(v not in phone.inner_text('#toolBody') for v in ['家属乙','备注不带走','原消息'])
    assert phone.evaluate("!contacts.has('客户甲')&&!profiles.has('客户甲')&&tool.scrollWidth<=tool.clientWidth")
    check=phone.locator('#toolBody input[type=checkbox]').first
    zoom=phone.locator('.pocketBadge .inspectFace').first
    zoom.click()
    assert zoom.locator('canvas').bounding_box()['width']==112
    assert phone.evaluate('tool.scrollWidth<=tool.clientWidth')
    zoom.click()
    assert zoom.get_attribute('aria-expanded')=='false'
    assert not check.is_checked()
    check.check()
    phone.get_by_text('导出核对回执',exact=True).click()
    fill(phone,'导出交接口令',key)
    check.uncheck()
    assert not phone.get_by_text('导出核对回执',exact=True).count()
    check.check()
    phone.get_by_text('导出核对回执',exact=True).click()
    reply=save(phone,'下载加密回执')
    assert len(reply)<256 and reply.startswith(b'JWR1') and '核对交期'.encode() not in reply
    load(pc,other)
    load(pc,reply,True)
    pc.wait_for_selector('#toolBody:has-text("无法匹配")')
    click(pc,'关闭')
    pc.evaluate("location.hash='jason/pocket'")
    load(pc,original)
    load(pc,reply,True)
    pc.wait_for_selector('#toolTitle:text("随身简报 · 回执")')
    assert '已核对 1 项 · 未核对 1 项' in body.inner_text()
    assert body.inner_text().index('另一个项目')<body.inner_text().index('核对交期')
    assert body.locator('.pocketBadge').inner_text()=='客户甲'
    assert pc.evaluate("workItems[0].stage==='待处理'")
    click(pc,'对照本机工作')
    labels=body.locator('.pocketComparison')
    assert '未附代号' in labels.first.inner_text()
    assert '代号、标题和时间一致' in labels.last.inner_text()
    def retry(expected):
        before=pc.evaluate('JSON.stringify(workItems)')
        click(pc,'重新对照本机工作')
        assert expected in labels.last.inner_text(),body.inner_text()
        assert before==pc.evaluate('JSON.stringify(workItems)')
    pc.evaluate("workItems[0].startAt='2026-01-05T09:00'")
    retry('可能已改期')
    pc.evaluate("workItems[0].startAt='2026-01-03T23:15';workItems[0].stage='已完成'")
    retry('已结束')
    pc.evaluate("workItems.push({...workItems[0]})")
    retry('多项相似工作')
    pc.evaluate("workItems.pop();workItems[0].party='另一位'")
    retry('未匹配')
    pc.evaluate("workItems[0].party='客户甲';profiles.get('客户甲').photo=null")
    retry('头像有变化')
    assert '备注不带走' not in body.inner_text()
    assert not errors,errors
    browser.close()
