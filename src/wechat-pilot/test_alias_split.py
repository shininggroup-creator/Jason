"""Disambiguate contacts before adding messages, preserving source and photo."""
import base64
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
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    def photo(name,c):
        data=p.evaluate("""c=>{let a=document.createElement('canvas');a.width=180;a.height=240;let x=a.getContext('2d');x.fillStyle=c;x.fillRect(0,0,180,240);return a.toDataURL()}""",c)
        return dict(name=name+'.png',mimeType='image/png',buffer=base64.b64decode(data.split(',')[1]))
    def choose(files):
        p.get_by_label('选择头像',exact=True).set_input_files(files)
    p.evaluate("initialize([['2026-01-03 09:15','客户甲','对方','需要报价'],['2026-01-04 09:15','客户乙','对方','请确认']],false)")
    click('找人')
    click('批量匹配头像')
    choose([photo('客户甲','red'),photo('客户乙','green')])
    click('确认设置头像')
    click('微信单条')
    p.get_by_label('微信联系人代号',exact=True).fill('客户甲')
    p.get_by_label('微信文字',exact=True).fill('不同客户的询价')
    click('预览微信消息')
    click('同名不同人')
    assert p.get_by_label('微信联系人代号',exact=True).input_value()=='客户甲 · 2'
    assert '新联系人' in p.inner_text('#toolBody')
    click('确认导入这条消息')
    assert p.evaluate("contacts.get('客户甲').length===1 && !!profile('客户甲').photo && !profile('客户甲 · 2').photo")
    click('粘贴对话')
    raw='2026-01-03 09:15 客户甲：需要报价'
    p.fill('#conversation',raw)
    p.click('#previewText')
    assert p.is_disabled('#acceptText')
    click('同名不同人')
    assert p.input_value('#newAlias')=='客户甲 · 3' and p.input_value('#conversation')==raw
    assert '新增 1 条' in p.inner_text('#notice')
    for invalid in ['客户甲·２','客户乙','我','', '客户：三']:
        p.fill('#newAlias',invalid)
        assert p.is_disabled('#acceptText')
        p.click('#previewText')
        assert p.is_disabled('#acceptText')
    click('恢复原代号')
    assert p.is_disabled('#acceptText') and not p.is_visible('#newAlias')
    click('同名不同人')
    p.fill('#newAlias','西店')
    p.fill('#conversation',raw.replace('客户甲','客户乙'))
    p.click('#previewText')
    assert '联系人已改变' in p.inner_text('#notice') and p.is_disabled('#acceptText')
    p.fill('#conversation',raw+'\n09:17 我：稍后核实')
    p.click('#previewText')
    assert '西店' in p.inner_text('#notice') and '新增 2 条' in p.inner_text('#notice')
    assert p.evaluate("document.querySelector('#intake').scrollWidth<=document.querySelector('#intake').clientWidth")
    click('确认导入')
    assert p.evaluate("contacts.get('西店').length===2 && !profile('西店').photo && contacts.get('客户甲').length===1 && !!profile('客户甲').photo")
    assert not errors,errors
    b.close()
