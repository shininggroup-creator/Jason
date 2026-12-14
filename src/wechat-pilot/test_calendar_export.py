"""Calendar export across repeated and missing wall times and different device zones."""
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
    syd=page('Australia/Sydney')
    perth=page('Australia/Perth')
    syd.evaluate("""()=>{
        window.notices=[];window.alert=s=>notices.push(s);
        window.confirm=s=>{notices.push(s);return true};
        window.entry=(startAt,endAt)=>({id:newId(),subject:'测试标题',startAt,endAt,stage:'待处理'});
        window.realDownload=downloadText;
        window.exports=[];downloadText=(...args)=>exports.push(args);
        const ok=entry('2026-04-05T04:00');
        for(const w of [entry('2026-04-05T02:30'),entry('2026-10-04T02:30'),
          entry('2026-04-05T01:30','2026-04-05T02:30'),entry('2026-04-05T04:30','2026-04-05T04:00')])
          calendarFile([ok,w]);
    }""")
    assert syd.evaluate("!exports.length && notices.length===4 && notices.every(s=>s.includes('未导出')&&!s.includes('测试标题'))")
    syd.evaluate("()=>{downloadText=realDownload}")
    with syd.expect_download() as d:
        syd.evaluate("calendarFile([entry('2026-10-04T01:30','2026-10-04T03:30')])")
    text=d.value.path().read_text()
    assert 'DTSTART:20261003T153000Z' in text and 'DTEND:20261003T163000Z' in text
    assert perth.evaluate("""s=>{
       const e=calendarBusy(s).events[0];
       return localStamp(new Date(e.start))==='2026-10-03T23:30' && e.end-e.start===3600000;
    }""",text)
    for stamp in ['2026-04-04T15:30:00Z','2026-04-04T16:30:00Z']:
        with syd.expect_download() as d:
            syd.evaluate("s=>reminderCalendar({task:'提醒',time:Date.parse(s)})",stamp)
        assert 'DTSTART:'+stamp.replace('-','').replace(':','') in d.value.path().read_text()
    syd.context.close()
    perth.context.close()
    half=page('Australia/Lord_Howe')
    assert half.evaluate("""()=>{
      let blocked=false;
      window.alert=()=>blocked=true;
      calendarFile([{id:newId(),startAt:'2026-04-05T01:45',stage:'待处理',subject:'事项'}]);
      return blocked;
    }""")
    assert not errors,errors
    b.close()
