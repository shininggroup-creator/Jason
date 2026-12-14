"""Check single-profile image paste and drop without clipboard access."""
import base64, secrets
import json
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
    assert p.locator('#list .person .face').count()==2
    click('客户甲')
    click('设置头像')
    assert p.evaluate("document.activeElement.matches('.photoPaste')")
    def insert(colors,mode='paste'):
        images=[base64.b64encode(photo('sample',c)['buffer']).decode() if c else 'AAAA' for c in colors]
        assert p.evaluate("""([images,mode])=>{
            let d=new DataTransfer(),el=document.querySelector('.photoPaste');
            for(let raw of images)d.items.add(new File([Uint8Array.from(atob(raw),c=>c.charCodeAt(0))],'sample.png',{type:'image/png'}));
            if(!images.length)d.setData('text/plain','ignore-pasted-text');
            const opts={bubbles:true,cancelable:true,clipboardData:d,dataTransfer:d};
            return !el.dispatchEvent(mode==='paste'?new ClipboardEvent(mode,opts):new DragEvent(mode,opts))
        }""",[images,mode])
    insert([])
    assert 'ignore-pasted-text' not in p.locator('body').inner_text()
    insert(['red','blue'])
    assert not p.locator('.photoRow').count()
    insert(['red'])
    p.wait_for_selector('.photoCrop canvas')
    def pixel():
        return p.locator('.photoRow canvas').evaluate("c=>Array.from(c.getContext('2d').getImageData(56,56,1,1).data)")
    assert pixel()[0]>240 and not p.evaluate("!!profile('客户甲').photo")
    insert([None])
    p.wait_for_selector('#tool :text("图片无法读取")')
    assert pixel()[0]>240
    insert(['blue'],'drop')
    p.wait_for_function("()=>document.querySelector('.photoRow canvas')?.getContext('2d').getImageData(56,56,1,1).data[2]>240")
    click('确认设置头像')
    p.wait_for_selector('#profile canvas[data-photo]')
    assert not p.evaluate("!!profile('客户乙').photo")
    click('更换头像')
    insert(['red'])
    p.evaluate('pauseScreen()')
    insert(['blue'])
    p.wait_for_timeout(150)
    assert not p.locator('.photoCrop,.photoRow').count()
    assert not errors,errors
    b.close()
