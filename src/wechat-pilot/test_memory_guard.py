"""Protect changed and unverified marks when leaving a WX1 query."""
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
    run([line(1,'订单A1 我明天发报价',1)])
    marks=p.get_by_label('标记这条承诺')
    marks.select_option('keep')
    out.get_by_text('报价 · 需跟进',exact=True).wait_for()
    p.evaluate("""()=>{window.savedConfirm=window.confirm; window.prompts=0;
        window.confirm=()=>{window.prompts++;return false}}""")
    click('开始跨批查询')
    click('只核对全部文件数量')
    p.get_by_label('原话关键词').fill('变更')
    assert not p.get_by_label('原话关键词').input_value()
    p.get_by_label('帮助方向').select_option('giving')
    assert p.get_by_label('帮助方向').input_value()=='mine'
    p.get_by_label('用临时编号隐藏全部会话代号').click()
    assert not p.get_by_label('用临时编号隐藏全部会话代号').is_checked()
    picker=p.get_by_label('选择多份记忆文件')
    picker.set_input_files([dict(name='other.jsonl',mimeType='application/json',buffer=b'{}')])
    assert picker.evaluate("el=>el.files[0].name")=='0.jsonl'
    p.keyboard.press('Escape')
    p.locator('#toolClose').click()
    assert marks.input_value()=='keep' and p.evaluate('window.prompts')==8
    assert '1 条标记尚未核实保存' in out.inner_text()
    click('撤销上次标记')
    assert marks.input_value()=='pending' and '尚未核实保存' not in out.inner_text()
    p.locator('#toolClose').click()
    assert not out.is_visible() and p.evaluate('window.prompts')==8
    assert not errors,errors
    b.close()
