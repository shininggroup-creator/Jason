"""History cannot certify a new release."""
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
    def load(files,text):
        picker.set_input_files(files)
        p.wait_for_selector('#devicePair:has-text("'+text+'")')
    load([result()],'记录 1/3')
    current=version
    version='V0.193'
    old=device('Windows','本机服务',4)
    load([old],'格式、版本')
    click('回看旧版记录')
    assert not p.inner_text('#devicePair')
    load([win],'支持范围')
    load([old,phone],'格式、版本')
    load([old,device('iPhone','网页',5),result()],'记录 3/3')
    assert p.evaluate('tool.scrollWidth<=tool.clientWidth')
    with p.expect_download() as dl:click('下载验收摘要')
    assert dl.value.suggested_filename=='Device-history-V0.193.txt'
    assert '历史回看 · V0.193 · 不计入本版验收' in dl.value.path().read_text()
    version='V0.65'
    load([device('Windows','本机服务',4)],'记录 1/3')
    load([result()],'格式、版本')
    for version in ['V0.64','V0.065','V0.99999','V1.123']:
        load([device('iPhone','网页',5)],'支持范围')
    version='V0.123'
    load([result()],'记录 1/3')
    click('返回本版验收')
    assert not p.inner_text('#devicePair')
    load([old],'格式、版本')
    load([win,phone],'记录 2/3')
    assert not errors,errors
    b.close()
