"""Run at the package root. Local #connect by default, --file for unmanaged file: origins."""
import argparse
from contextlib import contextmanager
from pathlib import Path
import runpy
import shutil
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import sync_playwright, Error as BrowserError

OUT = Path(__file__).resolve().parent
TABLES = {
    '老C-monthly.csv': '月份,数量\n2025-02,5',
    '老C-relations-v2.csv': 'conv_id,person_id,称呼\nC1,P1,测试同名\nC2,P2,测试同名',
    '老C-群分类清单.csv': 'conv_id,群名\nG1,合成群名',
    '老C-evidence.csv': ('conv_id,person_id,时间,is_me,chat_type,原文,msg_id\n'
                       'C1,P1,2025-02-01,1,private,单号 T1 我明天发货,M1\n'
                       'C2,P2,2025-02-02,0,private,单号 T2 报价多少？,M2\n'
                       'C2,P2,2025-02-03,1,private,单号 T2 等确认,M3\n'
                       'C1,P1,2025-02-12,0,private,合成占位,M4\n'
                       'G1,P2,2025-02-13,1,group,测试群文,M5'),
}
TABLES = {k: '\ufeff'+v for k, v in TABLES.items()}
PAYLOAD = [dict(name=k, mimeType='text/csv', buffer=v.encode()) for k, v in TABLES.items()]

GUARD = r"""(()=>{
 window.automaticAccess=[];
 for(const n of ['showOpenFilePicker','showSaveFilePicker','showDirectoryPicker']){
   window[n]=async()=>{automaticAccess.push(n);throw new DOMException('mock','AbortError')};
 }
 Object.defineProperty(navigator,'clipboard',{value:{
   readText:async()=>automaticAccess.push('read'),writeText:async()=>automaticAccess.push('write')
 }});
})()"""

