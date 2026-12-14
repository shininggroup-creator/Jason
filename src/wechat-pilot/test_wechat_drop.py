"""Explicit text drops and contact-specific intake."""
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
    def drop(msg, extra=''):
        p.evaluate("""([msg,extra])=>{
          const d=new DataTransfer();
          d.setData('text/plain',msg);
          if(extra==='file')d.items.add(new File(['x'],'test.txt'));
          if(extra==='url')d.setData('text/uri-list','https://example.invalid/');
          const el=document.querySelector('#profile button[title^="点击粘贴"]')||document.querySelector('#wechatCapture');
          if(el.dispatchEvent(new DragEvent('drop',{dataTransfer:d,cancelable:true,bubbles:true})))throw Error('default');
        }""",[msg,extra])
    for msg, extra in [('甲','url'),('乙','file'),('付款通知',''),('长'*4001,'')]:
        drop(msg,extra)
        assert not p.locator('#tool').is_visible()
    drop('需要样品')
    name=p.get_by_label('微信联系人代号',exact=True)
    body=p.get_by_label('微信文字',exact=True)
    assert name.input_value()=='' and body.input_value()=='需要样品'
    name.fill('客户甲')
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    click('预览微信消息')
    click('确认导入这条消息')
    note=p.get_by_label('资源备注',exact=True)
    note.fill('保留')
    drop('新消息')
    assert not p.locator('#tool').is_visible() and note.input_value()=='保留'
    click('更新档案')
    drop('准备发样')
    assert name.input_value()=='客户甲' and body.input_value()=='准备发样'
    assert p.evaluate('rows.length')==1
    assert p.get_by_role('button',name='确认导入这条消息').is_visible()
    p.get_by_label('消息方向',exact=True).select_option('我')
    click('预览微信消息')
    click('确认导入这条消息')
    assert p.evaluate("snapshotData().data[1].slice(1)")==['客户甲','我','准备发样']
    click('为此人追加微信')
    assert name.input_value()=='客户甲' and body.input_value()==''
    assert not errors, errors
    b.close()
