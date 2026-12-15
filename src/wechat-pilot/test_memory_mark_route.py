"""New and legacy encrypted marks route safely across the receive dialog."""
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
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    def query(t):
        p.fill('section input',t)
        p.press('section input','Enter')
    root=Path(__file__).resolve().parent
    item=json.loads(next(x for x in (root/'docs/03-memory.md').read_text(encoding='utf8').splitlines() if x.startswith('    {')))
    def row(i,**kw):
        return dict(item,seq=i,msg_id='m'+str(i),**kw)
    query('我答应了谁')
    out=p.locator('#toolBody')
    def run(*parts):
        p.get_by_label('选择多份记忆文件').set_input_files([dict(name=str(i)+'.jsonl',mimeType='application/json',buffer='\n'.join(map(json.dumps,part)).encode()) for i,part in enumerate(parts)])
        click('开始跨批查询')
        p.wait_for_selector('#toolBody:has-text("可查私聊"),#toolBody:has-text("冲突")')
    def line(i,msg,day,**kw):
        return row(i,text=msg,time=f'2024-03-{day:02d}T08:00:00',direction='self',sender_id='self',**kw)
    import secrets
    secret=secrets.token_urlsafe(24)
    one=[line(1,'订单A1 我明天发报价',1)]
    two=[line(2,'订单B2 我明天发报价',2)]
    run(one,two)
    p.get_by_label('标记这条承诺').first.select_option('keep')
    out.get_by_text('报价 · 需跟进',exact=True).wait_for()
    out.get_by_text('保存或恢复承诺标记',exact=True).click()
    phrase=p.get_by_label('承诺标记口令')
    phrase.fill(secret)
    p.get_by_label('重复标记口令').fill(secret)
    with p.expect_download() as dl:
        click('下载加密标记')
    blob=dl.value.path().read_bytes()
    assert blob[:4]==b'JMK1' and len(blob)==82 and not phrase.input_value()
    assert dl.value.suggested_filename=='WX1-review.jmk'
    old=bytes(p.evaluate("""async ([raw,pass])=>{
     const data=Uint8Array.from(raw);
     const plain=await crypto.subtle.decrypt({name:'AES-GCM',iv:data.slice(20,32),additionalData:data.slice(0,4)},await derive(pass,data.slice(4,20)),data.slice(32));
     const tag=encoder.encode('JWM1'),salt=crypto.getRandomValues(new Uint8Array(16)),iv=crypto.getRandomValues(new Uint8Array(12));
     const cipher=await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:tag},await derive(pass,salt),plain);
     return Array.from(new Uint8Array(await new Blob([tag,salt,iv,cipher]).arrayBuffer()))
    }""",[list(blob),secret]))
    for name,data in [('wrong-name.bin',blob),('WX1-review (1).jwm',old)]:
        p.locator('#toolClose').click()
        click('接收交接文件')
        p.get_by_label('选择交接文件',exact=True).set_input_files(dict(name=name,mimeType='application/octet-stream',buffer=data))
        out.get_by_text('恢复我的承诺标记',exact=True).wait_for()
        assert name not in out.inner_text() and '订单A1' not in out.inner_text()
        assert out.get_by_text('按单条消息打开',exact=True).count()==int(data==old)
        click('恢复我的承诺标记')
        assert p.get_by_label('帮助方向').input_value()=='mine'
        run(two,one)
        out.get_by_text('已带入标记文件，请输入口令核实批次。',exact=True).wait_for()
        phrase.fill(secret)
        click('校验并恢复标记')
        out.get_by_text('报价 · 需跟进',exact=True).wait_for()
        assert '订单A1' in out.locator('article').first.inner_text()
    assert not errors,errors
    b.close()
