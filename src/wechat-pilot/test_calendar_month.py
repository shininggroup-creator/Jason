"""Validate monthly calendar dates and per-meeting overrides."""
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
    def month(date,rule):
        master=f'DTSTART:{date}T090000Z\r\nDTEND:{date}T093000Z\r\nRRULE:FREQ=MONTHLY;COUNT=3'+rule
        return [x[:10] for x in starts(series(master))]
    assert month('20280131','')==['2028-01-31','2028-03-31','2028-05-31']
    assert month('20280131',';BYMONTHDAY=-1')==['2028-01-31','2028-02-29','2028-03-31']
    assert month('20270131',';BYMONTHDAY=-1')==['2027-01-31','2027-02-28','2027-03-31']
    assert month('20260130',';BYDAY=-1FR')==['2026-01-30','2026-02-27','2026-03-27']
    assert month('20260112',';BYDAY=2MO;INTERVAL=2')==['2026-01-12','2026-03-09','2026-05-11']
    assert not month('20260112',';BYDAY=2TU')
    master='UID:Demo\r\nDTSTART:20261113T230000Z\r\nDTEND:20261113T233000Z\r\nRRULE:FREQ=MONTHLY;COUNT=3'
    original='UID:Demo\r\nRECURRENCE-ID:20261213T230000Z\r\n'
    moved=original+'DTSTART:20261214T040000Z\r\nDTEND:20261214T043000Z'
    cancel=original+'STATUS:CANCELLED'
    text=read(wrap(master))
    assert '1 项重叠' in text and '第 2 次' in text,text
    text=read(wrap(moved,master))
    assert '0 项重叠' in text and '调整 1 次' in text,text
    text=read(wrap(master,cancel))
    assert '0 项重叠' in text and '排除 1 次例外' in text,text
    added='UID:Demo\r\nRECURRENCE-ID:20270113T230000Z\r\nDTSTART:20261213T231500Z\r\nDTEND:20261213T232500Z'
    text=read(wrap(master,cancel,added))
    assert '1 项重叠' in text and '第 3 次（已改期）' in text and '调整 1 次' in text,text
    for bad in [(master,moved,cancel),(master,moved.replace('20261213','20261212')),(master,moved.replace('RECURRENCE-ID:', 'RECURRENCE-ID;RANGE=THISANDFUTURE:'))]:
        text=read(wrap(*bad))
        assert '结果不完整' in text and '0 段忙时' in text,text
    assert p.evaluate('JSON.stringify(workItems)')==before
    assert not errors,errors
    b.close()
    print('PASS monthly ordinal weekdays, leap month, skipped dates, moved into and out of window, cancel and conflicting overrides')
