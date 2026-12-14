"""Synthetic tests of the actual offline browser CSV code. Add --browser for Chromium."""
import json
import runpy
import shutil
import subprocess
import sys
from pathlib import Path

root=Path(__file__).resolve().parent
html=(root/'Secretary.html').read_text(encoding='utf-8')
api=runpy.run_path(str(root/'tools'/'local_tables.py'))
panel=html.split('// LOCAL_CSV_CORE\n')[1].split('// END_LOCAL_CSV_PANEL')[0]
assert 'const localSheetNames='+json.dumps(api['FILES'],ensure_ascii=False)+';' in panel
assert 'const localSheetAliases='+json.dumps(api['ALIASES'],ensure_ascii=False,indent=1)+';' in panel
for name in ['SENSITIVE_HEADER','SENSITIVE_VALUE']:assert api[name].pattern in panel
assert not any(w in panel for w in ('innerHTML','fetch(','XMLHttpRequest','localStorage','indexedDB','sendBeacon','console.'))
assert "$('#wxLocal').onclick=localTablesGuide;" in html
checks=r"""
const assert=require('node:assert/strict');
const file=(role,bytes)=>Object.assign(new Blob([bytes]),{name:localSheetNames[role]});
const evidence=file('证据','\uFEFFconv_id,person_id,时间,原文,摘要,password\r\nC1,P1,2024-02-29 23:15:59,"寄""样,\r\n准备",寄样,隐藏\r\nC1,P9,2024-02-28,其他人,其他,\r\nC10,P1,2024-02-28,另一位,其他,\r\nC1,P1,2024-02-29,,后续事项,\r\nC1,P1,2024-02-29,验证码已过期,过滤,');
const people=file('人物','conv_id,person_id,称呼\nC1,P1,演示甲\nC10,P1,演示乙\nC1,P9,演示丙');
const groups=file('群分类','group_id|群名\nG1|组');
const monthly=file('月度',Buffer.from('\ufeff月份\t消息数\n2024-02\t5','utf16le'));
async function run(){
 const [e,p,g,m]=await Promise.all([evidence,people,groups,monthly].map(csvInspect));
 assert.equal(m.sep,'\t');assert.equal(g.sep,'|');assert.equal(m.encoding,'utf-16le');
 assert.deepEqual(csvCommon(e,p),['会话编号','人物编号']);
 assert.equal(csvBind(e,p,{'会话编号':'C1','人物编号':'unknown'}),null);
 assert.equal(csvBind(e,g,{'会话编号':'C1'}),null);
 assert.equal(csvDefault(e),'texts');
 async function find(t,col,q,bound=null,step=5){
  let a=[],last=null;
  for await(const page of csvPages(t,col,q,bound,()=>true,()=>{},step)){
   a.push(...page.batch);last=page;
  }
  assert(last.last);return [a,last];
 }
 for(const step of [1,2,3,5,19,131072]){
  const [hits,last]=await find(e,'texts','寄 准备',null,step);
  assert.equal(hits.length,1);assert.equal(hits[0].line,2);assert.equal(hits[0].column,'原文');
  assert.equal(hits[0].value,'寄"样,\r\n准备');assert.equal(last.records,5);
  const [matches]=await find(p,csvDefault(p),'',csvBind(e,p,hits[0].keys),step);
  assert.deepEqual(matches.map(x=>x.value),['演示甲']);
  const [linked,stats]=await find(e,'texts','',csvBind(p,e,matches[0].keys),step);
  assert.deepEqual(linked.map(x=>x.line),[2,6]);assert.equal(stats.held,1);
  assert.equal(linked[1].column,'摘要');
 }
 assert.equal((await find(e,'0','C1'))[0].length,4);
 assert.equal((await find(e,'2','2024-02-29'))[0].length,3);
 assert.equal((await find(e,'texts','寄 事项'))[0].length,0);
 assert.equal((await find(m,csvDefault(m),'2024'))[0][0].value,'2024-02');
 assert(!csvValidTime('2025-02-29 12:12:12'));
 assert.equal((await find(e,'2','2024-02-29 23:15:59'))[0].length,1);
 assert.equal(csvDefault(await csvInspect(file('证据','conv_id,未识别列\nC1,未知')),true),null);
 await assert.rejects(find(e,'5','隐藏'),SheetFault);
 await assert.rejects(find(e,'texts','验证码'),SheetFault);
 await assert.rejects(csvInspect(file('未知','x,y')),SheetFault);
 await assert.rejects(csvInspect(file('证据','m,m\n1,2')),SheetFault);
 const gb=await csvInspect(file('证据',Buffer.from('__GB__','hex')));
 assert.equal(gb.encoding,'gb18030');
 assert.equal((await find(gb,csvDefault(gb),'补充'))[0].length,1);
 for(const body of ['"未闭合,1','内容,1,2','"hi"x,1','x"y,1']){
  const bad=await csvInspect(file('证据','正文,编号\r\n'+body));
  await assert.rejects(find(bad,'0','内容'),SheetFault);
 }
 const large=await csvInspect(file('证据','正文,编号\n'+'分页,1\n'.repeat(45)));
 const pages=csvPages(large,'0','分页',null,()=>true,()=>{},7);
 for(const n of [20,20,5])assert.equal((await pages.next()).value.batch.length,n);
 let live=true;
 const cancelled=csvPages(large,'0','不匹配',null,()=>live,()=>{live=false},10);
 assert.equal((await cancelled.next()).done,true);
 await ui();
}
"""
# Minimal UI adapter. The optional browser run below verifies actual browser controls.
adapter=r"""
class Element {
 constructor(tag,text=''){this.tag=tag;this.textContent=text;this.kids=[];this.value='';this.isConnected=true}
 append(x){this.kids.push(x)}
 add(o){this.append(o)}
 get childElementCount(){return this.kids.length}
 replaceChildren(){for(const c of this.kids)c.isConnected=false;this.kids=[]}
 focus(){}
 select(){}
 scrollIntoView(){}
 setAttribute(k,v){this[k]=v}
}
class Option extends Element{constructor(t,v){super('option',t);this.value=v}}
class MutationObserver{observe(){}disconnect(){}}
function face(host,alias,photo){const el=node(host,'canvas',alias);el.photo=photo;return el}
function validPhoto(p){return p==='synthetic-photo'}
async function makePhoto(file){return file.stub}
const window=new EventTarget(),location={protocol:'file:',host:''},content=new Element('div');
const statusLine={},form={},$=k=>form[k]??=new Element('input');
let pauseEpoch=0,paused=false,db={},draftLink=null,tool={open:false,close(){this.open=false}};
function clearLink(){draftLink=null}
function confirm(){return false}
function openTool(){content.replaceChildren();tool.open=true}
function node(parent,tag,label,action){
 const x=new Element(tag,label);x.onclick=action;parent.append(x);return x
}
function all(root){return [root,...root.kids.flatMap(all)]}
const findEl=(tag,label)=>all(content).find(e=>e.tag===tag&&(!label||e.textContent===label));
const click=label=>findEl('button',label).onclick();
async function setup(){
 localTablesGuide();
 const input=findEl('input');
 input.files=[people,evidence,groups,monthly];await input.onchange();
 const q=all(content).find(e=>e.type==='search');q.value='准备';await click('搜索');
 const result=all(content).find(e=>e.tag==='details'&&e.ontoggle);result.open=true;result.ontoggle();
 assert(findEl('p','寄"样,\r\n准备'));
}
async function ui(){
 location.protocol='https:';location.host='example.invalid';localTablesGuide();assert(!findEl('input'));
 location.protocol='file:';location.host='';await setup();
 await click('查人物');assert(findEl('span','演示甲'));assert(!findEl('span','演示乙'));
 await click('返回上次查询');assert(findEl('span','寄"样, 准备'));
 window.dispatchEvent(new Event('secretarypause'));assert(!tool.open);assert(!findEl('input'));
 localTablesGuide();
 const wrong=findEl('input');wrong.files=[file('未知','x,y')];await wrong.onchange();
 assert(!all(content).some(e=>e.type==='search'));
 wrong.files=[evidence,evidence];await wrong.onchange();assert(!all(content).some(e=>e.type==='search'));
 window.dispatchEvent(new Event('pagehide'));assert(!tool.open);
 await setup();$('#task').value='已有草稿';await click('起草跟进提醒');
 assert.equal($('#task').value,'已有草稿');assert(tool.open);
 $('#task').value='';await click('起草跟进提醒');
 assert(!tool.open);assert.equal($('#task').value,'核对后续进展');assert.equal($('#when').value,'');
 assert($('#planner').open);assert(!findEl('input'));
}
run().then(()=>console.log('PASS sheet adapters, multi-byte chunks, privacy, paging, exact joins, reminder draft')).catch(e=>{console.error(e);process.exitCode=1});
"""
node=shutil.which('node')
if not node:raise RuntimeError('Node.js 18+ is required for the synthetic JS checks')
def run_checks(code,ui):
    subprocess.run([node,'-'],input=panel+code.replace('__GB__','正文;编号\n补充;1'.encode('gb18030').hex())+ui,encoding='utf-8',check=True)

