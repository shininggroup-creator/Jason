"""Three-record evidence comparison, strict claim validation and safe summary export."""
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
    load([win,phone],'缺少往返记录')
    load([win,phone,result()],'记录 3/3')
    assert '仍需实际核对微信接入' in p.inner_text('#devicePair')
    assert p.evaluate('tool.scrollWidth<=tool.clientWidth')
    with p.expect_download() as dl:click('下载验收摘要')
    text=dl.value.path().read_bytes().decode()
    assert '记录 3/3' in text and '未签名' in text and 'pilot.test' not in text
    for bad in [result(wechatVerified=True),result(hardwareVerified=True),result(extra='private'),result(encryptedRoundtrip=False)]:
        load([win,bad],'格式、版本')
        assert not p.get_by_text('下载验收摘要').count()
        assert 'private' not in p.inner_text('#devicePair')
    load([result(),result()],'往返结果重复')
    assert not errors,errors
    b.close()
