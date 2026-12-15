"""Batch-bound encrypted review, reordered files, mutations and wrong passphrase."""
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
    def load(data,password):
        p.get_by_label('承诺标记文件').set_input_files(dict(name='review.jmk',mimeType='application/octet-stream',buffer=data))
        phrase.fill(password)
        click('校验并恢复标记')
        p.wait_for_function("""()=>[...document.querySelectorAll('button')].some(b=>b.textContent==='校验并恢复标记'&&!b.disabled)""")
    def prepare():
        out.get_by_text('保存或恢复承诺标记',exact=True).click()
        p.get_by_label('进度操作').select_option('load')
    assert '1 条标记尚未核实保存' in out.inner_text()
    p.get_by_label('进度操作').select_option('load')
    load(blob,secret)
    assert '文件已核实' in out.inner_text() and '尚未核实保存' not in out.inner_text()
    run(two,one)
    prepare()
    for data,key in [(blob,secret+'x'),(blob[:-1]+bytes([blob[-1]^1]),secret)]:
        load(data,key)
        assert '原标记未变' in out.inner_text() and '需跟进 0' in out.inner_text()
    p.evaluate('()=>{window.originalConfirm=window.confirm;window.confirm=()=>false}')
    load(blob,secret)
    assert '已取消' in out.inner_text() and '需跟进 0' in out.inner_text()
    p.evaluate('()=>{window.confirm=window.originalConfirm}')
    load(blob,secret)
    out.get_by_text('报价 · 需跟进',exact=True).wait_for()
    assert '订单A1' in out.locator('article').first.inner_text()
    assert p.get_by_label('标记这条承诺').first.input_value()=='keep'
    run(two,[line(1,'订单A1 我后天发报价',1)])
    prepare()
    load(blob,secret)
    assert '原标记未变' in out.inner_text() and '需跟进 0' in out.inner_text()
    assert not errors,errors
    b.close()
