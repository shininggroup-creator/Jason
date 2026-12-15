"""Annual and whole-day calendar intervals, local dates and DST."""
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
    def days(page,raw):
        return page.evaluate("""text=>{
           const result=calendarBusy(text);
           return result.events.map(e=>[localStamp(new Date(e.start)),localStamp(new Date(e.end)),(e.end-e.start)/3600000]);
        }""",raw.decode())
    leap=wrap('DTSTART;VALUE=DATE:20240229\r\nRRULE:FREQ=YEARLY;COUNT=3')
    assert [r[0] for r in days(p,leap)]==['2024-02-29T00:00','2028-02-29T00:00','2032-02-29T00:00']
    last=wrap('DTSTART;VALUE=DATE:20260228\r\nRRULE:FREQ=YEARLY;BYMONTH=2;BYMONTHDAY=-1;COUNT=3')
    assert days(p,last)[2][0]=='2028-02-29T00:00'
    annual=wrap('DTSTART:20261126T090000\r\nDTEND:20261126T100000\r\nRRULE:FREQ=YEARLY;BYMONTH=11;BYDAY=4TH;COUNT=2')
    assert days(p,annual)[1][0]=='2027-11-25T09:00'
    ny=page('America/New_York')
    for date,hours in [('20260307',23),('20261031',25)]:
        local=wrap('DTSTART;VALUE=DATE:'+date+'\r\nRRULE:FREQ=DAILY;COUNT=3')
        spans=days(ny,local)
        assert [r[2] for r in spans]==[24,hours,24]
        assert all(r[1].endswith('00:00') for r in spans)
    weekday=wrap('DTSTART;VALUE=DATE:20261211\r\nRRULE:FREQ=DAILY;BYDAY=MO,TU,WE,TH,FR;UNTIL=20261215\r\nEXDATE;VALUE=DATE:20261214')
    assert [r[0][:10] for r in days(p,weekday)]==['2026-12-11','2026-12-15']
    event='UID:Annual\r\nDTSTART;VALUE=DATE:20251213\r\nDTEND;VALUE=DATE:20251215\r\nRRULE:FREQ=YEARLY;COUNT=2'
    display=read(wrap(event))
    assert '全天 2026-12-13 至 2026-12-14' in display and '2 项重叠' in display and '私人安排' not in display,display
    override='UID:Annual\r\nRECURRENCE-ID;VALUE=DATE:20261213\r\nDTSTART;VALUE=DATE:20261215'
    display=read(wrap(event,override))
    assert '全天 2026-12-15' in display and '已改期' in display and '1 项重叠' in display and '私人安排' in display,display
    for bad in ['BYMONTH=1,2','BYMONTHDAY=14','BYMONTH=11','UNTIL=20271214T000000Z']:
        assert not days(p,wrap('DTSTART;VALUE=DATE:20261214\r\nRRULE:FREQ=YEARLY;'+bad+';COUNT=1'))
    assert p.evaluate('JSON.stringify(workItems)')==before
    assert not errors,errors
    b.close()
    print('PASS yearly leap dates, ordinal, weekdays, 23/25 hour dates, exclusive end, replacement and invalid data')
