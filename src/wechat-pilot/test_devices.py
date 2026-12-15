"""Browser-only evidence and self-reported checks must remain distinct."""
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
    def inspect():
        p.goto(url)
        p.wait_for_selector('#status:not(:empty)')
        p.click('#deviceCheck')
        p.wait_for_selector('#toolBody button:has-text("下载自检报告"):enabled')
        return p.inner_text('#deviceReport')
    import json
    inspect()
    p.set_viewport_size(dict(width=320,height=850))
    p.get_by_text('记录实机验收',exact=True).click()
    save=p.get_by_role('button',name='下载本端验收记录')
    assert save.is_disabled()
    def platform(name):
        p.get_by_label('实测设备').select_option(name)
    def download():
        with p.expect_download() as dl:save.click()
        data=dl.value.path().read_bytes()
        assert not any(s in data.decode() for s in ['林岚','pilot.test','Mozilla','/workspace','http:'])
        return dict(name=dl.value.suggested_filename,mimeType='application/json',buffer=data)
    platform('Windows')
    p.get_by_label('再次启动时未打开重复页面').select_option('未通过')
    win=download()
    result=json.loads(win['buffer'])
    assert result['manual']==['待测','未通过','待测','待测']
    assert result['automatic'][2]=='待测' and result['automatic'][4]=='待测'
    platform('iPhone')
    assert p.get_by_label('Safari 能操作简报').input_value()=='待测'
    p.get_by_label('Safari 能操作简报').select_option('通过')
    assert p.evaluate('document.querySelector("#tool").scrollWidth<=document.querySelector("#tool").clientWidth')
    phone=download()
    assert json.loads(phone['buffer'])['manual']==['通过']+['待测']*4
    click('双端验收')
    picker=p.get_by_label('选择验收记录')
    out=p.locator('#devicePair')
    def load(files,expected):
        picker.set_input_files(files)
        p.wait_for_selector('#devicePair:has-text("'+expected+'")')
    load([phone],'Windows · 缺少记录')
    load([phone,win],'未通过 · 再次启动时未打开重复页面')
    for part in ['手动通过 1/5','手动通过 0/4','待测 · Siri','不能证明真机身份','本机服务页面另测']:
        assert part in out.inner_text(),out.inner_text()
    for override in [dict(version='V0.01'),dict(note='hidden'),dict(device='other'),dict(automatic=['通过']),dict(manual=['hidden']*4)]:
        load([phone,dict(win,buffer=json.dumps(dict(result,**override)).encode())],'格式、版本')
        assert 'hidden' not in out.text_content() and '手动通过' not in out.text_content()
    load([win,win],'同一设备重复')
    load([dict(phone,buffer=b'a'*4097)],'4 KiB')
    load([dict(phone,name='sample.json')],'4 KiB')
    assert not errors,errors
    print('PASS separate automatic and declared results, device switching, partial and invalid pairs, privacy')
    b.close()
