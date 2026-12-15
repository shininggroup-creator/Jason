"""Prioritized unanswered work with exclusions and count-only dictation."""
import json
from datetime import datetime
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':860},timezone_id='Australia/Brisbane')
    p.set_default_timeout(3500)
    url='https://pilot.test/'
    errors=[]
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('dialog',lambda d:d.accept())
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(title):
        p.get_by_role('button',name=title,exact=True).click()
    p.clock.set_fixed_time(datetime.fromisoformat('2027-01-08T12:00:00+10:00'))
    def query(q):
        p.fill('section input',q)
        p.press('section input','Enter')
    data=[
        ['2027-01-01 08:30','普通店','对方','订单 A1 还有现货吗？'],
        ['2027-01-01 08:31','普通店','对方','订单 B1 运费多少？'],
        ['2027-01-01 09:30','慢店','对方','不着急，能否尽快确认价格？'],
        ['2027-01-08 08:30','当天店','对方','今天能发货吗？'],
        ['2027-01-08 08:31','急店','对方','加急，能否安排发货？'],
        ['2027-01-08 09:30','追问店','对方','怎么还没回复？'],
        ['2027-01-08 10:30','售后店','对方','这批货有破损，怎么处理？'],
        ['2027-01-08 10:31','暂停店','对方','加急，能否安排发货？'],
        ['2027-01-08 10:32','退订店','对方','加急，可以寄样吗？'],
        ['2027-01-08 10:33','退订店','对方','请勿再联系'],
        ['2027-01-08 10:34','家庭店','对方','加急，能否安排发货？'],
        ['2027-01-08 10:35','敏感店','对方','加急，可以转账吗？'],
        ['2027-01-08 10:36','取消店','对方','订单 A9 加急，能发货吗？'],
        ['2027-01-08 10:37','取消店','对方','订单 A9 取消'],
        ['2027-01-09 10:38','未来店','对方','加急，能否安排发货？']
    ]
    p.evaluate("""d=>{
      initialize(d,false);
      profiles.set('暂停店',{group:'客户',muted:true});
      profiles.set('家庭店',{group:'家人'});
    }""",data)
    query('我先回复谁')
    expected=['售后店','追问店','急店','当天店','普通店','慢店','普通店']
    assert p.evaluate('visible.map(r=>r.name)')==expected,p.evaluate('visible.map(r=>r.name)')
    assert p.locator('#profile .identityChoice').count()==3
    assert '售后问题待核对' in p.inner_text('#profile')
    assert p.evaluate('document.documentElement.scrollWidth<=window.innerWidth')
    click('优先核对 售后店')
    assert p.locator('#list article').count()==1
    click('继续核对 · 追问店')
    assert '追问进展' in p.inner_text('#profile')
    click('返回优先名单')
    click('按人核对 · 6 位')
    assert '售后店' in p.locator('#toolBody .replyDirectory .identityChoice').first.inner_text()
    click('核对 普通店')
    assert p.locator('#list article').count()==2
    click('查看全部待回复')
    assert p.evaluate("visible.some(r=>r.name==='暂停店')")
    p.evaluate('voicePanel()')
    p.fill('#voiceText','我先回复谁')
    click('试查校对文字')
    assert '优先核对 6 位' in p.inner_text('#voiceResults')
    assert '店' not in p.inner_text('#voiceResults')
    assert p.evaluate("quickVoiceResult('我先回复谁').spoken")== '优先核对的工作联系人共6位。'
    click('打开优先名单')
    assert p.evaluate('visible.map(r=>r.name)')==expected
    other=[
        ['2026-12-09 23:50','历史店','对方','投诉，发错货了怎么处理？'],
        ['2027-01-08 07:00','解决店','对方','订单 C1 有破损，怎么处理？'],
        ['2027-01-08 08:00','解决店','对方','订单 C1 已解决'],
        ['2027-01-08 08:10','不同单店','对方','订单 C2 有破损，怎么处理？'],
        ['2027-01-08 08:20','不同单店','对方','订单 C3 已解决'],
        ['2027-01-08 08:30','不同款店','对方','订单 C4 红色还有货吗？'],
        ['2027-01-08 08:40','不同款店','对方','订单 C4 蓝色取消'],
        ['2027-01-08 09:00','撤销店','对方','订单 C5 还有货吗？'],
        ['2027-01-08 09:10','撤销店','对方','不用回复'],
        ['2027-01-08 09:30','英语店','对方','Could you quote this ASAP?'],
        ['2027-01-08 09:35','非急店','对方','No rush, can you quote?']
    ]
    p.evaluate('data=>initialize(data,false)',other)
    query('先回谁')
    assert p.evaluate('visible.map(r=>r.name)')==['不同单店','英语店','不同款店','非急店','历史店'],p.evaluate('visible.map(r=>r.name)')
    click('按人核对 · 5 位')
    assert '已隔至少 30 天' in p.inner_text('#toolBody')
    click('核对 历史店')
    assert '先核实现状' in p.inner_text('#profile')
    p.evaluate('''()=>{
        initialize(Array.from({length:4725},(_,i)=>['2027-01-08 10:30','店铺'+i,'对方',i===4724?'需要加急，可以发货吗？':'能否寄样？']),false);
        select(3,'我先回复谁');
    }''')
    assert p.locator('#profile .identityChoice').count()==3
    assert p.evaluate('visible.length===4725 && visible[0].name==="店铺4724"')
    click('按人核对 · 4725 位')
    assert p.locator('#toolBody .replyDirectory .identityChoice').count()==24
    p.get_by_label('查找待回复联系人').fill('店铺4723')
    click('核对 店铺4723')
    assert p.evaluate('visible.length===1 && visible[0].name==="店铺4723"')
    assert not errors,errors
    b.close()
