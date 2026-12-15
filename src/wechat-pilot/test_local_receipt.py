"""Local-only fixed checklist, no personal content or forged acceptance."""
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
    assert Path(__file__).with_name('docs').joinpath('WX-LOCAL-001.md').is_file()
    trial=file('Pocket-check',format='pocket-trial/1',synthetic=True,items=2,firstAdded=1,repeatedAdded=0,
               hardwareVerified=False,wechatVerified=False)
    picker.set_input_files([win,phone,result(),trial])
    click('填写本地接入回执')
    assert '手动通过 0/7' in p.inner_text('#toolBody')
    assert '记录 3/3' in p.inner_text('#toolBody')
    p.get_by_label('阻塞原因').select_option('无法访问本机')
    def receipt():
        with p.expect_download() as dl:click('下载本地接入回执')
        assert dl.value.suggested_filename=='WX-LOCAL-001-'+version+'.txt'
        return dl.value.path().read_text()
    message=receipt()
    assert '勾选排重 · 虚构事项，首次补入 1 项，重复补入 0 项' in message
    assert '阶段 · 有阻塞' in message and '无法访问本机' in message and '手动通过 0/7' in message
    p.get_by_label('阻塞原因').select_option('暂无已知阻塞')
    p.get_by_label('重复导入未新增重复记录').select_option('未通过')
    assert '下一步 · 复测 重复导入' in receipt()
    for field in p.locator('#toolBody label select').all():field.select_option('通过')
    message=receipt()
    assert '手动通过 7/7' in message and '待复审' in message and 'pilot.test' not in message
    assert p.evaluate('tool.scrollWidth<=tool.clientWidth')
    p.evaluate('compareDevices()')
    click('回看旧版记录')
    picker.set_input_files(dict(win,name=win['name'].replace(version,'V0.199'),buffer=win['buffer'].replace(version.encode(),b'V0.199')))
    p.wait_for_selector('#devicePair:has-text("记录 1/3")')
    assert not p.get_by_text('填写本地接入回执').count()
    p.evaluate("initialize([['2026-01-01 09:00','私有代号','对方','不应出现在回执中']],false);scanReview()")
    click('填写本地接入回执')
    text=receipt()
    assert '未附本版双端记录' in text and '私有代号' not in text and '不应出现在回执中' not in text
    assert not errors,errors
    b.close()