MOCK = r"""([tables,baseline])=>{
 const names=Object.keys(tables), marker='DO_NOT_SHOW_383', stray=marker+'.csv';
 const m=window.dropTest={faults:[],native:null};
 const denied=()=>{throw new DOMException(marker,'NotAllowedError')};
 const forbidden=()=>{m.faults.push('directory enumeration/write');denied()};
 const fresh=mode=>m.state={mode,asked:[],resolved:[],files:[],opens:[],bytes:[],pending:false};
 fresh('idle');
 const pause=(s,stage)=>{
   if(s.mode==='late-'+stage&&!s.pending){
      s.pending=true;return new Promise(resolve=>{s.release=resolve});
   }
 };
 const parts=new WeakMap(),cut=File.prototype.slice;
 File.prototype.slice=function(...args){
   const part=cut.apply(this,args);
   if(names.includes(this.name)||this.name===stray)parts.set(part,this.name);
   return part;
 };
 for(const key of ['arrayBuffer','text','stream']){
   const raw=Blob.prototype[key];
   Blob.prototype[key]=function(...args){
     const name=this instanceof File?this.name:parts.get(this),s=m.state;
     if(name===stray)m.faults.push('read unexpected fifth file');
     if(names.includes(name)){
       s.bytes.push(name);
       if(key!=='stream'){
         const gate=pause(s,'bytes');
         if(gate)return gate.then(()=>raw.apply(this,args));
       }
     }
     return raw.apply(this,args);
   };
 }
 const makeFile=(name,s)=>{
   if(s.mode==='mixed-demo'&&name===names[0])return deskExamples().find(f=>f.name===name);
   return new File([tables[name]||marker],name,{type:'text/csv'});
 };
 function fileHandle(name,s,folder=false){
   return {kind:'file',name,createWritable:forbidden,remove:forbidden,
     async getFile(){
       if(folder&&new Set(s.resolved).size!==4)m.faults.push('opened file before four checks');
       if(name===stray)m.faults.push('opened extra file');
       s.files.push(name);await pause(s,'file');
       return makeFile(s.mode==='renamed'&&name===names[0]?stray:name,s);
     }
   };
 }
 function directory(s){
   return {kind:'directory',name:marker,entries:forbidden,values:forbidden,keys:forbidden,
      [Symbol.asyncIterator]:forbidden,[Symbol.iterator]:forbidden,remove:forbidden,
      removeEntry:forbidden,getDirectoryHandle:forbidden,resolve:forbidden,
      async getFileHandle(name,opts){
        if(!names.includes(name)||s.asked.includes(name)||opts?.create!==false||
           Object.keys(opts||{}).length!==1)m.faults.push('unexpected file handle request');
        s.asked.push(name);await pause(s,'handle');
        if(s.mode==='denied')denied();
        if(s.mode==='missing'&&[names[0],names[2]].includes(name))throw new DOMException(marker,'NotFoundError');
        s.resolved.push(name);return fileHandle(name,s,true);
      }
   };
 }
 m.drag=mode=>{
   const s=fresh(mode),dir=directory(s),four=names.map(n=>fileHandle(n,s));
   const groups={four,duplicate:[four[0],four[1],four[1],four[3]],extra:[...four,fileHandle(stray,s)],
      'wrong-name':[...four.slice(0,3),fileHandle(stray,s)],'mixed-demo':four,
      'file-folder':[dir,...four.slice(0,3)],'two-directories':[dir,dir],few:four.slice(1),
      'late-item':four,'rejected-item':four,'handles':four};
   let valid=true;
   const list=groups[mode]||[dir];
   const items=list.map((h,i)=>({
     kind:'file',type:h.kind==='directory'?'':'text/csv',
     getAsFile(){return h.kind==='directory'||['late-item','rejected-item','handles'].includes(mode)?
                           null:makeFile(h.name,s)},
     webkitGetAsEntry(){return {name:h.name,isFile:h.kind==='file',isDirectory:h.kind==='directory',createReader:forbidden}},
     async getAsFileSystemHandle(){
       if(!valid)m.faults.push('drag item requested after drop event');
       s.opens.push(i);await pause(s,'item');
       if(mode==='rejected-item'&&i===1)denied();
       return h;
     }
   }));
   const data={items,types:['Files'],files:items.map(x=>x.getAsFile()).filter(Boolean),dropEffect:'none'};
   const target=mode==='outside'?document.querySelector('#deskWelcome .entryArt'):document.querySelector('#deskWelcome .entryDrop')||document.querySelector('#deskWelcome .entryPanel');
   for(const type of ['dragenter','dragover','drop']){
     const e=new DragEvent(type,{bubbles:true,cancelable:true});
     Object.defineProperty(e,'dataTransfer',{value:data});
     target.dispatchEvent(e);
     if(type==='drop')s.prevented=e.defaultPrevented;
     if(type==='dragover')s.over=e.defaultPrevented;
   }
   valid=false;
 };
 m.snapshot=()=>{const {mode,asked,resolved,files,opens,bytes,pending,prevented,over}=m.state;
   return {mode,asked,resolved,files,opens,bytes,pending,prevented,over,faults:m.faults}};
 m.clean=()=>![marker,'测试同名','测试群文','单号 T1'].some(v=>document.body.innerText.includes(v));
 const store=storeChanges;
 storeChanges=function(entries){
    if(entries.some(([key])=>key===deskBookmark))m.faults.push('remembered drop');
    return store(entries);
 };
 // Observe the capability of the real CDP drag separately. Prevent Chrome's
 // default navigation only at the window, after the app's own handling.
 window.addEventListener('drop',e=>{
    if(!e.isTrusted)return;
    Promise.all(Array.from(e.dataTransfer.items,async item=>{
       try{return (await item.getAsFileSystemHandle?.())?.kind||'unavailable'}
       catch{return 'unsupported'}
    })).then(kinds=>{m.native=kinds});
 },true);
 for(const type of ['dragover','drop'])window.addEventListener(type,e=>{
    if(e.isTrusted&&!e.defaultPrevented)e.preventDefault();
 });
}"""


def require(test, message):
    if not test:
        raise AssertionError(message)


