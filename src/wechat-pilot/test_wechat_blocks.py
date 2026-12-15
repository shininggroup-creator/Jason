"""Multiline deidentified conversation blocks, explicit choice and validation."""
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':800})
    p.set_default_timeout(4000)
    url='https://pilot.test/'
    errors=[]
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('dialog',lambda d:d.accept())
    p.add_init_script("""Object.defineProperty(navigator,'clipboard',{value:{readText(){throw Error('unexpected read')}}})""")
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    p.click('#paste')
    p.check('#blockMode')
    def preview(data):
        p.fill('#conversation',data)
        p.click('#previewText')
    sample='客户甲 2026-1-2 9:05:13\n请核对\n规格：纸盒\n\n我 2026/1/2 09:06：\n明天确认'
    for x in ['客户乙 2026-1-2 09:07\n第三人','我 2026-2-30 09:07\n日期','我 2026-1-2 09:07:62\n秒数','我 09:07\n缺日期','我 2026-1-2 09:09\n付款通知','我 2026-1-2 09:10\n']:
        preview(sample+'\n'+x)
        assert p.is_disabled('#acceptText'),x
    preview(sample)
    assert '新增 2 条' in p.inner_text('#notice'),p.inner_text('#notice')
    p.uncheck('#blockMode')
    assert p.is_disabled('#acceptText')
    p.check('#blockMode')
    p.click('#previewText')
    p.click('#acceptText')
    assert p.evaluate('snapshotData().data')==[['2026-01-02 09:05','客户甲','对方','请核对\n规格：纸盒'],['2026-01-02 09:06','客户甲','我','明天确认']]
    p.click('#paste')
    assert not p.is_checked('#blockMode')
    p.check('#blockMode')
    preview(sample)
    assert '跳过 2 条' in p.inner_text('#notice') and p.is_disabled('#acceptText')
    p.click('#cancelText')
    p.click('#wechatCapture')
    large='\n'.join('客户乙 2026-02-02 08:0'+str(i)+'\n核对第'+str(i)+'项' for i in range(7))
    p.get_by_label('微信文字',exact=True).fill(large)
    p.get_by_role('button',name='粘贴多行微信',exact=True).click()
    assert p.input_value('#conversation')==large and p.is_checked('#blockMode')
    assert p.locator('#sampleRows p').count()==5
    p.get_by_role('button',name='继续核对消息',exact=True).click()
    assert p.locator('#sampleRows p').count()==7
    assert p.evaluate("rows.length===2 && document.querySelector('#intake').scrollWidth<=document.querySelector('#intake').clientWidth")
    p.set_input_files('#intakeFile',dict(name='sample.txt',mimeType='text/plain',buffer='客户乙 2026-02-02 08:08\r\n补充规格'.encode('utf-16')))
    p.wait_for_selector('#notice:has-text("新增 8 条")')
    assert not errors,errors
    b.close()
