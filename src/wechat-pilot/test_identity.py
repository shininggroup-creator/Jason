"""Identity checks in contact selection, transfer and batch review."""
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
    def check(name,channel):
        card=p.locator('.identity')
        assert card.locator('strong').inner_text()==name
        pic=card.locator('.face[data-photo]')
        assert pic.evaluate('(c,i)=>c.getContext("2d").getImageData(48,48,1,1).data[i]',channel)>110
        click('放大头像')
        assert pic.evaluate('c=>c.clientWidth')==112
        assert p.evaluate("document.querySelector('#tool').scrollWidth<=document.querySelector('#tool').clientWidth")
        click('缩小头像')
    def pick(label,name):
        p.get_by_label(label,exact=True).fill('客户')
        assert p.locator('.identityChoice').count()==2
        p.locator('.identityChoice').filter(has_text=name).click()
    pick('微信联系人代号','客户甲')
    check('客户甲',0)
    p.get_by_label('微信文字',exact=True).fill('交期确认')
    click('预览微信消息')
    check('客户甲',0)
    p.get_by_label('微信联系人代号',exact=True).fill('客户乙')
    check('客户乙',1)
    assert not p.get_by_role('button',name='确认导入这条消息').count()
    click('微信多条交接')
    pick('选择联系人代号','客户乙')
    check('客户乙',1)
    p.get_by_label('选择联系人代号',exact=True).fill('客户甲')
    check('客户甲',0)
    click('关闭')
    click('粘贴对话')
    p.fill('#conversation','客户乙：明天安排')
    p.click('#previewText')
    p.wait_for_selector('#sampleRows .identity .face[data-photo]')
    assert p.locator('#sampleRows .identity strong').inner_text()=='客户乙'
    assert not errors,errors
    b.close()