def exercise(page, ctx, url, suffix, baseline):
    page.goto(url+suffix)
    ctx.set_offline(True)
    page.locator('#deskWelcome .deskSetup').wait_for()
    page.evaluate(MOCK, [TABLES, baseline])
    label = suffix or 'file'
    entry = page.locator('#deskWelcome')
    zone = entry.locator('.entryDrop')
    picker = entry.locator('input[type=file]')
    status = entry.locator('.deskChooseStatus')
    desk = page.locator('#localDesk .deskBar')
    proof = page.locator('#localDesk .deskProofMini')
    button = lambda name: page.get_by_role('button', name=name, exact=True)
    cancel = button('取消读取')
    snap = lambda: page.evaluate('dropTest.snapshot()')
    drag = lambda mode: page.evaluate('mode=>dropTest.drag(mode)', mode)
    active = lambda: page.evaluate('!!sheetDesk')

    def until(expr, note):
        for _ in range(150):
            if page.evaluate(expr):
                return
            page.wait_for_timeout(20)
        raise AssertionError(label+' '+note)

    def clean():
        require(page.evaluate('dropTest.clean() && !automaticAccess.length'), 'unexpected disclosure or API access')
        require(not snap()['faults'], snap()['faults'])

    def ready():
        picker.wait_for(state='attached')
        require(picker.is_enabled() and not cancel.is_visible() and not active(), 'picker not ready')
        require(not desk.is_visible() and not proof.is_visible(), 'stale dashboard')
        clean()

    def finish():
        until("!!sheetDesk || !!document.querySelector('#deskWelcome input[type=file]:enabled')", 'read stalled')

    def layout(where):
        for width in (320, 390, 1360):
            page.set_viewport_size({'width':width,'height':880})
            bad = page.evaluate("""()=>[document.documentElement,...document.querySelectorAll(
                '#deskWelcome,.entryPanel,.entryDrop,.deskChoices,.deskChooseStatus,.deskProofMini,.deskBar')]
                .filter(e=>e.clientWidth&&e.scrollWidth>e.clientWidth+1)
                .map(e=>[e.className||e.tagName,e.scrollWidth,e.clientWidth])""")
            require(not bad, f'{where} {width}px overflow {bad}')
        page.set_viewport_size({'width':1360,'height':880})

    def connected(where):
        desk.wait_for()
        require(page.evaluate('!sheetDesk.example && sheetDesk.files.size===4'), where+' expected ordinary files')
        require(not entry.is_visible() and '虚构示例' not in desk.inner_text(), where+' wrong landing')
        if not baseline:
            proof.wait_for()
            require('已读 5 行' in proof.inner_text() and '虚构示例' not in proof.inner_text(), where+' missing proof')
            require(not any(v in proof.inner_text() for v in ('已接通微信','已核实来源')), where+' overclaim')
            layout(where)
        clean()

    def leave():
        button('断开并返回').click()
        entry.wait_for()
        ready()

    def native():
        target = entry.locator('.entryPanel') if baseline else zone
        target.scroll_into_view_if_needed()
        r = target.bounding_box()
        params = {'x': r['x']+r['width']/2, 'y':r['y']+r['height']/2}
        session = ctx.new_cdp_session(page)
        try:
            with TemporaryDirectory(prefix='synthetic-', dir=OUT) as folder:
                paths = []
                for name, value in TABLES.items():
                    file = Path(folder)/name
                    file.write_bytes(value.encode())
                    paths.append(str(file))
                for kind, selected in [('file',paths),('directory',[folder])]:
                    page.evaluate('()=>{dropTest.native=null;dropTest.nativePrevented=false}')
                    data = {'items':[], 'files':selected, 'dragOperationsMask':1}
                    try:
                        for event in ('dragEnter','dragOver','drop'):
                            session.send('Input.dispatchDragEvent', dict(params,type=event,data=data))
                    except BrowserError:
                        print(label, 'CDP dispatch unavailable', flush=True)
                        return
                    for _ in range(50):
                        if page.evaluate('dropTest.native!==null'):
                            break
                        page.wait_for_timeout(20)
                    kinds = page.evaluate('dropTest.native')
                    finish()
                    print(label, 'CDP', kind, 'handles', kinds, 'connected', active(), flush=True)
                    if baseline:
                        require(not active(), 'baseline already accepts a native drop')
                    elif active() or kinds == [kind]*len(selected):
                        connected('CDP '+kind)
                        leave()
                    else:
                        print('SKIP native',kind,'browser did not supply FileSystemHandles',flush=True)
                    target.scroll_into_view_if_needed()
                    r = target.bounding_box()
                    params.update(x=r['x']+r['width']/2, y=r['y']+r['height']/2)
                require(all((Path(folder)/k).read_bytes()==v.encode() for k,v in TABLES.items()), 'source changed')
        finally:
            session.detach()

    ready()
    # Exercise the pre-existing manual path as a positive control in both versions.
    picker.set_input_files(PAYLOAD)
    connected('manual')
    leave()
    if baseline:
        drag('four')
        page.wait_for_timeout(80)
        print(label, 'drop zone', zone.count(), 'synthetic drop consumed', snap()['prevented'],
              'connected', active(), flush=True)
        if not suffix or url.startswith('http:'):
            native()
        return bool(zone.count() and active())

    zone.wait_for()
    drag('outside')
    page.wait_for_timeout(90)
    outside=snap()
    require(outside['prevented'] and not any(outside[k] for k in ('opens','asked','files','bytes')), 'outside drop accessed files')
    ready()
    layout('open')
    if not suffix or url.startswith('http:'):
        native()
    for mode in ('duplicate','few','extra','wrong-name','file-folder','two-directories',
                 'denied','missing','renamed','rejected-item','mixed-demo'):
        drag(mode)
        finish()
        s = snap()
        require(s['over'] and s['prevented'], mode+' default action not cancelled')
        require(not active() and status.inner_text().strip(), mode+' silent failure or unsafe acceptance')
        if mode not in ('renamed','mixed-demo'):
            require(not s['files'] and not s['bytes'], mode+' opened invalid input')
        if mode=='missing':
            require(set(s['asked'])==set(TABLES) and all(n in status.inner_text() for n in list(TABLES)[::2]),
                    'incomplete missing summary')
        if mode=='denied':
            require(len(s['asked'])==1, 'continued after denial')
        if mode=='mixed-demo':
            require('混选' in status.inner_text(), 'wrong mixed source diagnostic')
        ready()
    print(label, 'invalid drops rejected',flush=True)
    for stage, shield in [('item',False),('handle',False),('file',True),('bytes',False)]:
        drag('late-'+stage)
        until('dropTest.state.pending',stage+' not held')
        cancel.wait_for()
        require(not picker.is_enabled(), 'selection still enabled during read')
        before=snap()
        if shield:
            button('遮屏').click()
            page.locator('#shield[open]').wait_for()
            require(not entry.is_visible() and not active(), 'shield failed')
            page.click('#resume')
            entry.wait_for()
        else:
            cancel.click()
        ready()
        note=entry.inner_text()
        page.evaluate('()=>dropTest.state.release()')
        page.wait_for_timeout(145)
        after=snap()
        require(all(after[k]==before[k] for k in ('asked','files','opens','bytes')),
                stage+' continued reading after cancellation')
        require(entry.inner_text()==note,stage+' stale callback changed welcome')
        ready()
    print(label,'late item/handle/file/bytes isolated',flush=True)
    for mode in ('directory','four','handles'):
        drag(mode)
        connected(mode)
        s=snap()
        require(s['prevented'] and s['over'], mode+' unhandled drop event')
        if mode=='directory':
            require(sorted(s['asked'])==sorted(TABLES) and sorted(s['files'])==sorted(TABLES),
                    'directory did not read exact four files')
        leave()
    print(label, 'PASS direct drop, manual choice, retry and disconnect', flush=True)
    return True


