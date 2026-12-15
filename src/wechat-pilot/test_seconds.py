"""Optional second precision in clipboard imports and archives."""
import json
import shutil
from datetime import datetime
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':800},timezone_id='Australia/Brisbane')
    # Block headers reject future times. The 09:00 fixture must be in the past
    # even if CI runs shortly after midnight.
    p.clock.set_fixed_time(datetime.fromisoformat('2026-12-16T12:00:00+10:00'))
    p.set_default_timeout(4000)
    url='https://pilot.test/'
    errors=[]
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('dialog',lambda d:d.accept())
    p.add_init_script("""Object.defineProperty(navigator,'clipboard',{value:{readText(){throw Error('unexpected read')}}})""")
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    def preview(text):
        p.fill('#conversation',text)
        click('预览')
    click('粘贴对话')
    raw='09:00:59 南店：确认\n09:00:00 南店：确认\n09:00:00 南店：确认\n09:00:05 我：收到'
    preview(raw)
    assert '新增 2 条' in p.inner_text('#notice')
    p.check('#precise')
    assert '新增 3 条' in p.inner_text('#notice'),p.inner_text('#notice')
    assert p.inner_text('#sampleRows').index('09:00:00')<p.inner_text('#sampleRows').index('09:00:59')
    click('确认导入')
    assert p.evaluate('rows.map(r=>r.second)')==[59,5,0]
    click('粘贴对话')
    preview(raw)
    p.check('#precise')
    assert p.is_disabled('#acceptText')
    preview('09:00 南店：发货\n09:00:10 我：好')
    assert not p.is_visible('#precise')
    click('确认导入')
    click('粘贴对话')
    p.check('#blockMode')
    today=p.input_value('#baseDate')
    assert today=='2026-12-16'
    preview(f'南店 {today} 12:01:16\n确认')
    assert '不能晚于本机当前时间' in p.inner_text('#sampleRows')
    assert p.is_disabled('#acceptText') and not p.is_visible('#precise')
    preview(f'南店 {today} 09:00:16\n确认\n南店 {today} 09:00:21\n发货')
    p.check('#precise')
    assert '暂不导入 1 条' in p.inner_text('#notice') and '新增 1 条' in p.inner_text('#notice')
    click('确认导入')
    assert p.evaluate('rows.map(r=>r.second)')==[59,16,5,0,None,None]
    assert p.evaluate("""()=>{
      const s=snapshotData(),decode=x=>unpack(encoder.encode(JSON.stringify(x,(_,v)=>v instanceof Map||v instanceof Set?[...v]:v)));
      for(const messageSeconds of [[[0,60]],[[0,1],[0,2]],[[7,0]],[[1,-1]],null]){
        try{decode({...s,messageSeconds});return false}catch{}
      }
      const a=decode(s);
      initialize(a.data,false,a.done,a);
      return messageSource(snapshotData())===messageSource(s)&&messageSource(s)!==messageSource({...s,messageSeconds:[]});
    }""")
    assert p.evaluate('rows.map(r=>r.second)')==[59,16,5,0,None,None]
    assert not errors,errors
    b.close()
