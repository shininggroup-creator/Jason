"""Check customer cadence, stale samples and contact preferences."""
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
    def make(name,time='',stage='待处理',scope='工作'):
        p.click('#newWork')
        p.fill('#subject','回访安排'+name+scope)
        p.fill('#party',name)
        p.select_option('#scope',scope)
        p.select_option('#stage',stage)
        p.select_option('#category','客户回访')
        if time:p.fill('#startAt',time)
        click('保存事项')
        p.wait_for_selector('#editWork',state='hidden')
    names='甲乙丙丁戊己庚辛壬癸拒'
    data=[['2026-12-%02d 10:00'%d,n,'对方','原文不应回显'] for n in names for d in (4,11,18,25) if n!='乙' or d!=4]
    data.extend([['2026-12-25 10:30','拒','对方','请勿联系'],['2026-12-25 11:00','乙','对方','重复'],['2026-12-20 09:00','癸','对方','补充'],
                 ['2027-01-08 08:30','日期参考','我','更新'],['2026-12-26 10:00','丙','对方','刚联系'],
                 ['2026-12-25 11:00','癸','我','等答复']])
    p.locator('footer input').set_input_files(dict(name='test.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("12 位联系人")')
    p.evaluate("""()=>{
      for(const name of contacts.keys())profiles.set(name,{note:'',group:name==='辛'?'朋友':'客户',
       muted:name==='壬',interval:name==='庚'?60:0,contactDay:name==='丁'?'2027-01-07':''});
    }""")
    make('戊','2027-01-09T13:00')
    make('己','2026-12-02T11:00','暂停')
    query('流失预警')
    out=p.locator('#cadenceList')
    assert out.locator('article').count()==2,p.inner_text('#toolBody')
    assert '原文不应回显' not in out.text_content()
    assert '已有回访 2 位' in p.inner_text('#toolBody')
    assert '通常来信间隔 7 天' in out.inner_text()
    assert '通常来信间隔 6 天' in out.inner_text()
    assert '仍在等回复' in out.inner_text()
    assert out.get_by_text('安排回访').count()==1
    click('安排回访')
    assert p.input_value('#party')=='甲' and p.input_value('#category')=='客户回访'
    p.click('#cancelWork')
    query('客户联系变化')
    p.get_by_label('筛选客户代号').fill('甲')
    click('登记联系')
    p.get_by_label('最近实际联系日期（选填）').fill('2027-01-08')
    click('保存联系偏好')
    assert out.locator('article').count()==1
    click('关闭')
    p.clock.set_fixed_time(datetime.fromisoformat('2027-01-20T12:00:00+10:00'))
    p.evaluate("profiles.set('甲',{note:'',group:'客户'})")
    query('流失预警')
    assert '资料已滞后 12 天' in p.inner_text('#toolBody')
    assert out.get_by_text('安排回访').count()==0
    assert out.locator('article').count()==2
    assert not errors,errors
    b.close()
    print('PASS cadence, preferences, contact history, outbound, scheduling and stale guard')