@contextmanager
def origin(file_mode):
    if file_mode:
        yield (Path.cwd() / 'Secretary.html').as_uri()
        return
    server = runpy.run_path(str(Path.cwd() / 'serve.py'))
    with server['LocalServer'](('127.0.0.1', 0), server['Viewer']) as srv:
        Thread(target=srv.serve_forever, daemon=True).start()
        try:
            yield f'http://127.0.0.1:{srv.server_port}/'
        finally:
            srv.shutdown()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--baseline',action='store_true')
    parser.add_argument('--file',action='store_true',help='Use native file: if supported by browser policy')
    args=parser.parse_args()
    baseline=args.baseline
    with origin(args.file) as url, sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=shutil.which('chromium'))
        events=[]
        results=[]
        try:
            for suffix in (('','#connect') if args.file else ('#connect',)):
                ctx=browser.new_context(viewport={'width':1360,'height':880},accept_downloads=False,
                                        service_workers='block')
                ctx.add_init_script(script=GUARD)
                page=ctx.new_page()
                page.set_default_timeout(4000)

                def guard(route):
                    if route.request.url.split('#')[0]==url and route.request.is_navigation_request():
                        route.continue_()
                    else:
                        events.append('blocked '+route.request.resource_type)
                        route.abort()

                ctx.route('**/*',guard)
                page.on('pageerror',lambda _:events.append('pageerror'))
                page.on('console',lambda msg:events.append('console') if msg.type=='error' else None)
                page.on('websocket',lambda _:events.append('websocket'))
                page.on('download',lambda _:events.append('download'))
                results.append(exercise(page,ctx,url,suffix,baseline))
                ctx.close()
        finally:
            browser.close()
            print('unexpected browser events',events,flush=True)
        require(not events, 'unexpected browser activity')
        if not all(results):
            raise SystemExit('FAIL: old entry lacks the drop zone and ignored four-file drops')


if __name__=='__main__':
    main()
