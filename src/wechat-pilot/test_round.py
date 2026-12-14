"""Encrypted review round trip and rejection checks."""
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':375,'height':820},timezone_id='Australia/Brisbane')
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
    def fill(t,v):
        p.get_by_label(t,exact=True).fill(v)
    query('多AI调度')
    import secrets
    key=secrets.token_hex(16)
    subject='核实交付条件'
    p.get_by_label('评审类型').select_option('客户沟通')
    fill('待评审方案',subject)
    click('生成评审分工')
    ref=p.inner_text('#reviewRef').split()[-1]
    reply=ref+'|千问|支持|已注明发货地|核对时间'
    fill('评审回执',reply+'\n'+reply)
    fill('评审存档口令',key)
    click('加密保存本轮')
    assert '第 2 行未通过' in p.inner_text('#reviewOpinions')
    fill('评审回执',reply)
    with p.expect_download() as d:
        click('加密保存本轮')
    data=d.value.path().read_bytes()
    assert data[:4]==b'JPR1' and subject.encode() not in data and reply.encode() not in data
    assert not p.get_by_label('评审存档口令').input_value()
    p.reload()
    p.wait_for_selector('#status:not(:empty)')
    query('多AI调度')
    fill('待评审方案','暂存方案')
    def attempt(buf,phrase):
        fill('评审存档口令',phrase)
        p.get_by_label('从本机恢复评审').set_input_files(dict(name='test.jpr',mimeType='application/octet-stream',buffer=buf))
        click('恢复评审')
        p.get_by_role('button',name='生成评审分工').evaluate("el=>new Promise(r=>{let t=setInterval(()=>{if(!el.disabled||document.querySelector('#reviewRef')){clearInterval(t);r()}},20)})")
    for buf,phrase in [(data,key[::-1]),(data[:-1]+bytes([data[-1]^1]),key),(bytes(12001),key)]:
        attempt(buf,phrase)
        assert not p.locator('#reviewRef').count()
        assert p.get_by_label('待评审方案').input_value()=='暂存方案'
    attempt(data,key)
    assert ref in p.inner_text('#reviewRef') and p.get_by_label('评审回执').input_value()==reply
    assert '已录入 1/3' in p.inner_text('#reviewOpinions')
    fill('评审回执',reply+'\n'+ref+'|Claude|反对|交付时间不明确|复核日期')
    click('核对意见')
    assert '立场冲突' in p.inner_text('#reviewOpinions')
    click('修改方案')
    assert p.get_by_label('从本机恢复评审').is_enabled()
    assert not errors,errors
    b.close()
    print('PASS encrypted review, rejected duplicate, corrupt, oversized, wrong key, reload and append')
