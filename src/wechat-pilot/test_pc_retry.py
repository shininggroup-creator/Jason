"""An abandoned transfer must never complete over a later attempt."""
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=browser.new_page(viewport={'width':320,'height':800})
    url='https://pilot.test/'
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    p.evaluate("""async()=>{
      const tick=()=>new Promise(resolve=>setTimeout(resolve,0));
      const wait=window.setTimeout;
      let expire;
      window.setTimeout=(fn,ms,...args)=>ms===30000?(expire=fn,0):wait(fn,ms,...args);
      const assert=(v)=>{if(!v)throw Error('transfer retry failed')};
      const saves=[],received=[];
      downloadText=(name,mime,blob)=>saves.push(blob);
      const phrase=crypto.randomUUID();
      const key=await crypto.subtle.generateKey({name:'AES-GCM',length:256},false,['encrypt','decrypt']);
      const operation=async(saving,probe,pocket,name,readLabel)=>{
        openTool('测试','');
        messageTransfer(content,saving?[1,2]:null,x=>received.push(x),false,probe,pocket,saving?null:new File([saves[0]],'test.bin'));
        const part=content.querySelector('.singleTransfer');
        part.open=true;
        const [run,stop]=[saving?'下载加密'+name:readLabel,'停止等待'+name].map(label=>Array.from(part.querySelectorAll('button')).find(x=>x.textContent===label));
        const launch=()=>{part.querySelectorAll('input[type=password]').forEach(e=>e.value=phrase);run.click()};
        const pending=[];
        derive=()=>new Promise(resolve=>pending.push(()=>resolve(key)));
        const until=async(ok)=>{for(let i=0;i<500&&!ok();i++)await tick();assert(ok())};
        launch();await until(()=>pending.length===1);
        const timeout=expire;
        stop.click();assert(!run.disabled&&stop.hidden&&part.textContent.includes('已停止等待'));
        launch();await until(()=>pending.length===2);
        timeout();pending[0]();await tick();
        assert(run.disabled&&!stop.hidden);
        expire();assert(!run.disabled&&stop.hidden&&part.textContent.includes('超过 30 秒'));
        launch();await until(()=>pending.length===3);
        pending[2]();await until(()=>!run.disabled);
        const prior=part.textContent;
        pending[1]();expire();await tick();
        assert(stop.hidden&&prior===part.textContent&&saves.length===1&&received.length===(saving?0:1));
      };
      for(const args of [['health',false,'快照','解密查看快照'],[false,true,'简报','解密查看简报'],[false,'receipt','回执','校验核对回执']]){
        saves.length=received.length=0;
        await operation(true,...args);await operation(false,...args);
        assert(received[0][1]===2);
      }
    }""")
    assert not errors,errors
    browser.close()
