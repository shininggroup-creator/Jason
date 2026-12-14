"""Verify user-enabled offline navigation and decrypt an encrypted plan with the server unreachable."""
from http.server import ThreadingHTTPServer
import threading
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
    pc.close()
    ctx=browser.new_context(viewport={'width':320,'height':800},is_mobile=True)
    ctx.set_default_timeout(5500)
    errors=[]
    ctx.on('page',lambda page:page.on('pageerror',lambda e:errors.append(str(e))))
    ctx.add_init_script("indexedDB.open=()=>{throw Error('Unexpected DB access')}")
    reader=ctx.new_page()
    reader.goto(url)
    assert not reader.evaluate('navigator.serviceWorker.getRegistrations().then(a=>a.length)')
    reader.click('#cacheReader')
    reader.wait_for_selector('#readerStatus:has-text("已校验")')
    assert reader.evaluate('navigator.serviceWorker.getRegistrations().then(a=>a.map(x=>x.scope))')==[url]
    reader.close()
    ctx.set_offline(True)
    p=ctx.new_page()
    assert p.goto(url).from_service_worker
    p.wait_for_selector('#readerStatus:has-text("已校验")')
    p.click('#readPocket')
    p.get_by_label('简报文件',exact=True).set_input_files(dict(name='Pocket.jwb',mimeType='application/octet-stream',buffer=packet))
    p.get_by_label('接收交接口令',exact=True).fill(key)
    p.get_by_role('button',name='解密查看简报').click()
    p.wait_for_selector('#toolBody:has-text("核实库存")')
    p.locator('#toolBody input[type=checkbox]').check()
    assert p.evaluate("tool.scrollWidth<=tool.clientWidth")
    assert p.evaluate("""async()=>{const names=await caches.keys(),c=await caches.open(names[0]),keys=await c.keys();
     return names.length===1&&keys.length===1&&keys[0].url===location.href&&!(await (await c.match(keys[0])).text()).includes('核实库存')}""")
    p.get_by_text('导出核对回执',exact=True).click()
    for label in ['导出交接口令','重复交接口令']:
        p.get_by_label(label,exact=True).fill(key)
    with p.expect_download() as saved:p.get_by_role('button',name='下载加密回执').click()
    receipt=saved.value.path().read_bytes()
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
    p.evaluate("async()=>{const c=await caches.open('jason-pocket-reader-v1');await c.put(location.href,new Response('invalid'))}")
    assert not p.evaluate('''async()=>{
      const c=new MessageChannel(),r=await navigator.serviceWorker.ready;
      return new Promise(resolve=>{c.port1.onmessage=e=>resolve(e.data);r.active.postMessage('check',[c.port2])})
    }''')
    assert not errors,errors
    browser.close()
    server.shutdown()
