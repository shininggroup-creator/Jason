"""Redacted WX1 failure locations, including the first conflicting record."""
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
    query('跨批查记忆')
    out=p.locator('#toolBody')
    select=p.get_by_label('选择多份记忆文件')
    def sample(name,rows):
        return dict(name=name,mimeType='application/json',buffer='\r\n'.join(json.dumps(x) if isinstance(x,dict) else x for x in rows).encode())
    initial=sample('wx1-0002.jsonl',[row(1,chat_id='different'),row(2,text='隐藏内容',sender_id='hiddenPeer'),row(3,sender_id='hiddenPeer')])
    for change,label,prior in [
        (dict(msg_id='m2'),'消息编号重复',True),
        (dict(seq=2),'同一来源内序号重复',True),
        (dict(chat_type='group'),'同一会话类型不同',True),
        (dict(sender_id='newPeer'),'同一私聊出现不同对方代号',True),
        (dict(tz='invalidZone'),'时区格式无效',False),
        (dict(time='2024-02-30T00:00:00'),'日期无效',False),
        (dict(direction='self'),'方向或发言方不一致',False),
        (dict(kind='voice'),'消息类型与文字字段不符',False),
        (None,'JSON 格式',False)]:
        bad=dict(row(4),**change) if change else '{not-json-personal'
        select.set_input_files([initial,sample('privateName.jsonl',[row(5,chat_id='another'),bad])])
        click('只核对全部文件数量')
        out.get_by_text(label,exact=False).first.wait_for()
        text=out.inner_text()
        assert '第 2 份第 2 行' in text and '全部结果已隔离' in text
        assert ('首次出现于第 1 份第 2 行（编号 0002）' in text)==prior,text
        assert all(s not in text for s in ['隐藏内容','hiddenPeer','newPeer','invalidZone','privateName','not-json-personal','示例','下载数量回执'])
    assert not errors,errors
    b.close()
