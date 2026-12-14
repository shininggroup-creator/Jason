"""Collect three records separately without mixing versions or losing current records."""
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':375,'height':812})
    p.set_default_timeout(5000)
    url='https://pilot.test/'
    errors=[]
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    import json
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    p.set_viewport_size({'width':320,'height':800})
    p.evaluate('compareDevices()')
    version=p.evaluate('deviceVersion')
    def file(name,**data):
        return dict(name=name+'-'+version+'.json',mimeType='application/json',buffer=json.dumps(dict(data,version=version)).encode())
    def device(name,source,n):
        return file('Secretary-'+name,device=name,source=source,manual=['通过']*n,automatic=['通过']*5)
    win=device('Windows','本机服务',4)
    phone=device('iPhone','网页',5)
    def result(**fields):
        return file('Transfer-check',**dict(dict(encryptedRoundtrip=True,hardwareVerified=False,wechatVerified=False),**fields))
    picker=p.get_by_label('选择验收记录')
    extra=p.get_by_label('补充缺少的记录')
    def wait(expected):
        p.wait_for_selector('#devicePair:has-text("'+expected+'")')
    picker.set_input_files(win)
    wait('记录 1/3')
    extra.set_input_files([phone,result(wechatVerified=True)])
    wait('本次未加入')
    assert '记录 1/3' in p.inner_text('#devicePair')
    extra.set_input_files(phone)
    wait('记录 2/3')
    extra.set_input_files(win)
    wait('保留原记录')
    assert '记录 2/3' in p.inner_text('#devicePair')
    extra.set_input_files(result())
    wait('记录 3/3')
    assert not extra.count() and p.evaluate('tool.scrollWidth<=tool.clientWidth')
    with p.expect_download() as dl:click('下载验收摘要')
    assert '记录 3/3' in dl.value.path().read_text()
    click('回看旧版记录')
    def old(f,v):
        return dict(f,name=f['name'].replace(version,v),buffer=f['buffer'].replace(version.encode(),v.encode()))
    picker.set_input_files(old(phone,'V0.180'))
    wait('记录 1/3')
    extra.set_input_files(old(win,'V0.181'))
    wait('保留原记录')
    extra.set_input_files(old(win,'V0.180'))
    wait('记录 2/3')
    click('返回本版验收')
    assert not extra.count() and not p.inner_text('#devicePair')
    picker.set_input_files(result())
    wait('记录 1/3')
    extra.set_input_files([phone,win])
    wait('记录 3/3')
    assert not errors,errors
    b.close()
