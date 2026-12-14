"""WX1 privacy, ordering, preview and compatibility."""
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
    def read(data):
        text=data if isinstance(data,str) else '\r\n'.join(json.dumps(x,ensure_ascii=False) for x in data)
        p.get_by_label('选择微信记忆文件').set_input_files(dict(name='sample.jsonl',mimeType='application/json',buffer=text.encode()))
    before=p.evaluate('JSON.stringify(rows)')
    query('wx1')
    out=p.locator('#toolBody')
    for bad in [[item,item],[item,row(2,sender_id='p2')],[row(1,time='2020-02-31T12:01:10')],json.dumps(item).replace('{"schema"', '{"schema":"wx1","schema"')]:
        read(bad)
        p.wait_for_selector('#toolBody:has-text("整批未导入")')
        assert '示例' not in out.inner_text()
    data=[row(1,text='稍后,"确认"\n时间'),row(2,time='2023-08-01T10:20:02',text='先到',direction='self',sender_id='self'),
          row(3,chat_id='g1',chat_type='group',text='群内测试'),row(4,text='',kind='voice'),
          row(5,sender_id='unknown',direction='unknown',text='未知测试'),row(6,text='验证码测试')]
    read(data)
    p.wait_for_selector('#toolBody:has-text("可回看 2 条")')
    t=out.inner_text()
    assert t.index('先到')<t.index('稍后,') and '10:20:02' in t
    assert all(x not in t for x in ('群内测试','未知测试','验证码测试'))
    p.get_by_label('筛选会话代号或原话').fill('先到')
    assert '稍后,' not in out.inner_text()
    p.get_by_label('筛选会话代号或原话').fill('')
    click('用匹配记录预览导入')
    p.wait_for_selector('#toolBody:has-text("新增 2 条")')
    assert before==p.evaluate('JSON.stringify(rows)')
    click('确认批量导入')
    assert p.evaluate('contacts.size===1&&rows.length===2&&rows.some(r=>r.who==="对方"&&r.msg.includes("确认"))')
    assert not errors,errors
    b.close()
