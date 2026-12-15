"""Local day cards, targeted reminder focus, combined filters and narrow layout."""
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':800},timezone_id='Australia/Brisbane')
    p.set_default_timeout(4500)
    url='https://pilot.test/'
    errors=[]
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('dialog',lambda d:d.accept())
    p.add_init_script('''window.labels=[];const paint=CanvasRenderingContext2D.prototype.fillText;
        CanvasRenderingContext2D.prototype.fillText=function(text,...args){labels.push(text);return paint.call(this,text,...args)}''')
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    p.evaluate("""()=>{
     const day=localStamp(new Date()).slice(0,10);
     initialize([['2026-01-01 10:00','南店','对方','请核对'],['2026-01-03 11:00','北店','对方','请确认']],false);
     const c=document.createElement('canvas');c.width=c.height=112;
     const ctx=c.getContext('2d');ctx.fillStyle='red';ctx.fillRect(0,0,112,112);
     profiles.set('南店',{group:'客户',note:'不展示备注',photo:encodePhoto(c)});
     workItems=Array.from({length:32},(_,i)=>({subject:'跟进交货',scope:'工作',party:i===31?'南店':'北店',owner:'我',project:'JOB'+i,source:null,category:'待办',stage:'待处理',urgency:'普通',startAt:day+'T08:30',endAt:'',repeatCycle:'不重复',workNote:'',id:newId()}));
     reminders=[0,1].map(i=>({time:Date.parse(day+'T15:30'),task:'核对回访',id:newId(),link:dataset+'/'+i,done:false,paused:false}));
     showAgenda();
     dailyPlan(0);
    }""")
    items=p.locator('.dayItems .planItem')
    assert items.count()==30
    p.get_by_role('button',name='继续查看安排').click()
    assert items.count()==34 and p.evaluate("labels.includes('北店')&&labels.includes('南店')")
    assert '不展示备注' not in p.inner_text('#toolBody')
    search=p.get_by_label('筛选当天安排')
    search.fill('南店 job31 08:30')
    assert items.count()==1
    assert items.locator('canvas[data-photo]').evaluate("c=>c.getContext('2d').getImageData(56,56,1,1).data[0]>240")
    assert p.evaluate("tool.scrollWidth<=tool.clientWidth")
    items.first.click()
    assert p.input_value('#party')=='南店' and p.input_value('#project')=='JOB31'
    p.click('#cancelWork')
    p.evaluate("dailyPlan(0)")
    search.fill('回访')
    assert items.count()==2
    p.get_by_label('安排范围').select_option('仅工作')
    assert items.count()==0
    p.get_by_label('安排范围').select_option('全部')
    search.fill('北店 回访')
    assert items.count()==1 and items.locator('.face:not([data-photo])').count()==1
    items.first.click()
    assert p.evaluate("document.activeElement===agendaLines.get(reminders[1])&&document.querySelector('#planner').open")
    assert not errors,errors
    b.close()
