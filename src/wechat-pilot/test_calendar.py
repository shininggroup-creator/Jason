"""Local calendar busy intervals, overlap and privacy."""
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
    z='DTSTART:20261213T230000Z\r\nDTEND:20261213T233000Z'
    local='DTSTART;TZID=Australia/Brisbane:20261214T090000\r\nDTEND;TZID=Australia/Brisbane:20261214T091500'
    uid=p.evaluate('workItems[0].id')
    data=wrap(z+'\r\nSUMMARY:外部标题\r\nLOCATION:不显示地址\r\nATTENDEE:不显示人员',local,
        'DTSTART;VALUE=DATE:20261215','DTSTART:20261214T08\r\n 3000\r\nDTEND:20261214T090000',
        'UID:'+uid+'@local.invalid\r\n'+z,z+'\r\nSTATUS:CANCELLED',z+'\r\nTRANSP:TRANSPARENT',
        z+'\r\nRRULE:FREQ=HOURLY',local.replace('Australia/Brisbane','Europe/London'),z.replace('1213','0230'),
        z+'\r\nUID:repeat',z+'\r\nUID:repeat')
    text=read(data)
    for word in ['6 段忙时','3 项安排','2 项重叠','空闲 2 项','不支持 4 项','换算 1 项异地安排','结果不完整','回访','私人安排','与 2 段重叠']:
        assert word in text,text
    for word in ['外部标题','不显示','家庭测试','边界','已结束','同事','暂缓',uid]:
        assert word not in text,text
    assert '0 项重叠' in read(wrap('UID:'+uid+'@local.invalid\r\n'+z))
    with p.expect_download() as dl:
        p.evaluate('calendarFile(workItems.slice(0,3))')
    assert '0 项重叠' in read(dl.value.path().read_bytes())
    assert '无法读取' in read(data[:-20])
    assert '2 MB' in read(b'x'*2000001)
    assert p.evaluate('JSON.stringify(workItems)')==before
    read(data)
    out.get_by_role('button',name='核对本机事项').first.click()
    assert p.input_value('#subject')=='回访'
    ny=page('America/New_York')
    repeated=wrap('DTSTART:20261101T013000\r\nDTEND:20261101T023000',
      'DTSTART:20260308T023000\r\nDTEND:20260308T033000',
      'DTSTART;VALUE=DATE:20260308')
    report=ny.evaluate('text=>calendarBusy(text)',repeated.decode())
    assert report['skipped']==2 and len(report['events'])==1
    e=report['events'][0]
    assert e['end']-e['start']==23*3600000
    assert not errors,errors
    b.close()
    print('PASS calendar local UTC all-day adjacent canceled recurring unsupported, matching UID, privacy and navigation')
