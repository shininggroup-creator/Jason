"""Check calendar TZID projection with independent Python zoneinfo."""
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
    from datetime import datetime
    from zoneinfo import ZoneInfo
    def event(zone,start,end):
        return f'DTSTART;TZID={zone}:{start}\r\nDTEND;TZID={zone}:{end}'
    text=read(wrap(
        event('"Australia/Sydney"','20261214T100000','20261214T101000'),
        event('America/New_York','20261213T180000','20261213T182000'),
        event('Asia/Shanghai','20261214T070000','20261214T071500'),
        event('America/New_York','20261101T013000','20261101T030000'),
        event('Australia/Sydney','20261004T021500','20261004T033000'),
        event('Invalid/Zone','20261214T090000','20261214T091500'),
        event('Australia/Lord_Howe','20260405T014500','20260405T021500')))
    for msg in ['3 段忙时','1 项重叠','与 3 段重叠','未知时区 1 项','有歧义 3 项','换算 3 项异地','本机 2026-12-14 09:00','原时区 Australia/Sydney','America/New_York 2026-12-13 18:00','Asia/Shanghai']:
        assert msg in text,text
    assert 'Invalid/Zone' not in text and '家庭测试' not in text
    assert p.evaluate('JSON.stringify(workItems)')==before
    samples=[]
    for zone in ['Australia/Sydney','Australia/Adelaide','Australia/Lord_Howe','Asia/Kathmandu','America/New_York','Pacific/Auckland','Europe/London','Asia/Shanghai']:
        for month in [1,7]:
            dt=datetime(2026,month,14,10,15,30,tzinfo=ZoneInfo(zone))
            samples.append([';TZID='+zone+';VALUE=DATE-TIME',dt.strftime('%Y%m%dT%H%M%S'),int(dt.timestamp()*1000)])
    times=p.evaluate('samples=>samples.map(x=>calendarInstant(x).time)',samples)
    assert times==[x[-1] for x in samples]
    assert not errors,errors
    print('PASS 16 timezone conversions, day rollover, quoted zone, ambiguous hour, gap, half-hour and unknown zones')
    b.close()
