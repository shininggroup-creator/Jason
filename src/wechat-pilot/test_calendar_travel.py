"""Explicit source time zone and per-item calendar export in a different device zone."""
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
    p=page('Australia/Perth')
    p.evaluate("""()=>{
      const sample=(subject,startAt,scope='工作')=>({subject,id:newId(),startAt,scope,owner:'我',city:'悉尼',project:'',stage:'待处理'});
      workItems=[sample('拜访甲','2026-10-04T00:30'),sample('拜访乙','2026-10-04T02:30'),sample('私事','2026-10-04T09:00','家庭')];
      travelPlanner('悉尼',{startAt:'2026-10-04T00:30'});
    }""")
    before=p.evaluate('JSON.stringify(workItems)')
    p.get_by_text('跨时区导出工作日历',exact=True).click()
    picker=p.get_by_label('约定时间所属城市')
    picker.select_option('Australia/Sydney')
    assert '2026-10-03 22:30' in p.inner_text('#travelList')
    assert '私事' not in p.inner_text('#travelList')
    first=p.get_by_label('拜访甲',exact=True)
    assert p.get_by_label('拜访乙',exact=True).is_disabled()
    first.check()
    picker.select_option('Asia/Shanghai')
    assert not first.is_checked()
    picker.select_option('Australia/Sydney')
    first.check()
    save=p.get_by_role('button',name='下载所选日历')
    with p.expect_download() as download:save.click()
    text=download.value.path().read_text()
    assert 'DTSTART:20261003T143000Z' in text and '拜访甲' in text and '拜访乙' not in text
    assert p.evaluate('JSON.stringify(workItems)')==before
    assert p.evaluate('tool.scrollWidth<=tool.clientWidth')
    p.evaluate("workItems[0].startAt='2026-10-04T01:10'")
    save.click()
    assert save.is_disabled() and '重新打开' in p.inner_text('#travelList')
    assert not errors,errors
    b.close()
