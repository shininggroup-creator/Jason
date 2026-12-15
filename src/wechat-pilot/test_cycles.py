"""Exercise actual consecutive work completion across year and month boundaries."""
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
    for cycle,dates in [
        ('每天',['2026-12-30','2026-12-31','2027-01-01','2027-01-02']),
        ('每周',['2026-12-24','2026-12-31','2027-01-07','2027-01-14']),
        ('每月',['2027-01-31','2027-02-28','2027-03-31','2027-04-30']),
        ('每年',['2028-02-29','2029-02-28','2030-02-28','2031-02-28','2032-02-29'])
    ]:
        query('事项')
        click('新建事项')
        p.fill('#subject',cycle)
        p.select_option('#repeatCycle',cycle)
        p.fill('#startAt',dates[0]+'T09:00')
        p.fill('#endAt',dates[0]+'T09:30')
        click('保存事项')
        p.wait_for_selector('#editWork',state='hidden')
        for i,day in enumerate(dates[1:],1):
            p.evaluate("c=>{beginWork(null,workItems.find(w=>w.subject===c&&!doneWork(w)))}",cycle)
            p.select_option('#stage','已完成')
            click('保存事项')
            p.wait_for_selector('#editWork',state='hidden')
            got=p.evaluate("c=>workItems.filter(w=>w.subject===c&&!doneWork(w)).map(w=>[w.startAt,w.endAt])",cycle)
            assert got==[[day+'T09:00',day+'T09:30']],(cycle,day,got)
            assert p.evaluate("c=>workItems.filter(w=>w.subject===c&&doneWork(w)).length",cycle)==i
    assert not errors,errors
    print('PASS consecutive completions, duration, year rollover, month-end, leap year')
    b.close()
