"""Check conflict-to-reschedule without automatic mutation."""
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    errors=[];dialogs=[]
    def page(zone="Australia/Brisbane"):
        p=b.new_context(viewport={'width':320,'height':860},timezone_id=zone).new_page()
        p.route('https://pilot.test/',lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
        p.set_default_timeout(3500)
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.on('request',lambda r:errors.append(r.url) if r.url!='https://pilot.test/' else None)
        p.on('dialog',lambda d:(dialogs.append(d.message),d.dismiss()) if '仍要保存本机事项吗' in d.message else d.accept())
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
    label=p.locator('#timeCheck')
    def change(start,end,day="2026-12-14"):
        p.fill('#startAt',day+'T'+start)
        p.fill('#endAt',day+'T'+end)
        return label.inner_text()
    assert '未发现重叠' in label.inner_text()
    assert '与所选日历重叠' in change('15:00','15:45')
    assert '与日历间隔不足' in change('14:15','14:50')
    text=change('10:25','11:00')
    assert '其他事项' in text and '个人测试' not in text
    assert '超出' in change('09:00','10:00','2027-12-14')
    p.fill('#owner','同事')
    assert '负责人已变' in label.inner_text()
    p.fill('#owner','我')
    assert '未发现重叠' in change('13:45','14:30')
    p.evaluate("reminders.push({time:Date.parse('2026-12-14T14:10')})")
    click('保存事项')
    assert len(dialogs)==1 and '提醒' in dialogs[0],dialogs
    assert p.evaluate('JSON.stringify(workItems)')==before
    p.keyboard.press('Escape')
    p.wait_for_selector('#editWork',state='hidden')
    query('日历冲突')
    read(wrap(busy,busy+'\r\nRRULE:FREQ=HOURLY'))
    click('核对本机事项')
    assert '跳过' in label.inner_text()
    p.keyboard.press('Escape')
    p.wait_for_selector('#editWork',state='hidden')
    query('事项')
    click('新建事项')
    assert label.is_hidden() and p.evaluate('calendarReview===null')
    assert not errors,errors
    print('PASS calendar edits, privacy, live reminders, dismiss, skipped entries and reset')
    b.close()
