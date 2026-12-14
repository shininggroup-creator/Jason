"""Recurring events with explicit exceptions and date limits."""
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
    p.evaluate("""()=>{
      function task(subject,startAt,extras={}){return {subject,id:newId(),scope:'工作',owner:'我',startAt,stage:'待处理',...extras}}
      workItems=[task('回访','2026-12-14T09:00'),task('家庭测试','2026-12-15T10:00',{scope:'家庭'}),
        task('边界','2026-12-14T09:30'),task('已结束','2026-12-14T09:01',{stage:'已完成'}),
        task('同事','2026-12-14T09:01',{owner:'其他'}),task('暂缓','2026-12-14T09:01',{stage:'暂停'})];
    }""")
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
    from datetime import datetime,timezone
    def starts(report):
        return [datetime.fromtimestamp(e['start']/1000,timezone.utc).strftime('%Y-%m-%d %H:%M') for e in report['events']]
    def series(event):
        return p.evaluate('t=>calendarBusy(t)',wrap(event).decode())
    weekly='DTSTART;TZID=Australia/Sydney:20260928T100000\r\nDTEND;TZID=Australia/Sydney:20260928T103000\r\nRRULE:FREQ=WEEKLY;COUNT=3'
    result=series(weekly)
    assert starts(result)==['2026-09-28 00:00','2026-10-04 23:00','2026-10-11 23:00'],result
    assert [x['occurrence'] for x in result['events']]==[1,2,3]
    rule='DTSTART:20261207T090000Z\r\nDTEND:20261207T093000Z\r\nRRULE:'
    twice=series(rule+'FREQ=WEEKLY;WKST=SU;BYDAY=MO,WE;INTERVAL=2;COUNT=5\r\nEXDATE:20261209T090000Z\r\nEXDATE:20261221T090000Z')
    assert starts(twice)==['2026-12-07 09:00','2026-12-23 09:00','2027-01-04 09:00'] and twice['omissions']==2
    daily=series(rule+'FREQ=DAILY;INTERVAL=2;UNTIL=20261211T090000Z')
    assert len(daily['events'])==3 and starts(daily)[-1]=='2026-12-11 09:00'
    for invalid in ['FREQ=DAILY;COUNT=0','FREQ=WEEKLY;BYDAY=TU;COUNT=1','FREQ=HOURLY;COUNT=3','FREQ=WEEKLY;COUNT=2;UNTIL=20261228T090000Z','FREQ=DAILY;INTERVAL=0']:
        report=series(rule+invalid)
        assert report['skipped']==1 and not report['events'],report
    assert series(rule+'FREQ=DAILY;COUNT=99999')['limited']==1
    rolling='DTSTART;TZID=Australia/Sydney:20261207T100000\r\nDTEND;TZID=Australia/Sydney:20261207T103000\r\nRRULE:FREQ=WEEKLY'
    display=read(wrap(rolling))
    assert '第 2 次' in display and '1 项重叠' in display and '重复安排 1 组' in display,display
    display=read(wrap(rolling+'\r\nEXDATE;TZID=Australia/Sydney:20261214T100000'))
    assert '排除 1 次例外' in display and '0 项重叠' in display,display
    assert p.evaluate('JSON.stringify(workItems)')==before
    assert not errors,errors
    b.close()
    print('PASS weekly multi-day, interval, exceptions, DST shift, count, inclusive until, bounded open series, invalid rules')
