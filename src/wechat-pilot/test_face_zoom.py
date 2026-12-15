"""Zoom only real thumbnails without leaving the follow-up list."""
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
     workItems=workItems.slice(-2);
     for(const w of workItems)Object.assign(w,{log:[],due:''});
     enterWork();
    }""")
    zoom=p.get_by_role('button',name='放大头像 · 南店')
    zoom.locator('canvas[data-photo]').wait_for()
    assert p.locator('#list .inspectFace').count()==1
    assert p.locator('#list .face').count()==2
    zoom.focus()
    p.keyboard.press('Enter')
    large=p.get_by_role('button',name='缩小头像 · 南店')
    assert large.locator('canvas').bounding_box()['width']==112
    assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
    large.click()
    assert zoom.locator('canvas').bounding_box()['width']<112
    assert not errors,errors
    b.close()
