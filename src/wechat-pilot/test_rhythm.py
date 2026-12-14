"""Exercise opt-in scheduling without recording activity or reading message text."""
import json
import shutil
from datetime import datetime
from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=browser.new_page(timezone_id='Australia/Brisbane',viewport={'width':375,'height':810})
    p.clock.set_fixed_time(datetime.fromisoformat('2026-12-07T08:00:00+10:00'))
    p.set_default_timeout(4500)
    url='https://pilot.test/'
    errors=[]
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    data=[]
    for day in ['01','02','03']:
        for h in ['08','10','12','19']:
            data.append(['2026-12-'+day+' '+h+':30','甲','我','模拟摘录'])
        data.append(['2026-12-'+day+' 09:00','乙','对方','模拟摘录'])
    for day in ['01','04','05','06','07','08']:
        data.extend([['2026-12-'+day+' 14:00','甲','我','重复']]*6)
    data.append(['2026-10-20 14:00','甲','我','旧记录'])
    p.locator('footer input').set_input_files(dict(name='sample.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("2 位联系人")')
    p.click('#newWork')
    p.fill('#subject','已有私人安排')
    p.select_option('#scope','个人')
    p.fill('#startAt','2026-12-07T09:30')
    p.fill('#endAt','2026-12-07T10:30')
    p.click('#workForm button[type=submit]')
    p.wait_for_selector('#editWork',state='hidden')
    p.click('#planner summary')
    p.fill('#task','核实装箱进度')
    p.click('#rhythm')
    out=p.locator('#rhythmResults')
    assert '没有足够' in out.inner_text()
    toggle=p.locator('#toolBody input[type=checkbox]')
    toggle.check()
    assert out.locator('article').count()==3
    assert '12-07 10:30' in out.inner_text() and '12-08 10:00' in out.inner_text()
    assert '私人安排' not in out.inner_text() and '模拟摘录' not in out.inner_text()
    out.locator('button').first.click()
    assert p.input_value('#when')=='2026-12-07T10:30'
    assert p.input_value('#task')=='核实装箱进度' and p.inner_text('#pending')=='0'
    p.click('#schedule button')
    p.wait_for_selector('#pending:has-text("1")')
    p.click('#rhythm')
    assert not toggle.is_checked()
    toggle.check()
    assert '12-07' not in out.inner_text() and '12-08 10:00' in out.inner_text()
    p.click('#toolClose')
    p.evaluate("""()=>{
        const spans=[];
        for(const day of ['01','02','03']){
            function add(hour,duration,owner='我',voided=false){
                const start=Date.parse('2026-12-'+day+'T'+hour+':00');
                spans.push({start,end:start+duration*60000,owner,voided});
            }
            add('09',14);add('10',30,'其他');add('11',30,'我',true);
            add('13',15);add('13',20);
        }
        workItems.push({scope:'工作',spans});
    }""")
    p.click('#rhythm')
    assert '12-07 13:00' in out.inner_text() and '3 天记录' in out.inner_text()
    assert not errors,errors
    browser.close()
print('PASS rhythm: separate weekends, date counts, private conflicts, time opt-in, confirmation, voided hours')
