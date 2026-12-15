"""Resume and reconcile manual checks without copying device claims."""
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
    picker.set_input_files([phone,result()])
    click('填写本地接入回执')
    fields=p.locator('#toolBody label select')
    fields.nth(1).select_option('通过')
    fields.nth(4).select_option('未通过')
    p.get_by_label('阻塞原因').select_option('无法访问本机')
    def download():
        with p.expect_download() as event:click('下载本地接入回执')
        return event.value.path().read_text()
    text=download()
    assert '记录 2/3' in text
    p.reload()
    p.wait_for_selector('#status:not(:empty)')
    p.evaluate('localReceipt()')
    fields.nth(4).select_option('通过')
    source=p.get_by_label('继续填写同版回执')
    def select(body,expected):
        source.set_input_files(dict(name='WX-LOCAL-001-'+version+' (1).txt',mimeType='text/plain',buffer=body.encode()))
        p.get_by_text(expected,exact=False).first.wait_for()
        assert not source.input_value()
    for bad in [text+'私人内容', text.replace('手动通过 1','手动通过 2'),text.replace(version,'V0.100')]:
        select(bad,'未改动当前结果')
        assert '私人内容' not in p.inner_text('#toolBody')
    select(text,'可补充 1 项 · 冲突 1 项')
    assert fields.nth(1).input_value()=='待测'
    fields.nth(3).select_option('通过')
    assert not p.get_by_text('确认补充待测项').count()
    select(text,'可补充 1 项 · 冲突 1 项')
    click('确认补充待测项')
    assert fields.nth(1).input_value()==fields.nth(4).input_value()=='通过'
    assert p.get_by_label('阻塞原因').input_value()=='无法访问本机'
    assert '待复测' in p.inner_text('#toolBody')
    fields.nth(0).select_option('通过')
    assert '待复测' in p.inner_text('#toolBody')
    fields.nth(4).select_option('待测')
    click('确认本页结果 · 本机保存并重启后仍可查看')
    assert '未附本版双端记录' in download()
    assert p.evaluate('tool.scrollWidth<=tool.clientWidth')
    assert not errors,errors
    b.close()
