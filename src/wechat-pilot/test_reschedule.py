"""Check conflict-to-reschedule without automatic mutation."""
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    errors=[]
    def page(zone="Australia/Brisbane"):
        p=b.new_context(viewport={'width':320,'height':860},timezone_id=zone).new_page()
        p.route('https://pilot.test/',lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
        p.set_default_timeout(3500)
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.on('request',lambda r:errors.append(r.url) if r.url!='https://pilot.test/' else None)
        p.on('dialog',lambda d:d.accept())
        p.goto('https://pilot.test/')
        p.wait_for_selector('#status:not(:empty)')
        return p
    p=page()
    def query(q):
        p.fill("section input",q)
        p.press("section input","Enter")
    from datetime import datetime
    p.clock.set_fixed_time(datetime.fromisoformat('2026-12-14T08:00:00+10:00'))
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    def add(name,start,end,scope='工作'):
        query('事项')
        click('新建事项')
        p.fill('#subject',name)
        p.fill('#startAt','2026-12-14T'+start)
        p.fill('#endAt','2026-12-14T'+end)
        p.select_option('#scope',scope)
        click('保存事项')
        p.wait_for_selector('#editWork',state='hidden')
    add('验收','09:00','09:45')
    add('个人测试','10:15','11:45','家庭')
    p.evaluate("reminders=[{time:Date.parse('2026-12-14T13:30'),done:false}]")
    before=p.evaluate('JSON.stringify(workItems)')
    query('日历冲突')
    out=p.locator('#calendarCheck')
    def read(data):
        p.get_by_label('选择日历文件').set_input_files(dict(name='test.ics',mimeType='text/calendar',buffer=data))
        p.get_by_role('button',name='检查时间冲突').click()
        p.wait_for_selector('#calendarCheck:not(:empty)')
        return out.inner_text()
    def wrap(*events):
        return ('BEGIN:VCALENDAR\r\nVERSION:2.0\r\n'+''.join('BEGIN:VEVENT\r\n'+e+'\r\nEND:VEVENT\r\n' for e in events)+'END:VCALENDAR\r\n').encode()
    busy='DTSTART:20261214T090000\r\nDTEND:20261214T100000'
    pm='DTSTART:20261214T150000\r\nDTEND:20261214T180000'
    data=wrap(busy,pm,'DTSTART:20261215T090000\r\nDTEND:20261215T120000\r\nRRULE:FREQ=DAILY;COUNT=2')
    text=read(wrap(busy,busy+'\r\nRRULE:FREQ=HOURLY'))
    assert '暂不推荐' in text and '找可改时间' not in text,text
    assert '1 项重叠' in read(data)
    click('找可改时间')
    text=out.inner_text()
    assert '个人测试' not in text
    assert '预填 2026-12-14 13:45 至 14:30' in text and '预填 2026-12-15 13:00' in text,text
    assert '预填 2026-12-15 09:' not in text
    p.evaluate("reminders.push({time:Date.parse('2026-12-14T14:00')})")
    click('预填 2026-12-14 13:45 至 14:30')
    assert '时段已变化' in out.inner_text()
    p.evaluate('reminders.pop()')
    click('找可改时间')
    click('预填 2026-12-14 13:45 至 14:30')
    assert p.input_value('#startAt')=='2026-12-14T13:45'
    assert p.input_value('#endAt')=='2026-12-14T14:30'
    assert p.evaluate('JSON.stringify(workItems)')==before
    click('保存事项')
    p.wait_for_selector('#editWork',state='hidden')
    assert p.evaluate("workItems.find(w=>w.subject==='验收').startAt")=='2026-12-14T13:45'
    query('日历冲突')
    assert '0 项重叠' in read(data)
    assert not errors,errors
    print('PASS ICS safe reschedule, private block, reminders, stale option, lunch, recurrence horizon, explicit save and recheck')
    b.close()
