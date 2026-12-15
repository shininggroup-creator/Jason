"""Verify user-enabled offline navigation and decrypt an encrypted plan with the server unreachable."""
from http.server import ThreadingHTTPServer
import threading
import hashlib
import json
from playwright.sync_api import Error as PlaywrightError
import secrets
import shutil
from playwright.sync_api import sync_playwright
import serve

with ThreadingHTTPServer(('127.0.0.1',0),serve.Viewer) as server, sync_playwright() as pw:
    threading.Thread(target=server.serve_forever,daemon=True).start()
    base='http://127.0.0.1:%d/'%server.server_port
    url=base+'mobile/'
    browser=pw.chromium.launch(executable_path=shutil.which('chromium'))
    pc=browser.new_page()
    pc.set_default_timeout(5000)
    pc.goto(base+'#jason/pocket')
    pc.wait_for_selector('#toolTitle:text("随身简报")')
    pc.evaluate("""workItems=[{subject:'核实库存',scope:'工作',owner:'我',source:null,stage:'待处理',startAt:'2026-04-02T09:00'}]""")
    pc.get_by_label('简报日期').fill('2026-04-02')
    pc.locator('#toolBody input[type=checkbox]').check()
    pc.get_by_text('加密随身简报',exact=True).click()
    key=secrets.token_hex(16)
    for label in ['导出交接口令','重复交接口令']:
        pc.get_by_label(label,exact=True).fill(key)
    with pc.expect_download() as d:pc.get_by_role('button',name='下载加密简报').click()
    packet=d.value.path().read_bytes()
    assert pc.get_by_text('离线简报 · 出发前设置').get_attribute('href')=='/mobile/'
    assert not pc.evaluate('navigator.serviceWorker.getRegistrations().then(a=>a.length)')
    pc.click('#toolClose')
    pc.evaluate('pocketTrialStart()')
    for label in ['导出交接口令','重复交接口令']:
        pc.get_by_label(label,exact=True).fill(key)
    with pc.expect_download() as d:pc.get_by_role('button',name='下载加密简报').click()
    trial=d.value.path().read_bytes()
    version=pc.evaluate('deviceVersion')
    def report(page,verified,opened,tested=False,receipt=False):
        if not page.locator('#readerCheck').evaluate('x=>x.open'):page.click('#readerCheck summary')
        with page.expect_download() as saved:page.click('#saveReaderCheck')
        name=saved.value.suggested_filename
        data=saved.value.path().read_bytes()
        r=json.loads(data)
        assert name=='Reader-check-'+version+'.json'
        assert r==dict(format='reader-check/1',version=version,cacheVerified=verified,cacheOpened=opened,
                       trialOpened=tested,receiptRequested=receipt,hardwareVerified=False,wechatVerified=False)
        assert key.encode() not in data and not page.evaluate('localStorage.length')
        return dict(name=name,mimeType='application/json',buffer=data)
    ctx=browser.new_context(viewport={'width':320,'height':800},is_mobile=True)
    ctx.set_default_timeout(5500)
    errors=[]
    ctx.on('page',lambda page:page.on('pageerror',lambda e:errors.append(str(e))))
    ctx.add_init_script("indexedDB.open=()=>{throw Error('Unexpected DB access')}")
    reader=ctx.new_page()
    clean=hashlib.sha256(reader.goto(url).body()).hexdigest()
    assert not reader.evaluate('navigator.serviceWorker.getRegistrations().then(a=>a.length)')
    reader.wait_for_selector('#readerStatus:has-text("尚未启用")')
    assert reader.evaluate("document.documentElement.scrollWidth<=innerWidth")
    reader.click('#readerPractice')
    reader.get_by_text('查看示例回执',exact=True).click()
    reader.get_by_text('合并并继续核对',exact=True).click()
    reader.get_by_text('撤销本次合并',exact=True).click()
    reader.click('#toolClose')
    report(reader,False,False)
    assert not reader.evaluate('caches.keys().then(a=>a.length)')
    reader.click('#cacheReader')
    reader.wait_for_selector('#readerStatus:has-text("已校验")')
    assert reader.evaluate('navigator.serviceWorker.getRegistrations().then(a=>a.map(x=>x.scope))')==[url]
    report(reader,True,False)
    reader.reload()
    reader.wait_for_selector('#readerStatus:has-text("本次未从缓存打开")')
    assert not reader.evaluate('document.documentElement.dataset.offlineCopy')
    reader.close()
    ctx.set_offline(True)
    p=ctx.new_page()
    assert p.goto(url).from_service_worker
    p.wait_for_selector('#readerStatus:has-text("已校验")')
    assert p.evaluate('document.documentElement.dataset.offlineCopy')=='yes'
    p.wait_for_selector('#readerStatus:has-text("本次从缓存打开")')
    p.click('#readPocket')
    p.get_by_label('简报文件',exact=True).set_input_files(dict(name='Pocket.jwb',mimeType='application/octet-stream',buffer=packet))
    p.get_by_label('接收交接口令',exact=True).fill(key)
    p.get_by_role('button',name='解密查看简报').click()
    p.wait_for_selector('#toolBody:has-text("核实库存")')
    p.locator('#toolBody input[type=checkbox]').check()
    assert p.evaluate("tool.scrollWidth<=tool.clientWidth")
    # A stock query may also occur in the shipped UI. Verify the bytes of
    # the entire empty page instead of scanning for one common phrase.
    cached=p.evaluate("""async()=>{
     const names=await caches.keys();
     if(names.length!==1)return null;
     const c=await caches.open(names[0]),keys=await c.keys();
     if(keys.length!==1||keys[0].url!==location.href)return null;
     const data=await (await c.match(keys[0])).arrayBuffer();
     const hash=await crypto.subtle.digest("SHA-256",data);
     return Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,'0')).join('');
    }""")
    assert cached==clean
    p.get_by_text('导出核对回执',exact=True).click()
    for label in ['导出交接口令','重复交接口令']:
        p.get_by_label(label,exact=True).fill(key)
    with p.expect_download() as saved:p.get_by_role('button',name='下载加密回执').click()
    receipt=saved.value.path().read_bytes()
    p.click('#toolClose')
    report(p,True,True)
    p.close()
    p=ctx.new_page()
    assert p.goto(url).from_service_worker
    p.click('#readPocket')
    for label,raw,action in [('简报文件',packet,'解密查看简报'),('核对回执文件',receipt,'校验核对回执')]:
        if raw==receipt:p.get_by_text('读取核对回执',exact=True).click()
        p.get_by_label(label,exact=True).set_input_files(dict(name='item',mimeType='application/octet-stream',buffer=raw))
        p.get_by_label('接收交接口令',exact=True).fill(key)
        p.get_by_role('button',name=action).click()
    p.get_by_role('button',name='合并并继续核对').click()
    assert p.locator('#toolBody input[type=checkbox]').is_checked()
    assert '全部核对完毕' in p.inner_text('#toolBody')
    p.click('#toolClose')
    p.wait_for_selector('#toolBody:empty',state='attached')
    p.click('#readPocket')
    p.get_by_label('简报文件',exact=True).set_input_files(dict(name='trial.jwb',mimeType='application/octet-stream',buffer=trial))
    p.get_by_label('接收交接口令',exact=True).fill(key)
    p.get_by_role('button',name='解密查看简报').click()
    p.locator('#toolBody input[type=checkbox]').first.check()
    for label in ['导出交接口令','重复交接口令']:
        p.get_by_label(label,exact=True).fill(key)
    with p.expect_download() as saved:p.get_by_role('button',name='下载加密回执').click()
    sealed=saved.value.path().read_bytes()
    p.click('#toolClose')
    data=report(p,True,True,True,True)
    pc.get_by_role('button',name='核对本轮手机回执').click()
    for message in ['首次合并已补入','重复补入 0 项']:
        pc.get_by_label('核对回执文件',exact=True).set_input_files(dict(name='item.jwr',mimeType='application/octet-stream',buffer=sealed))
        pc.get_by_label('接收交接口令',exact=True).fill(key)
        pc.get_by_role('button',name='校验核对回执').click()
        pc.get_by_text('合并并继续核对',exact=True).click()
        pc.wait_for_selector('#toolBody:has-text("'+message+'")')
    pc.click('#toolClose')
    pc.evaluate('compareDevices()')
    picker=pc.get_by_label('选择验收记录')
    def wait(text):pc.wait_for_selector('#devicePair:has-text("'+text+'")')
    picker.set_input_files(data)
    wait('记录 0/3')
    wait('本次从缓存打开')
    wait('已请求下载第一项测试回执')
    with pc.expect_download() as d:pc.get_by_text('下载验收摘要',exact=True).click()
    summary=d.value.path().read_text()
    assert '已解密测试简报' in summary and '未签名' in summary and '记录 0/3' in summary
    pc.get_by_label('补充缺少的记录').set_input_files(data)
    wait('保留原记录')
    for change in [dict(hardwareVerified=True),dict(wechatVerified=True),dict(trialOpened=False),
                   dict(cacheOpened=1),dict(version='V0.341'),dict(extra='invalid-entry')]:
        picker.set_input_files(dict(data,buffer=json.dumps(dict(json.loads(data['buffer']),**change)).encode()))
        wait('格式、版本')
        assert 'invalid-entry' not in pc.inner_text('#devicePair')
    picker.set_input_files(dict(data,buffer=b'{"cacheOpened":true,'+data['buffer'][1:]))
    wait('格式、版本')
    def attachment(name,**obj):
        return dict(name=name+'-'+version+'.json',mimeType='application/json',buffer=json.dumps(dict(obj,version=version)).encode())
    files=[attachment('Secretary-'+device,device=device,source=source,manual=['通过']*n,automatic=['通过']*5)
           for device,source,n in [('Windows','本机服务',4),('iPhone','网页',5)]]
    files.extend([attachment('Transfer-check',encryptedRoundtrip=True,hardwareVerified=False,wechatVerified=False),
                  attachment('Pocket-check',format='pocket-trial/1',synthetic=True,items=2,firstAdded=1,repeatedAdded=0,hardwareVerified=False,wechatVerified=False)])
    picker.set_input_files(files)
    wait('记录 3/3')
    pc.get_by_label('补充阅读页记录').set_input_files(data)
    wait('本次从缓存打开')
    picker.set_input_files([*files,data])
    wait('记录 3/3')
    wait('本次从缓存打开')
    p.evaluate("async()=>{const c=await caches.open('jason-pocket-reader-v1');await c.put(location.href,new Response('invalid'))}")
    assert not p.evaluate('''async()=>{
      const c=new MessageChannel(),r=await navigator.serviceWorker.ready;
      return new Promise(resolve=>{c.port1.onmessage=e=>resolve(e.data);r.active.postMessage('check',[c.port2])})
    }''')
    report(p,False,True,True,True)
    failure=ctx.new_page()
    try:failure.goto(url)
    except PlaywrightError as exc:assert "ERR_FAILED" in str(exc) or "ERR_INTERNET_DISCONNECTED" in str(exc)
    else:raise AssertionError('Invalid cache served')
    failure.close()
    ctx.set_offline(False)
    p.reload()
    p.wait_for_selector('#readerStatus:has-text("缓存缺失")')
    p.click('#cacheReader')
    p.wait_for_selector('#readerStatus:has-text("缓存已校验")')
    report(p,True,False)
    assert not errors,errors
    browser.close()
    server.shutdown()