if __name__=='__main__':run_checks(checks,adapter)

if __name__=='__main__' and '--browser' in sys.argv:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=shutil.which('chromium'))
        page=browser.new_page(viewport={'width':1000,'height':820})
        page.set_default_timeout(5000)
        requests=[];errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto((root/'Secretary.html').as_uri())
        page.wait_for_selector('#status:not(:empty)')
        page.on('request',lambda req:requests.append(req.url))
        page.click('#wxLocal')
        def sample(name,body):
            return dict(name=api['FILES'][name],mimeType='text/csv',buffer=body.encode())
        page.set_input_files('.localSheet input[type=file]',[
            sample('证据','conv_id,时间,原文\nC1,2024-02-01,核对样品\nC10,2024-02-02,无关\nC1,2024-04-01,改期'),
            sample('人物','conv_id,姓名\nC1,演示甲\nC10,演示乙')])
        def click(name):page.locator('.localSheet').get_by_role('button',name=name,exact=True).click()
        click('只查证据表数量')
        page.locator('.localSheet strong').filter(has_text='可查 3 行').wait_for()
        assert '核对样品' not in page.inner_text('.localSheet')
        page.fill('.localSheet input[type=search]','样品')
        click('搜索')
        page.get_by_text('核对样品',exact=True).click()
        click('查人物')
        page.get_by_text('演示甲',exact=True).wait_for()
        assert '演示乙' not in page.inner_text('.localSheet')
        click('返回上次查询')
        page.get_by_text('核对样品',exact=True).click()
        click('回顾这段往来')
        click('下次 2024-04-01')
        page.locator('.localSheet summary span').filter(has_text='改期').wait_for()
        assert '无关' not in page.inner_text('.localSheet')
        click('返回上次查询')
        page.locator('.sheetTrack').wait_for()
        click('返回上次查询')
        page.locator('.localSheet summary span').filter(has_text='核对样品').click()
        click('起草跟进提醒')
        page.wait_for_selector('#task')
        assert page.input_value('#task')=='核对后续进展' and not page.input_value('#when')
        assert not errors and not requests
        browser.close()
        print('PASS file-only Chromium search and draft')
