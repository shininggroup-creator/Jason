"""Synthetic tests of the actual offline browser CSV code. Add --browser for file mode or --local-browser for loopback Chromium."""
import json
import runpy
import shutil
import subprocess
import sys
from pathlib import Path

root=Path(__file__).resolve().parent
html=(root/'Secretary.html').read_text(encoding='utf-8')
api=runpy.run_path(str(root/'tools'/'local_tables.py'))
# A header that cannot be used in the desk must not pass the standalone checker.
def header_checks(source):
    return source[source.index('function csvIdentityColumns('):source.index('function csvShowPlan(')]
standalone=(root/'Check-Tables.html').read_text(encoding='utf-8')
def profile_checks(source):
    return source[source.index('function profileCounter('):source.index('function csvQualityIndex(')]
assert header_checks(standalone)==header_checks(html)
assert profile_checks(standalone)==profile_checks(html)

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

schema=r"""
const deviceVersion='V0.385',downloads=[];let lastNote='';
function downloadText(...args){downloads.push(args)}
function localReceipt(record,summary){lastNote=summary;openTool()}
async function runSchema(){
 const assert=require('node:assert/strict');
 const make=(name,text)=>Object.assign(new Blob([text]),{name:localSheetNames[name]});
 const info=(name,line)=>csvInspect(make(name,line),true);
 const e=await info('证据','conv_id,person_id,时间,is_me,chat_type,原文,密码,不应显示\nHIDE,1,2,3,4,5,6,7');
 const c=await info('人物','conv_id;person_id;称呼\n');
 const g=await info('群分类','conv_id|分类\n');
 const m=await info('月度','\ufeff月份\t数量\r\n');
 const map=rows=>new Map(rows.map(t=>[t.name,t]));
 const plan=(...rows)=>csvHeaderPlan(map(rows));
 const flags=(...rows)=>plan(...rows).checks.map(x=>x.ok);
 const full=plan(e,c,g,m);
 assert.deepEqual(flags(e,c,g,m),[true,true,true,true,true,true]);
 assert(!/不应显示|密码|HIDE|conv_id|person_id|\.csv|is_me/.test(JSON.stringify(full)));
 assert.deepEqual(flags(e),[true,true,true,false,false,false]);
 const bad=await info('人物','chat_id,person_id,称呼');
 assert.equal(flags(e,bad)[3],false);
 assert(plan(e,bad).checks[3].note.includes('列名不同'));
 const pair=await info('人物','conv_id,person_id,peer_id,称呼');
 assert.equal(flags(e,pair)[3],false);
 assert(plan(e,pair).cards[0].problems.some(note=>note.includes('2、3')));
 const wrong=await info('证据','conv_id,person_id,peer_id,日期,方向,原文');
 assert.deepEqual(flags(wrong,c,g,m),[true,false,true,false,true,true]);
 const brief=await info('证据','conv_id,时间,方向,摘要');
 assert(!flags(brief,c,g,m).some(Boolean));
 assert(plan(brief).cards[0].problems.some(v=>v.includes('摘要')));
 assert.deepEqual(flags(await info('证据','conv_id,日期,文本'),c,g,m),[false,false,true,false,true,false]);
 assert.deepEqual(flags(e,c,await info('群分类','room_id,分类'),await info('月度','月份,年月,数量')),[true,true,true,true,false,false]);
 const broken=make('证据',new Uint8Array([97,44,98,10,255,254]));
 assert.equal((await csvInspect(broken,true)).headers.length,2);
 for(const little of [true,false]){
  const v='\ufeff月份,数量\r\n',bytes=new Uint8Array(v.length*2+1),dv=new DataView(bytes.buffer);
  for(let i=0;i<v.length;i++)dv.setUint16(2*i,v.charCodeAt(i),little);
  bytes[bytes.length-1]=255;
  const wide=await info('月度',bytes);assert.equal(wide.roles['数量'],1);
  assert.equal(wide.encoding,little?'utf-16le':'utf-16be');
 }
 await assert.rejects(info('证据','a,b,b'),SheetFault);
 await assert.rejects(info('证据','a,'.repeat(40000)),SheetFault);
 const has=text=>all(content).some(x=>String(x.textContent).includes(text));
 const search=()=>all(content).some(x=>x.type==='search');
 const ok=()=>true,noop=()=>{};
 const header='conv_id,person_id,时间,is_me,chat_type,原文';
 const rows=[header,'DEMO-C,DEMO-P,2024-01-01,1,private,"HIDE\nsecond"','',
  'DEMO-C,DEMO-P,2024-01-02,0,group,HIDE',
  'R@chatroom,DEMO-P,2024-01-02,0,private,HIDE',
  'DEMO-C,DEMO-P,2024-02-30,1,private,HIDE',
  'DEMO-C,,2024-02-01,1,private,HIDE',
  'DEMO-C,DEMO-P,2024-03-01,?,private,HIDE',
  'DEMO-C,DEMO-P,2024-03-01,1,,HIDE',
  'DEMO-C,DEMO-P,2024-04-01,1,private,',
  'DEMO-C,DEMO-P,2024-05-01,0,private,验证码',
  'DEMO-C,DEMO-P,2024-06,0,private,HIDE'];
 const source=await info('证据',rows.join('\r\n'));
 const reference=await info('月度','月份,数量\n2024-01,3\n2024-02,2\n2024-03,1\n2024-03,1\n2024-04,0\n2024-07,3\nbad,1\n');
 const q=await csvQualityScan(source,reference,ok,noop);
 const {records,all:stats}=q.report;
 const month=key=>records.find(r=>r.month==='2024-'+key);
 assert.deepEqual(q.base,await csvAudit(source,ok,noop));
 assert.deepEqual(stats.counts,[1,1,1,2,1,1,1,1,1]);assert.equal(stats.total,10);
 assert.deepEqual(stats.lines[2],[6]);assert.deepEqual(stats.lines[3],[7,13]);
 assert(!/DEMO|chatroom|HIDE|验证码|second/.test(JSON.stringify(q)));
 assert.equal(month('01').comparison,'行数相同');
 assert.equal(month('02').delta,-1);assert.equal(month('04').delta,1);
 assert.equal(month('03').comparison,'月度值待核');
 assert.equal(month('05').comparison,'仅证据表');
 assert.equal(month('07').comparison,'仅月度表');
 assert.equal(records.find(r=>r.month==='日期未知').total,1);assert.equal(records.length,8);
 assert(q.report.note.includes('无法识别 1 行'));
 // Totals may agree across the two months while both months differ.
 const summarySpan=csvSpan(q.report);
 assert.deepEqual(summarySpan,{months:6,full:4,text:0,empty:2,unknown:1,unread:1,
  both:3,lower:1,higher:1,onlyEvidence:2,onlyMonthly:1,invalid:1,zero:0,notCompared:0,diff:2});
 const even=await csvQualityScan(await info('证据','时间,原文,文本,摘要\n2024-02-02,,文字,\n2024-04-02,[图片],图片另注,\n2024-04-12,,,【语音】\n2024-05-01,,,仅有摘要\n2024-05-04,验证码,不可回退,\n2024-05-05,\uFEFF,不可回退,\n2024-06-02,示例,通用,\n2024-06-03,,示例,\n不详,,示例,'),
  await info('月度','月份,数量\n2024-01,0\n2024-02,2\n2024-04,1\n2024-05,3\n2024-06,2'),ok,noop);
 assert.equal(even.report.records.find(r=>r.month==='2024-01').comparison,'月度为零');
 assert.deepEqual(csvSpan(even.report),{months:4,full:1,text:1,empty:2,unknown:1,unread:0,
  both:4,lower:1,higher:1,onlyEvidence:0,onlyMonthly:0,invalid:0,zero:1,notCompared:0,diff:2});
 assert(!/图片另注|示例|不可回退|仅有摘要|验证码/.test(JSON.stringify(even)));
 const balanced=csvMonthBalance(even.report);
 assert.equal(balanced.lowerRows,1);assert.equal(balanced.higherRows,1);
 assert.equal(balanced.equal,2);assert.equal(balanced.different,2);
 assert.equal(balanced.explicitZero,1);assert.equal(balanced.gaps,1);
 assert(balanced.oppositeDifferences&&csvMonthWarnings(balanced)[0].includes('各月仍有差异'));
 const separate=csvMonthBalance(q.report);
 assert.equal(separate.onlyMonthlyRows,3);assert.equal(separate.onlyEvidenceRows,2);
 assert.equal(separate.repeatedMonths,1);assert.equal(separate.badMonthRows,1);
 assert.deepEqual(csvMonthlyPositions.get(q.report).months.get('2024-03').lines,[4,5]);
 assert(!/2024|DEMO|HIDE|起始行/.test(JSON.stringify(separate)));
 const malformed=await csvQualityScan(source,await info('月度',
  '月份,数量,备注\r\n2024-01,5,"折行\r\n不导出"\r\n\r\n2024-01,6,说明\r\n2024-01-02,7,\r\n2024-01,36.3,\r\n2024-03,01,\r\n未知,0,\r\n2024-06,0,'),ok,noop);
 const mismatch=csvMonthBalance(malformed.report);
 const pos=csvMonthlyPositions.get(malformed.report);
 assert.equal(mismatch.repeatedMonths,1);assert.equal(mismatch.invalidCountRows,2);assert.equal(mismatch.dayRows,1);
 assert.equal(mismatch.invalidMonths,2);assert.equal(mismatch.badMonthRows,1);
 assert.equal(pos.months.get('2024-01').n,4);
 assert.deepEqual(pos.months.get('2024-01').lines,[2,5,6]);
 assert.equal(pos.months.get('2024-01').amountLine,7);
 assert.equal(pos.months.get('2024-01').dayLine,6);
 assert.deepEqual(pos.unread,[9]);
 assert(!/折行|不导出|2024|起始行/.test(JSON.stringify(mismatch)));
 assert.throws(()=>csvMonthBalance({...even.report,records:even.report.records.concat(even.report.records.find(r=>r.month==='2024-01'))}),SheetFault);
 console.log('PASS month deltas, opposite differences, gaps, repeated months, exact source starts, invalid date/count overlap and privacy');
 const noDates=await csvQualityScan(await info('证据','时间,文本\n日期缺失,演练'),null,ok,noop);
 assert(!csvSpan(noDates.report).months&&csvSpan(noDates.report).unknown===1);
 assert(csvSpanLines(csvSpan(noDates.report)).join('').includes('没有可比月份'));
 assert.throws(()=>csvSpan({...even.report,records:even.report.records.slice(2)}),SheetFault);
 assert.throws(()=>csvSpan({...even.report,rejected:'不可输出'}),SheetFault);
 const qc=async raw=>(await csvQualityScan(await info('证据',raw),null,ok,noop)).report.all;
 assert.deepEqual((await qc('时间,原文\n2024-01-02,HIDE')).counts,[0,0,0,0,1,0,0,0,0]);
 assert.equal((await qc('conv_id,日期,方向,摘要,是否群聊\nX,2024-02-29,我,HIDE,否')).counts[7],1);
 assert.equal((await qc(header+'\n'+(rows[7]+'\n').repeat(6))).lines[5].length,3);
 const partial=await csvQualityScan(source,await info('月度','月份,数量\n2024-01,3\n2024-02'),ok,noop);
 assert(partial.report.note.includes('无法完整读取'));
 assert(partial.report.records.every(r=>['日期未知','无从对照'].includes(r.comparison)));
 await assert.rejects(csvQualityScan(await info('证据',rows.join('\n')+'\nshort'),null,ok,noop),SheetFault);
 const longRef=await info('月度','月份,数量\n'+'2024-01,1\n'.repeat(15000));
 const longSource=await info('证据',header+'\n'+(rows[7]+'\n').repeat(5000));
 let current=true;
 assert.equal(await csvQualityScan(source,longRef,()=>current,()=>{current=false}),null);
 current=true;
 assert.equal(await csvQualityScan(longSource,null,()=>current,()=>{current=false}),null);
 localTablesGuide('schema');
 const both=findEl('input');both.files=[source.file,reference.file];await both.onchange();
 await click('进入本机四表查询');assert(!has('待核原因'));
 await click('只查证据表数量');assert(has('仅统计证据表')&&!has('仅月度表'));
 await click('核对证据表与月度表');
 assert(has('可核私聊 1 行')&&has('示例起始行 6')&&!has('HIDE')&&!has('DEMO-C'));
 assert(has('第 1 / 2 页'));await click('下一页月份');assert(has('第 2 / 2 页'));
 await click('上一页月份');await click('数量待核 · 6');
 assert(has('2024-02 · 行数不同')&&has('证据少 1 行')&&!has('行数相同'));
 await click('含待核记录 · 7');assert(!has('仅月度表'));
 await click('无可查文字 · 2');assert(has('2024-05 · 仅证据表')&&has('2024-04 · 行数不同')&&!has('2024-03 ·'));
 const pending=click('核对证据表与月度表');window.dispatchEvent(new Event('secretarypause'));await pending;
 assert(!has('可核私聊')&&!tool.open);
 const persons=await info('人物','conv_id,person_id,称呼\nCX,PX,SAME\nCY,PX,SAME\nCX,PZ,SAME\nCX,PZ,OTHER\nCZ,PW,NONE\n,N,EMPTY');
 const talks=await info('证据','person_id,conv_id,chat_type,原文\nPX,CX,private,"HIDE\nNEXT"\nPX,CY,private,HIDE\nPZ,CX,private,HIDE\nPA,CX,private,HIDE\nPQ,,private,HIDE\nPX,CY,group,HIDE\nPX,CY,,HIDE\nPX,CX,private,HIDE');
 const match=await csvProfileCheck(talks,persons,ok,noop);
 assert.deepEqual(match.people,{total:6,bad:1,repeated:2,single:3,linked:2,unused:1});
 assert.deepEqual(match.evidence,{total:8,group:1,unknown:1,bad:1,repeated:1,missing:0,conflict:1,matched:3});
 assert.deepEqual(match.examples.repeated,[5]);assert.deepEqual(match.examples.conflict,[6]);
 assert.deepEqual(match.examples.repeatedPerson,[4,5]);
 assert(!/SAME|OTHER|PX|CX|HIDE|NEXT|NONE/.test(JSON.stringify(match)));
 for(const line of ['conv_id,称呼','person_id,称呼','conv_id,peer_id,称呼','conv_id,person_id,peer_id,称呼']){
  const r=await info('人物',line);
  const keys={会话编号:'CX',人物编号:'PX'};
  assert.equal(csvBind(talks,r,keys),null);assert.equal(csvBind(r,talks,keys),null);
  await assert.rejects(csvProfileCheck(talks,r,ok,noop),SheetFault);
 }
 const small=await info('证据','conv_id,chat_type\nX,private');
 const only=await info('人物','conv_id,称呼\nX,SAME');
 const simple=await csvProfileCheck(small,only,ok,noop);
 assert(!simple.dual&&simple.people.linked===1);
 assert.equal(csvBind(small,persons,{会话编号:'X'}),null);
 assert.deepEqual(csvBind(small,only,{会话编号:'X'}),[[0,'X']]);
 const issue=await info('人物','conv_id,person_id,称呼\nCX,PX,SAME\nbad');
 await assert.rejects(csvProfileCheck(talks,issue,ok,noop),SheetFault);
 const invalid=await info('证据','conv_id,person_id,chat_type\nX,Y,private\nbad');
 await assert.rejects(csvProfileCheck(invalid,persons,ok,noop),SheetFault);
 let go=true;
 assert.equal(await csvProfileCheck(longSource,persons,()=>go,()=>{go=false}),null);
 const big=await info('人物','conv_id,person_id,称呼\n'+'CX,PX,SAME\n'.repeat(15000));
 go=true;
 assert.equal(await csvProfileCheck(talks,big,()=>go,()=>{go=false}),null);
 localTablesGuide('schema');
 const picked=findEl('input');picked.files=[persons.file,talks.file];await picked.onchange();
 await click('进入本机四表查询');await click('核对私聊与人物档案');
 assert(has('对应唯一档案 2 份')&&has('私聊对应多份档案 · 1 行')&&has('示例起始行 4、5'));
 assert(!has('SAME')&&!has('CX')&&!has('HIDE'));
 const later=click('核对私聊与人物档案');window.dispatchEvent(new Event('secretarypause'));await later;
 assert(!has('对应唯一档案')&&!tool.open);
 const validRows=[await info('人物','conv_id,person_id,称呼\nCX,PX,SECRETNAME'),
  await info('证据','conv_id,person_id,时间,is_me,chat_type,原文\nCX,PX,2024-01-02,1,private,"SECRETROW\nNEXT"\n\nCX,PX,2024-01-03,0,private,HIDE'),
  await info('月度','月份,数量\n2024-01,2'),
  await info('群分类','conv_id,分类\nGX,SECRETGROUP')];
 // Reuse the cross-type collision already in talks (CY/PX is both a group and a private conversation).
 const rooms=await info('群分类','conv_id,分类\nCY,SECRETGROUP');
 const checked=await joinLocalSheets(map([persons,talks,validRows[2],rooms]),ok,noop,true);
 const view=deskLinks.get(talks).positions;
 assert.deepEqual(view.read('conflict',0).rows,[{line:6,related:[2,4]}]);
 assert.deepEqual(view.read('repeated',0).rows,[{line:5,related:[4,5]}]);
 assert.deepEqual(view.read('unknown',0).rows,[{line:9,related:[]}]);
 assert.deepEqual(view.read('badEntry',0).rows,[{line:7,related:[]}]);
 assert.deepEqual(csvLinkIssues(checked).list.map(x=>x.code).sort(),['badEntry','conflict','repeated','unknown']);
 assert.equal(view.read('missing',0),null);
 assert.equal(view.locate('unknown',8),-1);
 assert.equal(view.locate('conflict',6),0);
 assert.equal(view.locate('repeated','5'),-1);
 assert(!/起始行|第 [0-9]+ 行|第[0-9]+行/.test(localSheetReceipt(checked).join('')));
 assert(localSheetReceipt(checked).join('').includes('会话相同但其他编号缺失或不一致 1 行'));
 const limited=csvIssueIndex(512);
 for(let i=2;i<521;i++)limited.add('unknown',i);
 assert.equal(limited.read('unknown',63).size,512);
 assert.equal(limited.locate('unknown',513),63);
 assert.equal(limited.read('unknown',64),null);
 assert.equal(limited.locate('unknown',514),-1);
 limited.clear();assert.equal(limited.read('unknown',0),null);
 const firstBatch=map([await info('人物','conv_id,person_id,称呼\nPX,,藏名'),
  await info('群分类','group_id,分类\nGX,分类甲'),validRows[2],
  await info('证据','conv_id,person_id,时间,会话类型,原文\nPX,Y1,2024-01-03,私聊,藏文\nGX,Y2,2024-01-04,群聊,其他')]);
 const partialId=await joinLocalSheets(firstBatch,ok,noop,true);
 const partialPositions=deskLinks.get(firstBatch.get('证据')).positions;
 assert.deepEqual(partialPositions.read('conflict',0).rows,[{line:2,related:[2]}]);
 assert.deepEqual(partialPositions.read('groupHeaders',0).rows,[{line:3,related:[]}]);
 assert.equal(csvLinkIssues(partialId).total,2);
 firstBatch.set('人物',await info('人物','chat_id,称呼\nPX,藏名'));
 const missingIds=await joinLocalSheets(firstBatch,ok,noop,true);
 assert.equal(deskLinks.get(firstBatch.get('证据')).positions.locate('personHeaders',2),0);
 assert.equal(csvLinkIssues(missingIds).total,2);
 assert.equal(checked.profiles.evidence.matched,3);
 assert.equal(checked.totals.groupMatch,1);
 assert.equal(checked.totals.unclear,1);
 assert(!/SAME|OTHER|PX|CX|CY|HIDE|NEXT|NONE|SECRETGROUP/.test(JSON.stringify(checked)+localSheetReceipt(checked).join('')));
 const rowsFor=async(t,bound=null,term='')=>{
  const hits=[];
  for await(const pg of csvPages(t,csvDefault(t),term,bound,ok,noop))hits.push(...pg.batch);
  return hits;
 };
 // Map only previously unrecognised columns. The physical header must
 // still match the file, and a corrected session has its own routing index.
 const custom=await info('证据','conv_id,person_id,时间,本人标志,群标志,CUSTOMBODY,摘要,msg_id,密码,发言人编号\nCX,PX,2024-01-02,1,0,"SYNTHROW\nNEXT",,X1,,\nCX,PX,2024-01-03,0,1,OTHER,,X2,,');
 const customProfile=await info('人物','chat_id,peer_id,CUSTOMNAME\nCX,PX,HIDE');
 const customRoom=await info('群分类','group_id,分类\nCX,SAME');
 const customMonth=await info('月度','记账月份,总记录\n2024-01,2');
 const rawFiles=map([custom,customProfile,customRoom,customMonth]);
 const edit=(name,role,index,flag=false)=>({name,role,index,flag});
 const selections=[edit('证据','方向',3,true),edit('证据','会话类型',4,true),edit('证据','文本',5),
   edit('人物','称呼',2),edit('月度','时间',0),edit('月度','数量',1)];
 assert.deepEqual(deskChoices(custom),[3,4,5]);
 for(const index of [0,1,2,6,7,8,9,-1,10,3.5,'4'])assert.throws(()=>deskMapTables(rawFiles,[edit('证据','文本',index)]),SheetFault);
 for(const role of ['正文','时间','来源行','__proto__','证据编号','会话编号'])assert.throws(()=>deskMapTables(rawFiles,[edit('证据',role,3)],true),SheetFault);
 assert.throws(()=>deskMapTables(rawFiles,[...selections,edit('证据','文本',4)]),SheetFault);
 assert.throws(()=>deskMapTables(rawFiles,[edit('证据','方向',3),edit('证据','会话类型',3)]),SheetFault);
 assert.throws(()=>deskMapTables(rawFiles,[edit('人物','称呼',2,true)]),SheetFault);
 const pre=deskMapTables(rawFiles,selections);
 assert(!csvCommon(pre.get('人物'),pre.get('证据')).length);
 assert.equal(csvHeaderPlan(pre).checks[4].ok,false);
 const fixed=deskMapTables(rawFiles,selections,true);
 assert(csvHeaderPlan(fixed).checks.every(item=>item.ok));
 const snapshot=csvColumnReport(rawFiles);
 assert.deepEqual(snapshot.map(x=>[x.table,x.field,x.code]),[
  ['证据','正文或文本','summaryOnly'],['证据','方向','missing'],['证据','会话类型','typeUnknown'],
  ['人物','称呼','missing'],['月度','时间','missing'],['月度','数量','missing'],
  ['人物','会话编号','identity'],['人物','人物编号','identity'],['群分类','会话编号','identity']]);
 assert(Object.isFrozen(snapshot)&&snapshot.every(x=>Object.isFrozen(x)));
 assert(!/CUSTOM|本人标志|群标志|CX|HIDE|peer_id|chat_id|password|2024|发言人编号/.test(JSON.stringify(snapshot)));
 assert.deepEqual(csvColumnReport(pre).map(d=>d.code),['identity','identity','identity']);
 assert.deepEqual(csvColumnReport(fixed),[]);
 {
  const v=new Map(rawFiles);
  v.set('证据',await info('证据','room_id,日期,is_me,原文,raw_text,evidence_id\nA,2024-02-02,1,,,E1'));
  v.set('人物',await info('人物','conv_id,称呼,person_id,evidence_id\nA,X,P1,E1'));
  const issues=csvColumnReport(v);
  assert(issues.some(i=>i.table==='证据'&&i.code==='idGap'));
  assert(issues.some(i=>i.table==='证据'&&i.code==='ambiguous'));
  assert(issues.some(i=>i.table==='证据'&&i.code==='groupKey'));
  assert(!issues.some(i=>i.table==='人物'&&i.code==='identity'));
  v.set('证据',await info('证据','conv_id,日期,is_me,原文,person_id,evidence_id,chat_type\nA,2024-02-02,1,示例,P1,E1,private'));
  assert(csvColumnReport(v).some(i=>i.table==='人物'&&i.code==='evidenceOnly'));
  v.set('人物',await info('人物','conv_id,称呼,peer_id,证据编号\nA,X,P1,E1'));
  assert(csvColumnReport(v).some(i=>i.code==='incompatible'&&i.field==='证据编号'));
 }
 console.log('PASS column guidance, missing and ambiguous roles, identity incompatibilities, group-only and evidence-only keys, remapping and privacy');
 assert.equal(custom.headers[5],'CUSTOMBODY');
 assert(!custom.roles['文本']&&!custom.sourceHeaders);
 const fixedE=fixed.get('证据'),fixedP=fixed.get('人物');
 assert.equal(fixedE.file,custom.file);
 assert.deepEqual(fixedE.sourceHeaders,custom.headers);
 assert.notEqual(fixedE.sourceHeaders,custom.headers);
 assert.throws(()=>deskMapTables(fixed,selections,true),SheetFault);
 const joined=await joinLocalSheets(fixed,ok,noop);
 assert.equal(joined.mapped,9);
 assert.equal(joined.profiles.evidence.matched,1);
 assert.equal(joined.totals.groupMatch,1);
 assert.equal(joined.totals.full,0);
 assert.equal(joined.totals.text,2);
 assert.equal(joined.report.records.find(x=>x.month==='2024-01').comparison,'行数相同');
 const slip=localSheetReceipt(joined).join('\n');
 assert(slip.includes('人工对齐 9 列')&&!/SYNTHROW|CUSTOM|HIDE|标志|CX|PX|OTHER|总记录/.test(slip+JSON.stringify(joined)));
 const guard=csvRecapBinding(fixedP,fixedE,{会话编号:'CX',人物编号:'PX'});
 assert(guard);
 assert.deepEqual((await rowsFor(fixedE,guard)).map(h=>[h.line,h.side]),[[2,'本人']]);
 assert.equal(csvRecapBinding(customProfile,fixedE,{会话编号:'CX',人物编号:'PX'}),null);
 const changed={...fixedE,file:make('证据',(await custom.file.text()).replace('CUSTOMBODY','DIFFERENT'))};
 await assert.rejects(rowsFor(changed,null,'NEXT'),/源表有变化/);
 const idOnly=await info('人物','业务代号,person_id,称呼\nCX,PX,HIDE');
 const ids=map([idOnly,custom,customRoom,customMonth]);
 assert.throws(()=>deskMapTables(ids,[edit('人物','会话编号',0)]),SheetFault);
 assert.equal(deskMapTables(ids,[edit('人物','会话编号',0)],true).get('人物').headers[0],'conv_id');
 const noPrivate=await info('人物','group_id,person_id,称呼');
 assert(!csvCommon(deskMapTables(map([noPrivate,custom,customRoom,customMonth]),[],true).get('人物'),custom).length);
 assert(!csvCommon(deskMapTables(map([pair,e,g,m]),[],true).get('人物'),e).length);
 const restored=deskMapTables(rawFiles);
 assert.equal((await joinLocalSheets(restored,ok,noop)).mapped,0);
 assert(!restored.get('证据').roles['文本']);
 assert.equal(await joinLocalSheets(deskMapTables(rawFiles,selections,true),()=>false,noop),null);

 // The same physical records remain searchable. A media token is not
 // counted as readable text, an observed work day or a new written reply.
 const mediaRows=[header+',摘要',
 'CX,PX,2024-01-01,1,private,"[图片] 说明\n另起一行",',
 'CX,PX,2024-01-02,0,private,[语音消息],附注',
 'CX,PX,2024-01-03,1,private, ［图片］ ,',
 'GX,,2024-02-04,0,group,【小视频】,',
 'CX,PX,2024-02-05,1,private,[文件],',
 'CX,PX,2024-02-06,1,private,验证码,',
 'CX,PX,2024-03-01,0,private,,[语音]',
 'CX,PX,2024-03-02,0,private,,普通摘要',
 'CX,PX,2024-03-03,1,private,,'];
 const mediaFile=await info('证据',mediaRows.join('\r\n'));
 const withMedia=await joinLocalSheets(map([mediaFile,validRows[0],validRows[2],validRows[3]]),ok,noop);
 const mt=withMedia.totals;
 assert.deepEqual(mt.media,{voice:2,image:1,video:1,file:1});
 assert.deepEqual([mt.full,mt.text,mt.summary,mt.held,mt.blank],[1,0,1,1,1]);
 assert.equal(withMedia.report.all.markers,5);
 assert.equal(withMedia.report.all.counts[0],1);
 assert.deepEqual(withMedia.report.all.markerLines,[4,5,6]);
 assert.deepEqual(withMedia.report.records.map(r=>[r.month,r.markers]),[['2024-03',1],['2024-02',2],['2024-01',2]]);
 const notes=localSheetReceipt(withMedia).join('\n');
 assert(notes.includes('媒体占位 5 行')&&notes.includes('1 / 9 行（11.1%）')&&notes.includes('8 / 8 行（100%）'));
 assert(!/附注|另起一行|普通摘要|CX|PX|GX|2024/.test(notes));
 const near=csvCoverageLines({totals:{full:9999,text:0},counts:{证据:10000}}).join('');
 assert(near.includes('99.9%')&&!near.includes('100%'));
 assert(csvCoverageLines({totals:{full:0,text:0},counts:{证据:0}})[0].includes('没有'));
 const hitsMedia=await rowsFor(mediaFile,null,'[语音消息]');
 assert.deepEqual(hitsMedia.map(h=>h.line),[4]);
 {
  // A transcript is a keyword-only hit tied to the first occupied cell.
  // Include a multiline transcript to check subsequent physical line numbers.
  const extra=['=隐藏词',' ＋隐藏词',' -隐藏词','＠隐藏词','\t隐藏词','验 证 码隐藏词',
   '隐藏词\u200b','隐藏词账户','隐藏词'+'字'.repeat(4000),'隐藏词'+'\u0660'.repeat(10),'[视频]','【语音】',''];
  const data=['[语音消息],附注,,"蓝盒\n样件"',' ,［语音］,,我明天发货',', ,【语音】,我已收到货款 AUD 50',
   '普通原句,[语音],,隐藏词',',[图片],[语音],隐藏词','验证码,[语音],,隐藏词','\ufeff,[语音],,隐藏词',
   '[语音] 说明,,,隐藏词',',,,隐藏词',...extra.map(v=>'[语音],,,'+v)];
  const voice=await info('证据',[header+',文本,摘要,voice_transcript,msg_id',
   ...data.map((row,i)=>'CX,PX,2024-01-02,1,private,'+row+',V'+i)].join('\r\n'));
  const files=map([voice,await info('人物','conv_id,person_id,称呼\nCX,PX,合成人物'),
   await info('月度','月份,数量\n2024-01,'+data.length),await info('群分类','conv_id,分类\nGX,合成分类')]);
  const search=async(t,col,term)=>{
   const rows=[];
   for await(const pg of csvPages(t,col,term,null,ok,noop,7))rows.push(...pg.batch);
   return rows;
  };
  assert(!voice.columns.includes(8)&&!deskChoices(voice).includes(8));
  await assert.rejects(search(voice,'8','隐藏词'),SheetFault);
  for(const name of Object.keys(localSheetNames)){
   const reserved=await info(name,'自定义,voice_transcript\n[语音],隐藏词');
   assert.deepEqual(deskChoices(reserved),[0]);
   await assert.rejects(search(reserved,'1','隐藏词'),SheetFault);
   if(name==='证据'){
    const tables=new Map(files).set(name,reserved);
    for(const role of ['文本','摘要','会话编号','人物编号'])
     assert.throws(()=>deskMapTables(tables,[edit(name,role,1)],true),SheetFault);
   }
  }
  const batch=await joinLocalSheets(files,ok,noop);
  const stats=await csvAudit(voice,ok,noop);
  assert.deepEqual([stats.voiceTranscripts,batch.totals.voiceTranscripts,batch.totals.media.voice],[3,3,3+extra.length]);
  assert.deepEqual([stats.full,stats.text,stats.summary,stats.visible],[2,0,0,2]);
  const row=await search(voice,'records','样件 蓝盒');
  assert.deepEqual(row.map(h=>[h.line,h.voiceMarker,h.value]),[[2,'[语音消息]','蓝盒\n样件']]);
  assert.deepEqual((await search(voice,'records','发货')).map(h=>h.line),[4]);
  assert.deepEqual((await search(voice,'records','货款')).map(h=>h.line),[5]);
  assert.deepEqual((await search(voice,'records','普通原句')).map(h=>h.line),[6]);
  assert.deepEqual((await search(voice,'records','[语音消息]')).map(h=>h.line),[2]);
  assert.deepEqual(await search(voice,'records','隐藏词'),[]);
  assert.deepEqual(await search(voice,'records','蓝盒 附注'),[]);
  assert.deepEqual(await rowsFor(voice,null,'蓝盒'),[]);
  assert.equal((await csvTopicStats(voice,'texts','蓝盒',null,ok,noop)).total,0);
  assert.equal((await csvScanPledges(voice,null,ok,noop)).rows.length,0);
  assert.equal((await csvScanCash(voice,null,ok,noop)).stats.count,0);
  const flow=await csvCheckFlow(files,batch,ok,noop);
  const details=csvCheckDetails(batch,flow,'命令行');
  assert.equal(details.receipt.coverage.voiceMarkers,3+extra.length);
  assert.equal(details.receipt.coverage.voiceTranscripts,3);
  assert(details.text.includes('可查语音转写 3 / '+(3+extra.length)+' 行'));
  assert(!/蓝盒|样件|发货|货款|CX|PX|隐藏词|voice_transcript|第 2 行/.test(JSON.stringify([details,localSheetReceipt(batch)])));
  for(const voiceTranscripts of [-1,.5,'隐藏词',4+extra.length])
   assert.throws(()=>csvCheckDetails({...batch,totals:{...batch.totals,voiceTranscripts}},flow,'命令行'),SheetFault);
  console.log('PASS keyword-only voice transcripts, physical sources, protected columns, privacy, counts and analysis isolation');
 }
 {
  // A conversation can occur on both sides of the desk. Only the row's
  // explicit kind and complete common identifiers can select a destination.
  const lines=['CA,PA,1,private','CA,PA,0,group','CB,PB,0,private','CA,,?,private',
   'CA,PA,?,unknown','GC,PA,0,group','CA,PX,0,group','CA,PX,0,private','CD,PD,?,private'];
  const source=await info('证据',['conv_id,person_id,is_me,chat_type,原文,voice_transcript',
   ...lines.map((s,i)=>s+',[语音],合成语句'+i)].join('\n'));
  const people=await info('人物','conv_id,person_id,称呼\nCA,PA,合成甲\nCB,PB,重复甲\nCB,PB,重复乙\nCD,PD,验证码');
  const rooms=await info('群分类','conv_id,person_id,群名,分类\nGC,PA,重名甲,一\nGC,PA,重名乙,二\nCA,PA,合成群,合成分类');
  const files=map([source,people,rooms,await info('月度','月份,数量\n2024-01,9')]);
  const hits=async()=>{
   const rows=[];
   for await(const page of csvPages(source,'records','合成语句',null,ok,noop))rows.push(...page.batch);
   return rows;
  };
  const [unlinked]=await hits();
  const batch=await joinLocalSheets(files,ok,noop);
  const rows=await hits();
  assert(csvVoiceTarget(files,unlinked).issue);
  assert.deepEqual(rows.slice(0,2).map(h=>[h.line,h.side]),[[2,'本人'],[3,'其他']]);
  assert.deepEqual(await csvVoiceProfile(files,rows[0],ok),{line:2,label:'合成甲'});
  assert.deepEqual(await csvVoiceProfile(files,rows[1],ok),{line:4,label:'合成群 · 合成分类'});
  assert.deepEqual(await csvVoiceProfile(files,rows[8],ok),{line:5,label:''});
  assert.equal(rows[8].side,'未知');
  const targets=rows.map(hit=>csvVoiceTarget(files,hit));
  assert.deepEqual(targets.map(t=>t.kind),['direct','group','direct','direct','unknown','group','group','direct','direct']);
  assert(!/CA|PA|PB|GC|合成群|合成甲|合成分类/.test(JSON.stringify([rows,targets])));
  const flow=await csvCheckFlow(files,batch,ok,noop);
  const handoff=csvCheckDetails(batch,flow,'本机页面');
  assert(!/\b(?:CA|PA|PB|GC)\b|合成|重复甲|第 \d+ 行/.test(JSON.stringify([handoff,localSheetReceipt(batch)])));
  for(const hit of rows.slice(2,8)){
   assert(csvVoiceTarget(files,hit).issue);
   await assert.rejects(csvVoiceProfile(files,hit,ok),SheetFault);
  }
  assert.equal(await csvVoiceProfile(files,rows[0],()=>false),null);
  await assert.rejects(csvVoiceProfile(files,{...rows[0]},ok),SheetFault);
  const other=new Map(files).set('人物',await info('人物','conv_id,person_id,称呼\nCA,PA,另一批'));
  await assert.rejects(csvVoiceProfile(other,rows[0],ok),SheetFault);
  // A disk edit need not replace the File object. Revalidate only the
  // matched record, including its direction and multi-byte source text.
  const disk=source.file,old=await disk.text();
  for(const [a,b] of [['CA,PA','CA,PX'],['PA,1','PA,0'],['语音','图片'],['语句0','语句9']]){
   const next=make('证据',old.replace(a,b));
   assert.equal(next.size,disk.size);
   disk.slice=(...args)=>next.slice(...args);
   await assert.rejects(csvVoiceProfile(files,rows[0],ok),SheetFault);
  }
  let touched=0;
  disk.slice=(start,end)=>{touched+=end-start;return Blob.prototype.slice.call(disk,start,end)};
  assert.equal((await csvVoiceProfile(files,rows[0],ok)).line,2);
  assert.equal(await csvVoiceReopen(files,rows[0],ok),'合成语句0');
  assert.equal(await csvVoiceReopen(files,rows[4],ok),'合成语句4');
  assert.equal(await csvVoiceReopen(files,rows[1],()=>false),null);
  await assert.rejects(csvVoiceReopen(files,{...rows[0]},ok),SheetFault);
  await assert.rejects(csvVoiceReopen(files,unlinked,ok),SheetFault);
  assert(touched>0&&touched<disk.size);
  delete disk.slice;
  const previous=people.file,pending=csvVoiceProfile(files,rows[0],ok);
  people.file=other.get('人物').file;
  await assert.rejects(pending,SheetFault);
  people.file=previous;
  await joinLocalSheets(files,ok,noop);
  await assert.rejects(csvVoiceProfile(files,rows[1],ok),SheetFault);
  console.log('PASS voice sources: exact kind, shared IDs, absent, conflicting or duplicate keys, masked label, stale batches');
 }
 {
  const people=await info('人物','conv_id,person_id,称呼,extra\nCA,PA,同名样例,甲\nCA,PB,同名样例,乙\nCB,PC,重复,丙\nCB,PC,重复,丁');
  const source=await info('证据','conv_id,person_id,时间,is_me,chat_type,原文,msg_id,extra,voice_transcript\r\n'+[
   'CA,PA,2025-10-01,1,private,[语音],A1,"甲\r\n乙",小盒蓝色样品',
   'CA,PB,2025-10-01,1,private,[语音],A2,丙,小盒蓝色另人',
   'CA,PA,2025-10-02,0,group,[语音],A3,丁,小盒蓝色群聊',
   'CA,PA,2025-10-02,0,private,小盒蓝色文字,A4,乙,小盒蓝色旁注',
   'CA,PA,2025-10-02,0,unknown,[语音],A5,丙,小盒蓝色不明',
   'CA,PA,2025-10-02,0,private,[语音],A6,丁,小盒蓝色确认',
   'CA,PA,2025-10-02,0,private,[语音],A7,丁,小盒蓝色验证码',
   'CA,PA,2025-10-02,0,private,[语音],A8,丁,小盒红色',
   'CB,PC,2025-10-02,0,private,[语音],A9,丁,小盒蓝色重复'].join('\r\n'));
  const files=map([source,people,await info('群分类','conv_id,群名\nCA,同名样例'),await info('月度','月份,数量\n2025-10,9')]);
  await joinLocalSheets(files,ok,noop);
  const find=async(t,col,word,scope)=>{
   const out=[];
   for await(const page of csvPages(t,col,word,scope,ok,noop,16))out.push(...page.batch);
   return out;
  };
  const [a,b]=await find(people,String(people.roles['称呼']),'同名');
  const scope=csvVoiceScope(files,people,a);
  const duplicateRef=csvRecapBinding(people,source,a.keys);
  const repeatedLines=[];
  assert.deepEqual(await csvCircleNames(source,people,[duplicateRef,duplicateRef],ok,noop,repeatedLines),['同名样例','同名样例']);
  assert.deepEqual(repeatedLines,[2,2]);
  assert(scope&&await csvVoiceScopeCheck(files,scope,ok));
  assert.equal(csvVoiceScope(files,people,{...a}),null);
  assert.equal(csvVoiceScope(files,people,(await find(people,String(people.roles['称呼']),'重复'))[0]),null);
  const hits=await find(source,'voiceOnly','小盒 蓝色',scope);
  assert.deepEqual(hits.map(h=>[h.line,h.value]),[[2,'小盒蓝色样品'],[8,'小盒蓝色确认']]);
  assert.deepEqual((await find(source,'voiceOnly','蓝色',csvVoiceScope(files,people,b))).map(h=>h.line),[4]);
  for(const input of [null,scope.slice(),csvBind(people,source,a.keys)])
   await assert.rejects(find(source,'voiceOnly','小盒',input),SheetFault);
  await assert.rejects(find(source,'voiceOnly',' ',scope),SheetFault);
  const raw=source.file,other=make('证据',(await raw.text()).replace('甲','己'));
  raw.slice=(...v)=>other.slice(...v);
  await assert.rejects(csvVoiceReopen(files,hits[0],ok),SheetFault);
  delete raw.slice;
  assert.equal(await csvVoiceReopen(files,hits[0],ok),'小盒蓝色样品');
  const names=people.file,edited=make('人物',(await names.text()).replace('甲','戊'));
  names.slice=(...v)=>edited.slice(...v);
  await assert.rejects(csvVoiceScopeCheck(files,scope,ok),SheetFault);
  delete names.slice;
  await joinLocalSheets(files,ok,noop);
  await assert.rejects(csvVoiceScopeCheck(files,scope,ok),SheetFault);
  console.log('PASS voice scope, same name and room, changed hidden column, keyword filtering and stale connections');
 }
 {
  // The follow-up is a pointer to two exact physical records. A transcript
  // cannot change a reply state, create a reminder or leave a receipt.
  const header='conv_id,person_id,时间,is_me,chat_type,原文,文本,msg_id,voice_transcript';
  const voice='XA,PA,2024-02-03,0,private,,[语音消息],V1,"蓝盒\n先看样件"';
  const ask='XA,PA,2024-02-02,1,private,单号 Q1 报价多少？,,M1,';
  async function probe(data=[voice,ask],extra='',connected=true){
   const t=await info('证据',[header,...data].join('\r\n'));
   const files=map([t,await info('人物','conv_id,person_id,称呼\nXA,PA,合成甲\nXA,PB,合成甲'+extra),
    await info('群分类','conv_id,群名\nXA,合成群'),await info('月度','月份,数量\n2024-02,2')]);
   const batch=connected&&await joinLocalSheets(files,ok,noop);
   const review=await csvReviewScan(t,null,ok,noop,null,true);
   return {t,files,batch,review,item:review.rows[0]};
  }
  const {t,files,batch,review,item}=await probe();
  // Duplicate at the opposite end of a full index page. Neither a later
  // timestamp nor hiding the other row through a profile filter can fix it.
  const ids=csvHintIds(t);
  const record=(msg,chat='XA')=>[chat,'','','','','','',msg,''];
  ids.add(record('V1'));
  for(let n=1;n<262144;n++)ids.add(record('S'+n));
  ids.add(record('V1'));ids.add(record('V1','XB'));
  const unique=ids.finish();
  assert(!unique(record('V1'))&&unique(record('V1','XB'))&&unique(record('S52'))&&!unique(record('unseen')));
  assert.deepEqual(item.mediaHint,{line:2,date:'2024-02-03',kind:'语音'});
  const read=(row=item,live=ok)=>csvHintRead(files,t,row,live,noop);
  assert.equal(csvHintCanRead(files,t,item),true);
  assert.equal(item.line,4);
  const before=JSON.stringify(review);
  const expected={line:2,date:'2024-02-03',side:'其他',value:'蓝盒\n先看样件'};
  assert.deepEqual(await read(),expected);
  assert.equal(await read(item,()=>false),null);
  assert.equal(csvHintCanRead(files,t,{...item}),false);
  await assert.rejects(read({...item}),SheetFault);
  const hint=item.mediaHint;
  item.mediaHint={...hint};
  assert(!csvHintCanRead(files,t,item));
  item.mediaHint=hint;
  for(const [obj,key,bad] of [[hint,'date','2024-02-04'],[hint,'line',9],[item,'side','其他'],[item,'line',5]]){
   const prev=obj[key];obj[key]=bad;
   assert(!csvHintCanRead(files,t,item));
   await assert.rejects(read(),SheetFault);
   obj[key]=prev;
  }
  assert.equal(csvReminderPlan(item,true),null);
  assert.equal(csvPocketSubject(item),'');
  assert.equal(csvReplyState(item),'需手动核对');
  assert.equal(JSON.stringify(review),before);
  const circle=await csvCircleScan(t,null,ok,noop,'2024-02-05');
  const ref=csvCircleFocus(t,circle,circle.entries[0],'手动核实').row;
  const scope=circle.bindings.get(circle.entries[0]);
  const contact=await csvContactScan(t,scope,ok,noop,'2024-02-05');
  assert.deepEqual(await read(ref),expected);
  assert.deepEqual(await read(contact.asks.rows[0]),expected);
  const flow=await csvCheckFlow(files,batch,ok,noop);
  assert(!/XA|PA|Q1|先看样件|蓝盒|V1|M1|合成甲/.test(JSON.stringify([review,circle,contact.asks,csvCheckDetails(batch,flow,'本机页面')])));
  const reverse=await probe([ask.replace(',1,',',0,'),voice.replace(',0,',',1,')]);
  assert.equal((await csvHintRead(reverse.files,reverse.t,reverse.item,ok,noop)).side,'本人');
  const late=await probe([ask.replace('02-02','02-02 09:00'),voice.replace('02-03','02-02 10:00')]);
  assert(csvHintCanRead(late.files,late.t,late.item));
  const clip=(clock,id)=>voice.replace('02-03','02-03 '+clock).replace('V1',id);
  const mixed=[clip('10:30','V1'),clip('10:30:10','V2'),clip('10:30:15','V3')];
  for(const data of [[ask,voice.replace('V1','')],[ask.replace('M1',''),voice],
     [ask,clip('10:30','V1'),clip('10:35','V1')],[ask,voice,voice.replace('private','group')],
     [ask,voice,ask.replace('M1','V1').replace('单号 Q1 报价多少？','无关文字')],
     [ask,...mixed],[ask,...mixed.slice().reverse()]]){
   const x=await probe(data);
   assert(!csvHintCanRead(x.files,x.t,x.item));
  }
  for(const records of [mixed,mixed.slice().reverse()]){
   const x=await probe([ask,...records,clip('10:31:00','V4'),voice.replace('XA','XB').replace('V1','V4')]);
   assert(csvHintCanRead(x.files,x.t,x.item));
  }
  for(const bad of [voice.replace('XA','XB'),voice.replace('PA','PB'),voice.replace('private','group'),
    voice.replace('private','unknown'),voice.replace(',0,',',1,'),voice.replace(',0,',',?,'),
    voice.replace('02-03','02-02'),voice.replace('V1','M1'),voice.replace('语音','图片'),voice.replace('蓝盒','验证码'),
    voice.replace('蓝盒','+蓝盒'),voice.replace('蓝盒\n先看样件',''),voice.replace('蓝盒\n先看样件','[语音]')]){
   const x=await probe([ask,bad]);
   assert(!csvHintCanRead(x.files,x.t,x.item));
   await assert.rejects(csvHintRead(x.files,x.t,x.item,ok,noop),SheetFault);
  }
  for(const x of [await probe(undefined,'\nXA,PA,合成乙'),await probe(undefined,'',false),
    await probe([ask,voice,voice.replace('V1','V2')])])assert(!csvHintCanRead(x.files,x.t,x.item));
  const disk=t.file,body=await disk.text();
  for(const [a,b] of [['蓝盒','红盒'],['语音','图片'],['Q1','Q2'],['报价','单价'],['M1','M2'],['V1','V2'],
    ['02-02','02-01'],['02-03','02-04'],['XA,PA','XA,PB'],[',0,',',1,'],[',1,',',0,']]){
   const next=make('证据',body.replace(a,b));
   assert.equal(next.size,disk.size);
   disk.slice=(...args)=>next.slice(...args);
   await assert.rejects(read(),SheetFault);
  }
  let bytes=0;
  disk.slice=(a,b)=>{bytes+=b-a;return Blob.prototype.slice.call(disk,a,b)};
  assert.deepEqual(await read(),expected);
  assert.equal(bytes,new TextEncoder().encode(voice+ask).byteLength);
  delete disk.slice;
  const other=new Map(files).set('人物',reverse.files.get('人物'));
  assert(!csvHintCanRead(other,t,item));
  await assert.rejects(csvHintRead(other,t,item,ok,noop),SheetFault);
  await joinLocalSheets(files,ok,noop);
  assert(!csvHintCanRead(files,t,item));
  await assert.rejects(read(),SheetFault);
  console.log('PASS read-only question voice pointers, exact two-row reread, scope, chronology, cancellations and changes');
 }
 const scoped=csvRecapBinding(validRows[0],mediaFile,{会话编号:'CX',人物编号:'PX'});
 const contactMedia=await csvContactScan(mediaFile,scoped,ok,noop);
 assert.equal(contactMedia.stats.usable,1);
 const monthsMedia=await csvMonthReview(mediaFile,null,null,false,ok,noop);
 assert.equal(monthsMedia.months.get('2024-01').days,1);
 assert.equal(monthsMedia.months.get('2024-02').days,0);
 const afterMedia=await csvCircleScan(mediaFile,null,ok,noop,'2024-04-01');
 assert.equal(afterMedia.asOf,'2024-01-01');
 const testArea=new Element('div');
 csvQualityView(testArea,withMedia.report,ok,node);
 const markerButton=all(testArea).find(x=>String(x.textContent).includes('含媒体占位'));
 assert(markerButton);markerButton.onclick();
 assert(all(testArea).some(x=>String(x.textContent).includes('证据表起始行示例 4、5')));
 // Cancellation by the other party holds the promise even when the
 // conversation contains many unrelated orders or an identical group ID.
 {
  const check=async (more,notes=false)=>{
   const e=await info('证据',['conv_id,person_id,时间,is_me,chat_type,原文,msg_id',
    'A,PA,2024-02-02 11:00,1,private,单号 Q7 我明天发货,X1',...more]
    .map((s,i)=>notes?s+(i?',note'+i:',附注'):s).join('\n'));
   const set=map([e,await info('人物','conv_id,person_id,称呼\nA,PA,合成甲'),
    await info('群分类','conv_id,群名\nA,合成群'),await info('月度','月份,数量\n2024-02,2')]);
   await joinLocalSheets(set,ok,noop);
   const data=await csvCircleScan(e,null,ok,noop,'2024-02-25');
   const review=await csvScanPledges(e,null,ok,noop);
   const r=review.rows.find(v=>v.line===2);
   return {e,r,picks:csvCircleRecent(e,data).get('我这边')};
  };
  const stop='A,PA,2024-02-03,0,private,单号 Q7 订单取消了,X2';
  const blocked=await check([stop]);
  assert.equal(blocked.picks.length,0);
  assert.equal(blocked.r.reason,'同单有取消表述，需核实');
  assert.equal(csvReminderPlan(blocked.r,false),null);
  const hits=await csvReviewSources(blocked.e,null,[blocked.r.cancelHint],ok,noop,true);
  assert.deepEqual(hits.map(h=>h.line),[3]);
  assert.equal(hits[0].value,'单号 Q7 订单取消了');
  // The cancellation may be from the other speaker. Verify both
  // statements before showing either one, using only their byte ranges.
  const scope=csvRecapBinding(blocked.e,blocked.e,csvCircleKeys(blocked.e,[
   [blocked.e.roles['会话编号'],'A'],[blocked.e.roles['人物编号'],'PA']]));
  const person=await csvContactScan(blocked.e,scope,ok,noop);
  const [claim]=person.pledges.rows,origin=blocked.e.file;
  const readClaim=(live=ok)=>csvContactSources(blocked.e,scope,[claim],live,noop,false);
  const parts=[];
  origin.slice=(a,b)=>{parts.push([a,b]);return Blob.prototype.slice.call(origin,a,b)};
  const pair=await readClaim();
  assert.equal(pair.hits[0].line,2);
  assert.equal(pair.cancel[0].value,'单号 Q7 订单取消了');
  assert.equal(parts.length,2);
  assert(parts.every(([a,b])=>a>0&&b-a<origin.size));
  assert.equal(await readClaim(()=>false),null);
  const clue=claim.cancelHint;
  claim.cancelHint=null;await assert.rejects(readClaim(),SheetFault);claim.cancelHint=clue;
  const wrongOrder=make('证据',(await origin.text()).replace('Q7 订单','Q8 订单'));
  origin.slice=(a,b)=>wrongOrder.slice(a,b);
  await assert.rejects(readClaim(),SheetFault);
  delete origin.slice;
  assert.equal(await csvReviewSources(blocked.e,null,[blocked.r.cancelHint],()=>false,noop,true),null);
  const multi=await check(Array.from({length:7},(_,i)=>
   'A,PA,2024-02-0'+(i+3)+',1,private,单号 Q7 我改到明天发货,R'+i));
  const more=await csvContactScan(multi.e,scope,ok,noop);
  const main=more.pledges.rows[0];
  assert.equal(main.later.length,7);
  for(const list of [main.later.slice(-5),main.later.slice(0,2)]){
   const found=await csvContactSources(multi.e,scope,[main,...list],ok,noop,false);
   assert.deepEqual(found.hits.map(h=>h.line),[2,...list.map(r=>r.line)]);
  }
  await assert.rejects(csvContactSources(multi.e,scope,[main,...main.later],ok,noop,false),SheetFault);
  const gap=await check(['A,PA,,1,private,单号 Q7 我改到明天发货,R1'],true);
  const uncertain=await csvContactScan(gap.e,scope,ok,noop);
  const first=uncertain.pledges.rows[0];
  assert.equal(first.checkLines[0].reason,'日期待核');
  const checked=await csvContactSources(gap.e,scope,[first],ok,noop,false);
  assert.equal(csvGapReading.get(checked.hits[0])[0].line,3);
  const saved=await gap.e.file.text();
  for(const value of ['note1','note2']){
   const other=make('证据',saved.replace(value,'other'));
   gap.e.file.slice=(a,b)=>other.slice(a,b);
   await assert.rejects(csvContactSources(gap.e,scope,[first],ok,noop,false),SheetFault);
  }
  delete gap.e.file.slice;
  const mixed=await check([stop.replace('Q7','q7')]);
  assert.equal(mixed.picks.length,0);
  assert.equal(mixed.r.reason,'单号大小写不一致，需核实');
  assert.equal(csvReminderPlan(mixed.r,false),null);
  assert.equal((await check([stop.replace('02-03','02-02')])).r.cancelHint.line,3);
  assert.equal((await check([stop,stop.replace('02-03','02-01')])).r.cancelHint.line,3);
  for(const line of [stop.replace('02-03','02-02 10:00'),stop.replace('PA','PB'),stop.replace('A,PA','B,PA'),
   stop.replace('private','group'),stop.replace('Q7','Q8'),stop.replace('取消了','取消了吗？')]){
   const x=await check([line,'A,PA,2024-02-04,0,private,合成问候,X3']);
   assert(!x.r.reason);
   assert.equal(x.picks.length,1);
  }
  await assert.rejects(csvReviewSources(mixed.e,null,[blocked.r.cancelHint],ok,noop,true),SheetFault);
 }
 // A dated shortlist uses verified, complete private joins. A mix of
 // old and new orders in the same conversation cannot hide recent work.
 {
  const peeps=['conv_id,person_id,称呼',...Array.from('ABCDEFGHIJKLMN',k=>k+',P'+k+',合成同名'),'K,PK,冲突档案'];
  const rows=['conv_id,person_id,时间,is_me,chat_type,原文,msg_id',
   'A,PA,2019-01-02,0,private,单号 OLD9 报价多少？,S01',
   'A,PA,2024-01-31,0,private,单号 A2 报价多少？,S02',
   'A,PA,2024-02-08,1,private,单号 A2 我查一下,S03',
   'B,PB,2024-01-30,0,private,单号 B2 报价多少？,S04',
   'C,PC,2024-02-13,1,private,单号 C1 我改到明天发货,S05',
   'C,PC,2024-01-10,1,private,单号 C1 我明天发货,S06',
   'C,PC,2024-02-07,0,private,单号 C3 有库存吗？,S07',
   'D,PD,2024-02-12,0,private,单号 D4 我明天发货,S08',
   'E,PE,2024-02-19,1,private,单号 E5 有库存吗？,S09',
   'F,PF,2024-02-20,1,private,单号 F6 我明天发货,S10',
   'F,PF,2024-02-22,1,private,单号 F6 我已发货,S11',
   'G,PG,2024-02-18,0,private,单号 G7 我明天发货,S12',
   'G,PG,2024-02-19,0,private,单号 G7 我取消了发货,S13',
   'H,PH,2024-02-18,0,private,单号 H8 报价多少？,S14',
   'H,PH,2024-02-19,1,private,[语音消息],S15',
   'I,PI,2024-02-04,0,private,什么时候发货？,S16',
   'I,PI,2024-02-22,1,private,我明天发货,S17',
   'J,PJ,2024-02-23,0,private,单号 J9 有库存吗？,S18',
   'J,PJ,2024-02-23,1,private,单号 J9 有库存,S19',
   'K,PK,2024-02-24,0,private,单号 K1 有库存吗？,S20',
   'L,XX,2024-02-24,1,private,单号 L5 我明天发货,S21',
   'L,PL,2024-02-26,0,group,单号 L7 有库存吗？,S22',
   'M,PM,2024-02-24,0,private,单号 M1 什么时候发货？,S23',
   'M,PM,2024-02-25,1,private,单号 M1 我2024-03-20发货,S24',
   'N,PN,2024-02-29,1,private,单号 N2 我明天发货,S25',
   'N,PN,2024-03-10,0,group,单号 N3 有库存吗？,S26'];
  const e=await info('证据',rows.join('\n'));
  const kit=map([e,await info('人物',peeps.join('\n')),await info('群分类','conv_id,群名\nL,示例群'),await info('月度','月份,数量\n2024-02,21')]);
  await joinLocalSheets(kit,ok,noop);
  const data=await csvCircleScan(e,null,ok,noop,'2025-02-28');
  assert.equal(data.asOf,'2024-02-29');assert.equal(data.since,'2024-01-31');
  const picks=csvCircleRecent(e,data);
  const mine=picks.get('我这边'),other=picks.get('等对方'),manual=picks.get('无单号');
  assert.deepEqual(mine.map(v=>[v.line,v.date,v.labels[0]]),[[7,'2024-02-14','我的约期'],[3,'2024-01-31','对方问过的']]);
  assert.deepEqual(other.map(v=>v.line),[9,10]);
  assert.deepEqual(manual.map(v=>v.line),[18]);
  assert(!/PA|A2|OLD|S02|报价|合成/.test(JSON.stringify([...picks])));
  const read=(item,on=ok)=>csvCircleRead(e,data,item.p,item.labels[0],on,noop);
  assert.deepEqual((await read(mine[0])).hits.map(h=>h.line),[7,6]);
  assert.deepEqual((await read(mine[1])).hits.map(h=>h.line),[3,4]);
  assert.deepEqual((await read(other[0])).hits.map(h=>h.line),[9]);
  assert.equal(await read(other[1],()=>false),null);
  const hand=await read(manual[0]);
  assert.equal(csvReminderPlan(hand.row,false),null);assert.equal(hand.hits.length,1);
  assert.equal((await csvTrack(e,hand.hits[0],ok,noop)).before,'2024-02-04');
  const expired=await info('证据',rows.join('\n'));
  assert([...csvCircleRecent(expired,data).values()].every(v=>!v.length));
  assert.equal(csvCircleFocus(e,data,mine[1].p,'需回看').row.line,2);
  const bare=await csvCircleScan(expired,null,ok,noop,'2025-02-28');
  assert([...csvCircleRecent(expired,bare).values()].every(v=>!v.length));
 }
 // A dated media marker before a new promise cannot conceal it. Later
 // media still requires manual review even when there is a transcript.
 {
  const header='conv_id,person_id,时间,is_me,chat_type,原文,msg_id,voice_transcript,extra';
  const pledge='C,P,2025-02-07,1,private,单号 Q7 我明天发货,X1,,a';
  const marker='C,P,2025-02-04,0,private,[语音消息],M2,虚构语音样品,b';
  const other=marker.replace('02-04','02-09');
  async function audit(rows,person='C,P,虚构同名'){
   const e=await info('证据',[header,...rows,'A,B,2025-02-15,1,private,表内截止,X9,,c'].join('\r\n'));
   const files=map([e,await info('人物','conv_id,person_id,称呼\n'+person+'\nA,B,虚构同名'),
    await info('群分类','conv_id,群名\nC,虚构群'),await info('月度','月份,数量\n2025-02,'+(rows.length+1))]);
   await joinLocalSheets(files,ok,noop);
   const data=await csvCircleScan(e,null,ok,noop,'2025-03-01');
   const groups=csvCircleRecent(e,data);
   return {files,e,data,groups,mine:groups.get('我这边'),held:groups.get('媒体待核')||[]};
  }
  const early=await audit([pledge,marker,other.replace('private','group')]);
  assert.deepEqual(early.mine.map(v=>v.date),['2025-02-08']);
  assert.equal(early.held.length,0);
  assert.equal(early.mine[0].p.gap,null);
  assert.equal(early.mine[0].p.uncertain,true);
  assert.equal(csvCircleList(early.data,90,'约期已到').list.length,1);
  const theirs=await audit([marker,pledge.replace(',1,private',',0,private')]);
  assert.equal(theirs.groups.get('等对方')[0].date,'2025-02-08');
  for(const issue of [marker.replace('02-04','02-07'),other,other.replace('语音消息','视频'),other.replace('语音消息','图片')]){
   const {mine,held,data,e,files}=await audit([issue,pledge,marker.replace('M2','M1')]);
   assert.equal(mine.length,0);assert.equal(held.length,1);
   assert.equal(held[0].date,'2025-02-08');
   const p=held[0].p;
   assert.equal(p.mineDue+p.theirDue,0);
   assert.equal(csvCircleList(data,90,'手动核实').list.length,1);
   assert(!JSON.stringify(held).includes('虚构语音样品'));
   const result=await csvCircleRead(e,data,p,'媒体待核',ok,noop);
   assert.equal(result.hits[0].line,3);
   const read=(current=ok)=>csvPromiseMediaRead(e,data,p,result.row,current);
   const media=await read();
   assert.equal(media.line,2);assert.equal(media.voice,issue.includes('[语音消息]'));
   assert(!JSON.stringify(media).includes('虚构语音样品'));
   assert.equal(await read(()=>false),null);
   if(media.voice){
    const reveal=()=>csvPromiseMediaRead(e,data,p,result.row,ok,files);
    assert.equal((await reveal()).value,'虚构语音样品');
    const f=e.file,original=f.slice.bind(f);
    f.slice=(a,b)=>a>1?new Blob([issue.replace(',b',',x')]):original(a,b);
    await assert.rejects(reveal,SheetFault);
    f.slice=original;
    files.get('人物').file=make('人物','换表');
    await assert.rejects(reveal,SheetFault);
   }
  }
  const changed=await audit([pledge,other,'C,P,2025-02-11,1,private,单号 Q7 我改到明天发货,R1,,a']);
  assert.equal(changed.held[0].date,'2025-02-12');
  for(const marker2 of [other.replace('M2','X1'),other.replace('虚构语音样品','=不显示'),other.replace('M2','')]){
   const {e,data,held,files}=await audit([pledge,marker2]);
   const p=held[0].p,entry=await csvCircleRead(e,data,p,'媒体待核',ok,noop);
   assert.equal((await csvPromiseMediaRead(e,data,p,entry.row,ok)).voice,false);
   await assert.rejects(csvPromiseMediaRead(e,data,p,entry.row,ok,files),SheetFault);
  }
  const mixedZone=await audit([pledge,marker.replace('02-04','02-04T10:00:00+10:00')]);
  assert.equal(mixedZone.mine.length+mixedZone.held.length,0);
  const untimed=await audit([pledge,other.replace('02-09','02-07').replace('语音消息','文件')]);
  assert.equal(untimed.held[0].date,'2025-02-08');
  const noLeak=await audit([pledge,other.replace('C,P,','C,Q,')],'C,P,同名甲\nC,Q,同名甲');
  assert.equal(noLeak.mine.length,1);assert.equal(noLeak.held.length,0);
  for(const extra of ['我已发货','我取消了发货']){
   const cleared=await audit([pledge,other,'C,P,2025-02-11,1,private,单号 Q7 '+extra+',R2,,a']);
   assert.equal(cleared.mine.length+cleared.held.length,0);
  }
  for(const extra of [marker.replace('2025-02-04',''),marker.replace(',0,private',',,private'),
      marker.replace('2025-02-04','2029-01-01'),marker.replace('[语音消息]',''),
      marker.replace('[语音消息]','验证码'),marker.replace('C,P,','C,,')]){
   const blocked=await audit([marker,pledge,extra]);
   assert.equal(blocked.mine.length+blocked.held.length,0);
  }
  const conflict=await audit([marker,pledge],'C,P,同名甲\nC,P,同名乙');
  assert.equal(conflict.mine.length+conflict.held.length,0);
  console.log('PASS old media, unresolved media lane, one source, exact joins, transcript safety and overrides');
 }
 // Exercise the actual five read paths, not just the header plan.
 const flowSheets=map([await info('月度','月份,数量\n2024-02,4'),
  await info('人物','conv_id,person_id,称呼\nA1,P1,样例档案\nA2,P2,样例档案'),
  await info('群分类','conv_id,群名\nA1,测试群'),
  await info('证据','conv_id,person_id,时间,is_me,chat_type,原文,msg_id\nA1,P1,2024-02-03,0,private,[语音消息],V1\nA1,P1,2024-02-02,1,private,单号 Q1 报价多少？,M1\nA1,P1,2024-02-03,0,group,仅群有的词,V2\nA2,P2,2024-02-04,0,private,另一个同名人,V3')]);
 // Line endings, quoted newlines, GB18030, and wide characters can all
 // straddle a chunk. A click reads only the chosen record in the current CSV.
 {
  const sampleTable="conv_id,person_id,时间,is_me,chat_type,原文,文本,msg_id\r\nA1,P1,2024-02-01,1,private,[图片],禁止替代,X1\r\n\r\nA1,P1,2024-02-01,1,private,验证码,禁止替代,X2\nG0@chatroom,P1,2024-02-01,0,private,类型冲突,,X3\rA1,P1,2024-02-01,0,private,\"跨行🌱\r\n\"\"甲\"\"\",,X4\r\nA1,P1,2024-02-02,1,private,,私聊文字,X5\nA1,,2024-02-01,0,group,群首条,,X6\r\nA1,P1,2024-02-01,1,private,后续内容,,X7\r\nA1,,2024-02-01,0,group,,群文字,X8";
  const wide=little=>{
   const str='\ufeff'+sampleTable,buf=new ArrayBuffer(str.length*2),view=new DataView(buf);
   for(let i=0;i<str.length;i++)view.setUint16(i*2,str.charCodeAt(i),little);
   return buf;
  };
  const encodings=[
   ['utf-8',sampleTable],['utf-8','\ufeff'+sampleTable],
   ['utf-16le',wide(true)],['utf-16be',wide(false)]];
  for(const [enc,blob] of encodings){
   const table=await info('证据',blob);
   assert.equal(table.encoding,enc);
   const input=new Map(flowSheets);input.set('证据',table);
   const summary=await joinLocalSheets(input,ok,noop,true);
   const period=summary.report.records[0];
   assert.equal(period.month,'2024-02');
   assert(!/跨行|群首条|私聊文字|禁止替代|后续内容|群文字|X[0-9]/.test(JSON.stringify(summary)));
   assert.deepEqual(await csvMonthPeek(table,period,'direct-full',ok),
    {date:'2024-02-01',side:'其他',line:6,value:'跨行🌱\r\n"甲"'});
   assert.equal((await csvMonthPeek(table,period,'direct-text',ok)).value,'私聊文字');
   const own=await csvMonthPeek(table,period,'linked-mine',ok);
   assert.equal(own.value,'私聊文字');assert.equal(own.side,'本人');assert.equal(own.line,8);
   assert.equal(csvMonthTarget(input,own).issue,'');
   await assert.rejects(csvMonthPeek(table,{...period},'linked-mine',ok),SheetFault);
   assert.equal((await csvMonthPeek(table,period,'group-full',ok)).value,'群首条');
   const last=await csvMonthPeek(table,period,'group-text',ok);
   assert.equal(last.value,'群文字');assert.equal(last.line,11);
   assert.equal(await csvMonthPeek(table,period,'direct-full',()=>false),null);
   await assert.rejects(csvMonthPeek(table,{...period},'direct-text',ok),SheetFault);
   await assert.rejects(csvMonthPeek(table,period,'direct-summary',ok),SheetFault);
   const pending=csvMonthPeek(table,period,'direct-full',ok);
   deskLinks.delete(table);
   await assert.rejects(pending,SheetFault);
  }
  // GB18030, one row ending in a four-byte character.
  const gb=await info('证据',Uint8Array.from('636f6e765f69642ccab1bce42c636861745f747970652cd4adcec40d0a41312c323032342d30322d30312c707269766174652cbfe7d0d09439b437'.match(/../g),x=>parseInt(x,16)));
  assert.equal(gb.encoding,'gb18030');
  const legacy=new Map(flowSheets);legacy.set('证据',gb);
  const gbRows=await joinLocalSheets(legacy,ok,noop,true);
  assert.equal((await csvMonthPeek(gb,gbRows.report.records[0],'direct-full',ok)).value,'跨行🌱');
  const table=await info('证据',sampleTable);
  let mock=table.file;
  table.file={size:mock.size,name:mock.name,slice:(...args)=>mock.slice(...args)};
  const subset=new Map(flowSheets);subset.set('证据',table);
  const period=(await joinLocalSheets(subset,ok,noop,true)).report.records[0];
  for(const change of [['群文字','群别行'],['2024-02-01,0,group,,群文字','2024-02-01,1,group,,群文字'],['群文字,X8','群文字,Y8'],['群文字','验证码']]){
   mock=make('证据',sampleTable.replace(...change));
   await assert.rejects(csvMonthPeek(table,period,'group-text',ok),SheetFault);
  }
  mock=make('证据',sampleTable);
  const pending=csvMonthPeek(table,period,'group-text',ok);
  await pending;
  const fresh=await joinLocalSheets(subset,ok,noop,true);
  await assert.rejects(csvMonthPeek(table,period,'group-text',ok),SheetFault);
  assert.equal((await csvMonthPeek(table,fresh.report.records[0],'group-text',ok)).value,'群文字');
  const cross='conv_id,时间,chat_type,文本\nA1,2024-01-01,private,';
  const head=cross+'a'.repeat(131071-new TextEncoder().encode(cross).length)+'\r\n';
  const next='G1,2024-02-23,group,"首行\n'+'跨'.repeat(49000)+'底行"';
  const long=await info('证据',head+next);
  subset.set('证据',long);
  const sizeTest=await joinLocalSheets(subset,ok,noop,true);
  const item=await csvMonthPeek(long,sizeTest.report.records[0],'group-text',ok);
  assert.equal(item.line,3);assert.equal(item.value,'首行\n'+'跨'.repeat(49000)+'底行');
  assert(!JSON.stringify(sizeTest).includes('底行'));
 }
 // A monthly sample must not widen a profile match, even for namesakes.
 {
  const header='conv_id,person_id,时间,is_me,chat_type,原文,msg_id';
  const scans=async(people,body,group='conv_id,类别\nA1,演练商机',columns=header)=>{
   const input=map([await info('月度','月份,数量\n2023-11,7'),
    await info('人物',people),await info('群分类',group),await info('证据',columns+'\n'+body)]);
   const report=await joinLocalSheets(input,ok,noop,true),e=input.get('证据');
   const first=slot=>csvMonthPeek(e,report.report.records.find(r=>r.month==='2023-11'),slot,ok);
   return {input,e,report,first};
  };
  const p='conv_id,person_id,称呼\nA1,P1,示例同名\nA1,P2,示例同名';
  const body=[
   'A1,P1,2023-11-02,1,private,单号 Q1 报价多少？,M1',
   'A1,P2,2023-11-04,0,private,单号 Q1 报价 AUD 40,M2',
   'A1,P1,2023-11-03,1,group,单号 Q1 报价 AUD 40,M3',
   'A1,P1,2023-11-03,1,,单号 Q1 报价 AUD 40,M4',
   'A1,P1,2023-12-21,1,private,单号 A1 我会发图纸,M5',
   'A1,P1,2024-01-01,0,private,单号 T1 我明天发货,M6'].join('\n');
  const {input,e,report,first}=await scans(p,body);
  const sample=await first('direct-full');
  assert.equal(csvMonthTarget(input,sample).issue,'');
  assert(csvMonthTarget(input,{...sample}).issue);
  assert.equal(await csvMonthProfile(input,sample,()=>false),null);
  const profile=await csvMonthProfile(input,sample,ok);
  assert.deepEqual(profile,{rows:3,last:'2024-01-01',namesakes:2,line:2,label:'示例同名',group:false,canReview:true});
  assert(!/A1|P1|M1|报价/.test(JSON.stringify(profile)));
  assert(!/示例同名|报价多少|演练商机/.test(JSON.stringify(report)+localSheetReceipt(report).join('')));
  const identities=new Map(),contact=csvMonthContact(input,profile,identities);
  assert.equal(contact.id.avatarName,'1·2');
  assert.equal(contact.id.reference,'人物 1 · 会话 2');
  assert.equal(csvMonthContact(input,profile,identities).id.avatarName,contact.id.avatarName);
  assert.equal(csvMonthContact(input,{...profile},new Map()),null);
  assert.deepEqual(contact.bound,[[0,'A1'],[1,'P1']]);
  const view=await csvContactScan(e,contact.bound,ok,noop);
  assert.equal(view.stats.total,3);
  assert.equal(view.focus.minePromised,1);assert.equal(view.focus.theyPromised,1);
  assert.equal(view.asks.rows.length,1);assert.equal(view.asks.rows[0].later?.length||0,0);
  const room=await csvMonthProfile(input,await first('group-full'),ok);
  assert.deepEqual(room,{group:true,label:'演练商机',line:2,canReview:false});
  assert.equal(csvMonthContact(input,room,new Map()),null);
  const repeated=await scans(p+'\nA1,P1,其他备注',body,'conv_id,类别\nA1,群一\nA1,群二');
  for(const slot of ['direct-full','group-full']){
   const row=await repeated.first(slot);
   assert(csvMonthTarget(repeated.input,row).issue.includes('重复'));
   await assert.rejects(csvMonthProfile(repeated.input,row,ok),SheetFault);
  }
  const missing=await scans('conv_id,称呼\nA1,示例同名',body);
  assert(csvMonthTarget(missing.input,await missing.first('direct-full')).issue);
  const exact=await scans('conv_id,person_id,evidence_id,称呼\nA1,P1,M1,示例档案',body,
   'conv_id,类别\nA1,演练商机',header.replace('msg_id','evidence_id'));
  const limited=await csvMonthProfile(exact.input,await exact.first('direct-full'),ok);
  assert(!limited.canReview&&!csvMonthContact(exact.input,limited,new Map()));
  const unsafe=await scans('conv_id,person_id,称呼\nA1,P1,不展示@地址',body);
  assert.equal((await csvMonthProfile(unsafe.input,await unsafe.first('direct-full'),ok)).label,'');
  const mixed=new Map(input);mixed.set('人物',repeated.input.get('人物'));
  assert(csvMonthTarget(mixed,sample).issue);
  assert.equal(csvMonthContact(mixed,profile,new Map()),null);
  const inFlight=csvMonthProfile(input,sample,ok);
  deskLinks.delete(e);
  assert.equal(await inFlight,null);
  assert.equal(csvMonthContact(input,profile,new Map()),null);
 }
 // When a first row is unlinked, never present it as the verified speaker.
 {
  const cards=await info('人物','conv_id,称呼\nA,核对对象\nR,重号\nR,重号');
  const group=await info('群分类','conv_id,群名\nA,群示例');
  const list=await info('月度','月份,数量\n2022-12,0\n2023-03,5\n2023-09,5\n2024-01,1\n2024-01,1\n2025-01,0');
  const raw=await info('证据',['conv_id,时间,is_me,chat_type,原文,文本',
    'R,2023-03-02,1,private,重号排除,','A,2023-03-02,1,group,群示例,',
    'A,2023-03,1,private,日期不够,','A,2023-03-04,0,private,对方示例,',
    'A,2023-03-05,1,private,,"本人\n合成跨行"',
    'A,2023-09-02,?,private,方向待核,','A,2023-09-02,1,private,[语音消息],不能取',
    'A,2023-09-03,1,private,验证码,过滤','A,2023-09-04,0,private,其他,',
    'A,2023-09-05,1,group,群话题,','A,,1,private,未知日期,'].join('\r\n'));
  const files=map([cards,group,raw,list]),batch=await joinLocalSheets(files,ok,noop,true);
  const index=csvYearIndex(batch);
  assert.deepEqual(index.summary,{dated:2,mine:1,other:2,group:2,unlisted:21});
  const mar=index.byMonth.get('2023-03'),sep=index.byMonth.get('2023-09');
  assert.deepEqual(mar.checked,{mine:1,other:1,group:1});
  assert.deepEqual(sep.checked,{mine:0,other:1,group:1});
  assert.equal(index.byMonth.get('2022-12').reference,0);
  assert.equal(index.byMonth.get('2024-01').reference,null);
  assert(!index.byMonth.has('2024-02')&&!index.byMonth.has('日期未知'));
  const own=await csvMonthPeek(raw,mar,'linked-mine',ok);
  assert.equal(own.line,6);assert(own.value.includes('合成跨行'));
  assert.equal(csvMonthTarget(files,own).issue,'');
  await assert.rejects(csvMonthPeek(raw,sep,'linked-mine',ok),SheetFault);
  assert(!/合成跨行|2023|第 6 行|重号排除/.test(csvYearLine(batch)));
  assert(csvYearLine(batch).includes('有本人私聊 1 · 有对方私聊 2 · 有群聊 2'));
  for(const change of [{mine:2},{group:-1},{other:'私密'}]){
   const records=batch.report.records.map(r=>r===mar?{...r,checked:{...r.checked,...change}}:r);
   assert.throws(()=>csvYearIndex({...batch,report:{...batch.report,records}}),SheetFault);
  }
  const copy=await joinLocalSheets(files,ok,noop,false);
  assert.deepEqual(csvYearIndex(copy).summary,index.summary);
  assert(csvMonthTarget(files,own).issue);
  await assert.rejects(csvMonthPeek(raw,mar,'linked-mine',ok),SheetFault);
  console.log('PASS monthly attribution counts, calendar holes, explicit zeroes, unique first-person row, redaction and stale lookup');
 }
 const checkedBatch=await joinLocalSheets(flowSheets,ok,noop);
 await assert.rejects(csvMonthPeek(flowSheets.get('证据'),checkedBatch.report.records[0],'direct-full',ok),SheetFault);
 const ticks=[];
 const exercise=await csvCheckFlow(flowSheets,checkedBatch,ok,(stage,n)=>ticks.push([stage,n]));
 assert.equal(exercise.passed,5);
 assert.deepEqual(exercise.steps.map(x=>x.stage),['月报','跟进','找人','来源回查','群分类']);
 const handoff=csvHandoff(checkedBatch,exercise,'本机页面');
 const preview=await csvWalkOpen(flowSheets,exercise.route,ok,noop);
 assert.equal(preview.name,'样例档案');
 assert.equal(csvWalkProfile(flowSheets,preview).line,2);
 assert.deepEqual(preview.rows.map(r=>r.line),[3]);
 assert.deepEqual(preview.rows.map(r=>r.value),['单号 Q1 报价多少？']);
 assert.equal(exercise.route.type,'manual');assert.equal(exercise.route.after,0);
 assert.equal(await csvWalkOpen(flowSheets,exercise.route,()=>false,noop),null);
 await assert.rejects(csvWalkOpen(flowSheets,{...exercise.route},ok,noop),SheetFault);
 for(const route of [{type:'unknown',after:0},{type:'manual',after:0},{type:'linked',after:1},{type:'none',after:0},{type:'month',after:6}]){
  assert.throws(()=>csvHandoff(checkedBatch,{...exercise,route},'命令行'),SheetFault);
 }
 {
  const four=map([await info('月度','月份,数量\n2024-02,4'),
   await info('人物','conv_id,person_id,称呼\nC2,P2,同名甲\nCX,PX,"跨行\n附注"\nC1,P1,同名甲'),
   await info('群分类','conv_id,群名\nG1,合成群'),
   await info('证据','conv_id,person_id,时间,is_me,chat_type,原文,msg_id\nC1,P1,2024-02-01,1,private,单号 S1 报价多少？运费多少？,M1\nC1,P1,2024-02-02,0,private,单号 S1 报价 AUD 20,M2\nC2,P2,2024-02-03,0,private,单号 S1 运费 AUD 60,M3\nG1,,2024-02-04,1,group,群样例,M4')]);
  const batch=await joinLocalSheets(four,ok,noop);
  let sameScan=null;
  const audit=await csvCheckFlow(four,batch,ok,noop,scan=>{sameScan=scan});
  assert(sameScan&&sameScan.stats.total===4);
  const circleTable=four.get('证据');
  const samePerson=sameScan.entries.find(p=>csvCircleFocus(circleTable,sameScan,p,'需回看'));
  assert(samePerson);
  assert.equal(audit.passed,5);assert.equal(audit.route.type,'linked');assert.equal(audit.route.after,1);
  const sample=await csvWalkOpen(four,audit.route,ok,noop);
  assert.equal(sample.name,'同名甲');
  assert.deepEqual(sample.rows.map(r=>r.line),[2,3]);
  assert.deepEqual(sample.rows.map(r=>r.value),['单号 S1 报价多少？运费多少？','单号 S1 报价 AUD 20']);
  const profile=csvWalkProfile(four,sample);
  assert.deepEqual(profile,{line:5,label:'同名甲',rows:2,last:'2024-02-02',namesakes:2,group:false,canReview:true});
  const match=csvMonthContact(four,profile,new Map());
  assert.deepEqual(match.bound,[[0,'C1'],[1,'P1']]);
  assert.equal(boundKinds.get(match.bound),'direct');
  assert.equal(csvWalkProfile(four,{...sample}),null);
  assert.equal(csvWalkProfile(flowSheets,sample),null);
  sample.name='同名乙';
  assert.equal(csvWalkProfile(four,sample),null);
  sample.name='同名甲';
  sample.rows[0].line=4;
  assert.equal(csvWalkProfile(four,sample),null);
  sample.rows[0].line=2;
  assert.deepEqual(csvWalkProfile(four,sample),profile);
  assert.equal(csvMonthContact(four,{...profile},new Map()),null);
  assert.deepEqual(Object.keys(sample),['name','rows']);
  const people=four.get('人物').file,raw=await people.text();
  for(const changed of [raw.replace('C1,P1,同名甲','C1,P1,同名乙'),raw.replace('C1,P1','C1,P2'),
    raw.replace('跨行\n附注','跨行附注'),raw.replace('C2,P2','C1,P1')]){
   const alt=make('人物',changed);
   people.slice=(a,b)=>alt.slice(a,b);
   await assert.rejects(csvWalkOpen(four,audit.route,ok,noop),SheetFault);
  }
  delete people.slice;
  assert.equal(csvWalkProfile(four,await csvWalkOpen(four,audit.route,ok,noop)).line,5);
  const details=csvCheckDetails(batch,audit,'命令行');
  assert(!/同名甲|S1|AUD|报价|合成群|2024|C1|M1|P1|第 [25] 行/.test(JSON.stringify([details,audit])));
  assert.equal(details.receipt.source.sameProfile,true);
  let checks=0;
  assert.equal(await csvWalkOpen(four,audit.route,()=>++checks<3,noop),null);
  await assert.rejects(csvWalkOpen(flowSheets,audit.route,ok,noop),SheetFault);
  await joinLocalSheets(four,ok,noop);
  assert.equal(csvCircleFocus(circleTable,sameScan,samePerson,'需回看'),null);
  assert.equal([...csvCircleRecent(circleTable,sameScan).values()].flat().length,0);
  assert.equal(csvWalkProfile(four,sample),null);
  assert.equal(csvMonthContact(four,profile,new Map()),null);
  await assert.rejects(csvWalkOpen(four,audit.route,ok,noop),SheetFault);
  console.log('PASS one profile across search, follow-up and source, namesakes, manual review, cancellation, redaction and stale batches');
 }
 // Both initial and repeated openings read only the selected records. Put them
 // beyond the first 128 KiB chunk and separate them with a namesake's row.
 for(const encoding of ['utf8','utf16le','utf16be']){
  const encode=s=>{
   if(encoding==='utf8')return new TextEncoder().encode(s);
   const bytes=new Uint8Array(s.length*2),view=new DataView(bytes.buffer);
   for(let i=0;i<s.length;i++)view.setUint16(i*2,s.charCodeAt(i),encoding==='utf16le');
   return bytes;
  };
  const bytes=s=>encode(s).length;
  const prefix='\ufeffconv_id,person_id,时间,is_me,chat_type,原文,文本,msg_id,附注\r\n'+
    'G1,,2024-02-01,0,group,群样例,,G2,"'+'🌱'.repeat(38000)+'\n附注"\r\n\r\n';
  const ask='C1,P1,2024-02-01,1,private,,单号 S1 报价多少？运费多少？,M1,"跨行\r\n附注"';
  const between='\r\nC2,P2,2024-02-03,0,private,单号 S1 运费 AUD 60,,M3,\n';
  const answer='C1,P1,2024-02-02,0,private,单号 S1 报价 AUD 20,,M2,尾行';
  const body=prefix+ask+between+answer,first=bytes(prefix),last=bytes(prefix+ask+between);
  const evidence=await info('证据',encode(body));
  const four=map([evidence,await info('月度','月份,数量\n2024-02,4'),
   await info('群分类','conv_id,群名\nG1,合成群'),await info('人物','conv_id,person_id,称呼\nC2,P2,同名甲\nC1,P1,同名甲')]);
  const joined=await joinLocalSheets(four,ok,noop);
  const {route}=await csvCheckFlow(four,joined,ok,noop);
  assert.deepEqual(route,{type:'linked',after:1});
  const file=evidence.file,open=(live=ok)=>csvWalkOpen(four,route,live,noop);
  const scan=await csvCircleScan(evidence,null,ok,noop,'2024-02-05');
  const person=scan.entries.find(p=>csvCircleFocus(evidence,scan,p,'等对方确认'));
  assert(person);
  const follow=(live=ok)=>csvCircleRead(evidence,scan,person,'等对方确认',live,noop,true);
  const scope=scan.bindings.get(person),profile=await csvContactScan(evidence,scope,ok,noop);
  const q=profile.asks.rows[0],source=(live=ok)=>csvContactSources(evidence,scope,[q,...q.later],live,noop,true);
  const ranges=[];
  file.slice=(a,b)=>{ranges.push([a,b]);return Blob.prototype.slice.call(file,a,b)};
  for(let n=0;n<2;n++){
   ranges.length=0;
   const review=await follow();
   assert.deepEqual(review.hits.map(h=>[h.line,h.side,h.value]),[
    [5,'本人','单号 S1 报价多少？运费多少？'],[8,'其他','单号 S1 报价 AUD 20']]);
   assert.deepEqual(ranges.sort((a,b)=>a[0]-b[0]),[[first,first+bytes(ask)],[last,last+bytes(answer)]],'follow '+encoding);
   ranges.length=0;
   const pair=await source();
   assert.equal(pair.cancel,null);
   assert.deepEqual(pair.hits.map(x=>[x.line,x.side,x.value]),review.hits.map(x=>[x.line,x.side,x.value]));
   assert.deepEqual(ranges,[[first,first+bytes(ask)],[last,last+bytes(answer)]],'contact '+encoding);
   ranges.length=0;
   const sample=await open();
   assert.equal(csvWalkProfile(four,sample).line,3);
   assert.deepEqual(sample.rows.map(x=>[x.line,x.side,x.field,x.value]),[
    [5,'本人','通用文本列','单号 S1 报价多少？运费多少？'],[8,'其他','正文列','单号 S1 报价 AUD 20']]);
   assert.deepEqual(ranges.sort((a,b)=>a[0]-b[0]),[[first,first+bytes(ask)],[last,last+bytes(answer)]],encoding);
  }
  let active=true;
  file.slice=(a,b)=>{active=false;return Blob.prototype.slice.call(file,a,b)};
  assert.equal(await open(()=>active),null);
  assert(!active);
  active=true;
  assert.equal(await follow(()=>active),null);
  assert(!active);
  active=true;
  assert.equal(await source(()=>active),null);
  assert(!active);
  const malformed=encode(body);
  if(encoding==='utf8')malformed[first]=255;
  else new DataView(malformed.buffer).setUint16(first,0xdc00,encoding==='utf16le');
  const changed=[ask.replace('C1,P1','C2,P2'),ask.replace('02-01','02-09'),ask.replace('1,private','0,private'),
   ask.replace('private','unknown'),ask.replace('M1','M9'),ask.replace(',,单号',',单号').replace(',M1',',,M1')];
  for(const data of [malformed,...changed.map(s=>encode(prefix+s+between+answer)),encode(body.replace('AUD 20','AUD 30'))]){
   assert.equal(data.length,file.size);
   const alt=make('证据',data);
   file.slice=(a,b)=>alt.slice(a,b);
   await assert.rejects(open(),SheetFault);
   await assert.rejects(follow(),SheetFault);
   await assert.rejects(source(),SheetFault);
  }
  delete file.slice;
  await assert.rejects(csvContactSources(evidence,[...scope],[q],ok,noop,true),SheetFault);
  const pledge='C1,P1,2024-02-01,1,private,单号 S1 我明天发货,,P7,';
  const revised='C1,P1,2024-02-02,1,private,,单号 S1 我改到明天发货,P8,改期';
  const text=prefix+pledge+between+revised,endStart=bytes(prefix+pledge+between);
  const t=await info('证据',encode(text)),set=new Map(four).set('证据',t);
  await joinLocalSheets(set,ok,noop);
  const data=await csvCircleScan(t,null,ok,noop,'2024-02-05');
  const owner=data.entries.find(p=>csvCircleFocus(t,data,p,'有改期或取消'));
  assert(owner);
  const readChange=()=>csvCircleRead(t,data,owner,'有改期或取消',ok,noop,true);
  const link=data.bindings.get(owner),recap=await csvContactScan(t,link,ok,noop);
  const row=recap.pledges.rows[0],reviewChange=()=>csvContactSources(t,link,[row,...row.later],ok,noop,false);
  const disk=t.file;
  disk.slice=(a,b)=>{ranges.push([a,b]);return Blob.prototype.slice.call(disk,a,b)};
  for(let n=0;n<2;n++){
   ranges.length=0;
   const found=await readChange();
   assert.deepEqual(found.hits.map(h=>[h.line,h.side,h.value]),[
    [5,'本人','单号 S1 我明天发货'],[7,'本人','单号 S1 我改到明天发货']]);
   assert.deepEqual(ranges.sort((a,b)=>a[0]-b[0]),[[first,first+bytes(pledge)],[endStart,endStart+bytes(revised)]],'pledge '+encoding);
   ranges.length=0;
   assert.deepEqual((await reviewChange()).hits.map(h=>h.line),[5,7]);
   assert.deepEqual(ranges,[[first,first+bytes(pledge)],[endStart,endStart+bytes(revised)]]);
  }
  const tampered=make('证据',encode(text.replace('改到明天','改到后天')));
  disk.slice=(a,b)=>tampered.slice(a,b);
  await assert.rejects(readChange(),SheetFault);
  await assert.rejects(reviewChange(),SheetFault);
  delete disk.slice;
  await joinLocalSheets(set,ok,noop);
  await assert.rejects(reviewChange(),SheetFault);
  await joinLocalSheets(set,ok,noop);
  await assert.rejects(readChange(),SheetFault);
 }
 console.log('PASS bounded follow-up reads for first and repeated questions and revised promises');
 console.log('PASS bounded walk reread, UTF-8/16, multiline offsets, namesakes, cancellation, malformed and changed evidence');
 assert(handoff.includes('查询 5/5')&&handoff.includes('证据 4')&&handoff.includes('媒体占位 1'));
 assert(handoff.includes('私聊 3/3')&&handoff.includes('群聊 1/1')&&handoff.includes('未关联合计 0'));
 assert(handoff.includes('未验证历史完整性')&&!handoff.includes('第 2 行'));
 assert(handoff.includes('私聊档案 · 已关联 2 份 · 有正文 2 · 仅通用文本 0 · 无可查文字 0'));
 for(const change of [{matched:1},{full:0},{text:-1},{unlabeled:1},{none:'不可传递'},{full:1.5}]){
  assert.throws(()=>csvHandoff({...checkedBatch,roster:{...checkedBatch.roster,direct:{...checkedBatch.roster.direct,...change}}},exercise,'命令行'),SheetFault);
 }
 {
  // The follow-up list has a long gap, but only the monthly review has a source.
  const files=map([await info('月度','月份,数量\n2024-02,2\n2024-04,2'),
    await info('人物','conv_id,person_id,称呼\nC1,P1,甲样例\nC2,P2,乙样例'),
    await info('群分类','conv_id,群名\nG1,示例群'),
    await info('证据','conv_id,person_id,时间,is_me,chat_type,原文,msg_id\nC1,P1,2024-02-01,1,private,早上好,M1\nC1,P1,2024-02-02,0,private,早上好,M2\nC2,P2,2024-04-03,1,private,我在加班,M3\nG1,,2024-04-04,0,group,群样例,M4')]);
  const data=await joinLocalSheets(files,ok,noop);
  const flow=await csvCheckFlow(files,data,ok,noop);
  assert.equal(flow.passed,5);assert.equal(flow.route.type,'month');
  const report=csvCheckDetails(data,flow,'命令行');
  assert(!report.receipt.source.sameProfile&&report.text.includes('仅从月报查回'));
  await assert.rejects(csvWalkOpen(files,flow.route,ok,noop),SheetFault);
 }
 const altered={...exercise,steps:exercise.steps.map(x=>({...x,note:'原文不得导出'}))};
 assert.equal(csvHandoff({...checkedBatch,note:'不公开'},altered,'本机页面'),handoff);
 assert.throws(()=>csvHandoff(checkedBatch,exercise,'其他地址'),SheetFault);
 assert.throws(()=>csvHandoff(checkedBatch,{...exercise,passed:4},'本机页面'),SheetFault);
 assert.throws(()=>csvHandoff(checkedBatch,{...exercise,steps:exercise.steps.slice().reverse()},'本机页面'),SheetFault);
 assert.throws(()=>csvHandoff({...checkedBatch,counts:{...checkedBatch.counts,月度:'私有名称'}},exercise,'本机页面'),SheetFault);
 assert.throws(()=>csvHandoff({...checkedBatch,totals:{...checkedBatch.totals,blank:123}},exercise,'命令行'),SheetFault);
 altered.steps[0].state='不应转出';
 assert.throws(()=>csvHandoff(checkedBatch,altered,'命令行'),SheetFault);
 const noLeak=handoff+csvFlowReceipt(exercise).join('\n')+JSON.stringify([exercise,ticks]);
 assert(!/2024|Q1|A1|M1|P1|样例档案|报价|测试群|另一个同名人|仅群有的词|conv_id|第 \d+ 行/.test(noLeak));
 assert(noLeak.includes('从跟进名单核对 1 条私聊提问')&&noLeak.includes('5/5'));
 let activeFlow=true;
 const stopped=await csvCheckFlow(flowSheets,checkedBatch,()=>activeFlow,(stage)=>{if(stage==='找人')activeFlow=false},
  ()=>assert.fail('cancelled scan must not be shared'));
 assert.equal(stopped,null);
 const otherBatch=new Map(flowSheets);
 otherBatch.set('人物',await info('人物','conv_id,person_id,称呼\nA1,P1,另一批'));
 await assert.rejects(csvCheckFlow(otherBatch,checkedBatch,ok,noop),SheetFault);
 const sparse=new Map(flowSheets);
 sparse.set('证据',await info('证据','conv_id,person_id,时间,is_me,chat_type,摘要\nA1,P1,2024-02-02,1,private,摘要内容'));
 const sparseData=await joinLocalSheets(sparse,ok,noop);
 const sparseCheck=await csvCheckFlow(sparse,sparseData,ok,noop);
 const sparseSummary=csvHandoff(sparseData,sparseCheck,'命令行');
 assert(sparseSummary.includes('查询 0/5')&&sparseSummary.includes('核实证据表有没有可查正文或文本')&&!sparseSummary.includes('摘要内容'));
 assert.equal(sparseCheck.passed,0);assert.equal(sparseCheck.route.type,'none');
 assert(sparseCheck.steps.every(x=>['无样本','缺条件'].includes(x.state)));
 const fallback=new Map(flowSheets);
 fallback.set('证据',await info('证据','conv_id,person_id,时间,is_me,chat_type,原文,msg_id\nA1,P1,2024-02-02,1,private,我在加班,M1'));
 const partialFlow=await csvCheckFlow(fallback,await joinLocalSheets(fallback,ok,noop),ok,noop);
 assert.equal(partialFlow.passed,3);assert(partialFlow.steps[3].note.includes('月报线索'));
 assert.equal(partialFlow.steps[4].state,'无样本');
 assert.equal(partialFlow.route.type,'month');
 fallback.set('月度',await info('月度','月份,数量\n2024-01,4'));
 const unmatched=await joinLocalSheets(fallback,ok,noop);
 const orphan=await csvCheckFlow(fallback,unmatched,ok,noop);
 assert.equal(orphan.steps[0].state,'无样本');assert.equal(orphan.route.type,'month');
 assert(!csvCheckDetails(unmatched,orphan,'命令行').receipt.source.sameProfile);
 assert.deepEqual(csvCheckDetails(unmatched,orphan,'命令行').receipt.linkIssues,[]);
 {
  const gaps=new Map(flowSheets);
  gaps.set('证据',await info('证据','conv_id,person_id,时间,is_me,chat_type,原文,msg_id\nA1,P1,2024-02-03,1,private,单号 K1 报价多少？,M6\nZZ,P8,2024-02-03,0,private,未归档内容,M7\nGG,,2024-02-03,0,group,未知档案,M8\nZZ,P8,2024-02-04,0,private,未归档内容,M9'));
  const joined=await joinLocalSheets(gaps,ok,noop,true);
  const flow=await csvCheckFlow(gaps,joined,ok,noop);
  const {text,receipt}=csvCheckDetails(joined,flow,'命令行');
  assert.deepEqual(receipt.linkIssues,[{code:'missing',count:2},{code:'groupMissing',count:1}]);
  assert(!/M6|ZZ|GG|未归档内容|未知档案|第 [2345] 行/.test(text+JSON.stringify(receipt)));
  assert(text.includes('群聊找不到分类 1 行'));
 }
 {
  const inconsistent=new Map(flowSheets);
  inconsistent.set('月度',await info('月度','月份,数量\n2024-01,0\n2024-02,1\n2024-02,2\n2024-04-02,错误\n2024-05,8\n错误,50'));
  const batch=await joinLocalSheets(inconsistent,ok,noop);
  const trace=await csvCheckFlow(inconsistent,batch,ok,noop);
  const receipt=csvCheckDetails(batch,trace,'命令行');
  const audit=receipt.receipt.months;
  assert.equal(audit.different,0);assert.equal(audit.invalidMonths,2);
  assert.equal(audit.badMonthRows,1);assert.equal(audit.explicitZero,1);assert.equal(audit.gaps,1);
  assert.equal(audit.repeatedMonths,1);assert.equal(audit.invalidCountRows,1);assert.equal(audit.dayRows,1);
  assert.equal(audit.onlyMonthlyRows,8);assert.equal(audit.onlyEvidenceRows,0);
  assert(receipt.text.includes('重复月份 1 个'));
  assert(!/2024|样例档案|月度表起始行|错误|Q1|M1|报价|第 4 行/.test(JSON.stringify(receipt)));
 }
 await assert.rejects(csvCheckFlow(flowSheets,checkedBatch,ok,noop),SheetFault);

 // A blank full-text cell must not hide usable text or a later cancellation.
 // Never replace a restricted full cell, a marker, or a genuine statement.
 {
  const first='conv_id,person_id,时间,is_me,chat_type,原文,文本,摘要,msg_id';
  const cases=[
    'A1,P1,2024-02-02,1,private,  ,单号 Q1 报价多少？,例句不外传,M1',
    'A1,P1,2024-02-03,1,private,,我在加班,,M2',
    'A1,P1,2024-02-04,0,group,,求购十箱产品,,M3',
    'A2,P2,2024-02-05,0,private,[语音消息],单号 Q3 我明天发货,,M4',
    'A2,P2,2024-02-06,1,private,密码,单号 Q4 我明天发货,,M5',
    'A2,P2,2024-02-07,1,private,,,单号 Q5 我明天发货,M6',
    'A2,P2,2024-02-08,1,private,普通内容,单号 Q6 我明天发货,,M7',
    'A2,P2,2024-02-09,1,private,,我已收款 AUD 10,,M8',
    'A2,P2,2024-02-10,1,private,,我想开一家工作室,,M9'];
  const sheet=await info('证据',[first,...cases].join('\n'));
  const files=new Map(flowSheets);
  files.set('证据',sheet);
  files.set('月度',await info('月度','月份,数量\n2024-02,9'));
  const batch=await joinLocalSheets(files,ok,noop);
  const result=await csvCheckFlow(files,batch,ok,noop);
  assert.equal(result.passed,5);
  assert.equal(result.source,'通用文本列');
  const lines=csvHandoff(batch,result,'本机页面');
  assert(lines.includes('已关联可查 · 私聊正文 1 · 私聊文本 4 · 群聊正文 0 · 群聊文本 1'));
  assert(lines.includes('来源抽查首条 · 通用文本列')&&lines.includes('确认通用文本是否保留原句'));
  assert(!/例句|报价|内容|求购|AUD|M3|2024|A1|Q1|加班|工作室/.test(lines));
  assert.throws(()=>csvHandoff(batch,{...result,source:'伪造列名'},'命令行'),SheetFault);
  assert.throws(()=>csvHandoff(batch,{...result,source:'未回读'},'命令行'),SheetFault);
  assert.throws(()=>csvHandoff({...batch,reach:{...batch.reach,direct:{...batch.reach.direct,linkedFull:9}}},result,'命令行'),SheetFault);
  assert.equal(batch.report.all.counts[0],5);
  const month=await csvMonthReview(sheet,files.get('月度'),null,false,ok,noop);
  const review=month.months.get('2024-02');
  assert.equal(review.usable,5);
  assert.equal(month.cash.stats.count,0);
  const topic=[...review.topics.values()].flat().find(x=>x.line===3);
  const source=await csvMonthSources(sheet,null,[topic],false,ok,noop);
  assert.deepEqual([source[0].column,source[0].value],['文本','我在加班']);
  assert.equal((await csvScanPledges(sheet,null,ok,noop)).rows.length,0);
  const qs=await csvReviewScan(sheet,null,ok,noop,null,true);
  const [q]=await csvReviewSources(sheet,null,[qs.rows[0]],ok,noop,true);
  assert.equal(q.column,'文本');
  const proof=await csvReminderSource(sheet,null,q,ok,noop);
  assert.equal((await csvReminderSource(sheet,null,proof.link,ok,noop)).hit.column,'文本');
  await assert.rejects(csvReminderSource(sheet,null,{...q,column:'原文'},ok,noop),SheetFault);
  const switched=await info('证据',[first,...cases].join('\n').replace('  ,单号 Q1 报价多少？','单号 Q1 报价多少？,'));
  await assert.rejects(csvReminderSource(switched,null,proof.link,ok,noop),SheetFault);
  const a=await csvIdeas(sheet,null,'',ok,noop);
  const idea=await csvIdeaSources(sheet,null,a.groups[0].items,ok,noop);
  assert.equal(idea[0].column,'文本');
  const group=await csvRoomScan(sheet,null,ok,noop);
  const [room]=group.rooms;
  const items=await csvRoomSources(sheet,group,room,room.items,ok,noop,true);
  assert.equal(items[0].column,'文本');
  const changes=await info('证据',[first,
   'A1,P1,2024-02-02 11:00,1,private,单号 Q7 我明天发货,单号 Q7 订单取消了,,B1',
   'A1,P1,2024-02-03 11:00,1,private,,单号 Q7 我改到明天发货,,B2',
   'A1,P1,2024-02-04 11:00,0,private,,单号 Q7 订单取消了,,B3'].join('\n'));
  const {rows}=await csvScanPledges(changes,null,ok,noop);
  assert.equal(rows.length,1);assert.equal(rows[0].reason,'同单有取消表述，需核实');
  assert.equal(rows[0].later[0].line,3);
  const original=await csvReviewSources(changes,null,[rows[0],rows[0].later[0]],ok,noop,false);
  assert.deepEqual(original.map(x=>x.column),['原文','文本']);
  const cancelled=await csvReviewSources(changes,null,[rows[0].cancelHint],ok,noop,true);
  assert.equal(cancelled[0].column,'文本');assert.equal(cancelled[0].line,4);
 }
 // A linked group can have no readable text. Find the later group, not a
 // private row with the same ID, a duplicate group, an empty label or a summary.
 const mixedRows=['conv_id,时间,方向,会话类型,原文,文本,摘要',
 'G0,2024-02-01,我,群聊,[语音消息],,',
 'G1,2024-02-01,我,群聊,,,仅有摘要',
 'G2,2024-02-01,我,群聊,重复分类,,',
 'G3,2024-02-01,我,群聊,空白分类,,',
 'G4,2024-02-01,我,私聊,同号私聊,,',
 'G4,2024-02-01,我,群聊,验证码,过滤后不回退,',
 'G4,2024-02-01,我,群聊,"[图片]",,',
 'G4,2024-02-01,我,群聊,,,"跨行\n摘要"',
 'C2,2024-02-02,我,私聊,重复档案,,',
 'C3,2024-02-02,我,其他,未知来源,,',
 'C4,2024-02-02,我,私聊,,,',
 'C5,2024-02-02,我,私聊,,缺档案,'];
 async function inspectGroups(rows,groupCsv='conv_id,分类\nG0,媒体群\nG1,只有摘要\nG2,双份\nG2,冲突\nG3,\nG4,合成分类'){
  const sheets=map([await info('月度','月份,数量\n2024-02,13'),
   await info('人物','conv_id,称呼\nG4,同名甲\nC2,同名乙\nC2,同名丙'),await info('群分类',groupCsv),
   await info('证据',rows.join('\r\n'))]);
  const data=await joinLocalSheets(sheets,ok,noop);
  const result=await csvCheckFlow(sheets,data,ok,noop);
  assert(!/跨行|同名甲|合成分类|同号私聊|过滤后|G4|C5|实际抽查/.test(JSON.stringify([result,data])+localSheetReceipt(data).join('')));
  return {data,step:result.steps.at(-1)};
 }
 const noGroupText=await inspectGroups(mixedRows);
 assert.equal(noGroupText.step.state,'无样本');
 assert.deepEqual(noGroupText.data.roster.direct,{matched:1,full:1,text:0,none:0,unlabeled:0});
 assert.deepEqual(noGroupText.data.roster.group,{matched:4,full:1,text:0,none:3,unlabeled:1});
 assert(noGroupText.step.note.includes('群名'));
 const reachCheck=await inspectGroups([...mixedRows,'G4,2024-02-02,我,群聊,,实际抽查,']);
 assert.equal(reachCheck.step.state,'已核对');
 assert.deepEqual(reachCheck.data.roster.group,{matched:4,full:1,text:1,none:2,unlabeled:1});
 const split=reachCheck.data.reach;
 assert.deepEqual(split.direct,{full:2,text:1,summary:0,media:0,held:0,blank:1,linkedFull:1,linkedText:0});
 assert.deepEqual(split.group,{full:2,text:1,summary:2,media:2,held:1,blank:0,linkedFull:1,linkedText:1});
 assert.equal(split.unclear.full,1);assert.equal(split.unclear.linkedFull,0);
 assert.equal((await inspectGroups(mixedRows.slice(0,3))).step.state,'无样本');
 const badJoin=await inspectGroups(mixedRows,'group_id,分类\nG0,样品');
 assert.equal(badJoin.step.state,'缺条件');
 assert(csvReachLines(badJoin.data).join('').includes('群聊编号列未对齐'));
 assert.equal(badJoin.data.roster.group,null);
 assert(csvRosterLines(badJoin.data).join('').includes('群聊分类 · 共同编号列未对齐'));
 // Physical lines survive multiline fields. Count a profile once when a
 // text-only match is upgraded, and keep private and group namespaces apart.
 {
  const profiles=await info('人物','conv_id,称呼,其他\r\nA,同名,"跨\r\n行"\r\nB,同名,\r\nC,,\r\nD,待核,\r\nE,无记录,\r\nF,重复,\r\nF,重复,');
  const groups=await info('群分类','conv_id,群名\nA,\nB,有名字\nC,临时群\nD,无记录\nF,重复\nF,重复');
  const history=await info('证据',['conv_id,日期,方向,会话类型,原文,文本,摘要',
    'B,2024-02-01,我,私聊,,,"多行\n概要"',
    'A,2024-02-01,我,私聊,[图片],不回退,',
    'A,2024-02-01,我,私聊,,文本待核,',
    'D,2024-02-01,我,私聊,验证码,不回退,',
    'A,2024-02-02,我,私聊,私聊内容,,',
    'A,2024-02-03,我,私聊,,后续内容,',
    'A,2024-02-02,我,群聊,,群文本,',
    'B,2024-02-02,我,群聊,群内容,,',
    'C,2024-02-02,我,群聊,[文件],,',
    'C,2024-02-02,我,私聊,,称呼待核,',
    'F,2024-02-02,我,私聊,重复过滤,,',
    'F,2024-02-02,我,群聊,重复过滤,,',
    'D,2024-02-02,我,其他,无效,,',
    'B,2024-02-02,我,群聊,,补充内容,'].join('\r\n'));
  const batch=map([profiles,groups,history,await info('月度','月份,数量\n2024-02,14')]);
  const result=await joinLocalSheets(batch,ok,noop,true);
  assert.deepEqual(result.roster,{direct:{matched:4,full:1,text:1,none:2,unlabeled:1},group:{matched:3,full:1,text:1,none:1,unlabeled:1}});
  const positions=deskLinks.get(history).rosterPages;
  assert.deepEqual(positions.read('direct-full',0).rows,[{line:2,related:[7]}]);
  assert.deepEqual(positions.read('direct-text',0).rows,[{line:5,related:[12]}]);
  assert.deepEqual(positions.read('direct-none',0).rows,[{line:4,related:[2]},{line:6,related:[6]}]);
  assert.deepEqual(positions.read('direct-unlabeled',0).rows,[{line:5,related:[12]}]);
  assert.deepEqual(positions.read('group-none',0).rows,[{line:4,related:[11]}]);
  assert.deepEqual(positions.read('group-unlabeled',0).rows,[{line:2,related:[9]}]);
  const summary=csvHandoff(result,await csvCheckFlow(batch,result,ok,noop),'命令行');
  assert(summary.includes('无可查文字 2')&&summary.includes('缺少可用称呼的有 1 份')&&summary.includes('缺少可用群名或分类的有 1 个'));
  assert(!/同名|有名字|多行|临时群|私聊内容|2024|后续内容|第 \d+ 行/.test(summary));
  positions.clear();
  assert.equal(positions.read('direct-full',0),null);
  console.log('PASS roster coverage, upgrade, same IDs, absent labels, holds, duplicates, redaction and local positions');
 }
 // A valid day and speaker from different lines are never combined. Pair
 // both physical source lines only within a unique private profile.
 {
  const roster=await info('人物','conv_id,person_id,称呼\nA,P,同名\nA,Q,同名\nB,P,二号\nD,P,缺口\nE,P,单边\nF,P,只有媒体\nR,P,重复\nR,P,重复');
  const rooms=await info('群分类','conv_id,群名\nA,合成群');
  const headers='conv_id,person_id,时间,is_me,chat_type,原文,文本,msg_id';
  const daily=await info('证据',[headers,
   'A,P,2024-02-01,0,private,,"两行\n示例",M1',
   'A,Q,2024-02-01,1,private,单方文字,,M2',
   'A,Q,2024-02-02,0,group,群词,,M3',
   'A,P,2024-02-03,1,private,单号 A9 报价多少？,,M4',
   'B,P,2024-02,1,private,仅月份,,M5',
   'B,P,2024-02-02,?,private,方向不清,,M6',
   'B,P,2024-02-03,0,private,[语音消息],不可采用,M7',
   'D,P,2024-02-30,1,private,无效日期,,M8',
   'D,P,2100-02-01,0,private,未来日期,,M9',
   'D,P,2024-02-01,1,private,验证码,不可采用,M10',
   'E,P,2024-02-02,0,private,,对方记录,M11',
   'E,P,2024-02-02,?,private,方向不明,,M12',
   'F,P,2024-02-04,1,private,[图片],不可采用,M13',
   'R,P,2024-02-04,1,private,重复,,M14'].join('\r\n'));
  const batch=map([roster,rooms,daily,await info('月度','月份,数量\n2024-02,14')]);
  const sample=await joinLocalSheets(batch,ok,noop,true);
  const counts={both:1,mine:1,theirs:1,noSide:1,noDay:1};
  assert.deepEqual(sample.directions,counts);assert.equal(sample.roster.direct.none,1);
  assert.deepEqual(sample.rowChecks,{direct:{noWords:3,noDay:3,noSide:2,mine:2,other:2},group:{noWords:0,noDay:0,dated:1}});
  const localExamples=deskLinks.get(daily).rowExamples;
  assert.deepEqual(localExamples.get('direct-noDay'),[7,10,11]);
  assert.deepEqual(localExamples.get('direct-noSide'),[8,14]);
  assert.deepEqual(localExamples.get('direct-noWords'),[9,12,15]);
  const linked=deskLinks.get(daily).rosterPages;
  for(const [type,line,ref] of [['both',2,[6,2]],['mine',3,[4]],['theirs',6,[13]],['noSide',4,[8]],['noDay',5,[10]]]){
   assert.deepEqual(linked.read('directions-'+type,0).rows,[{line,related:ref}]);
  }
  const flow=await csvCheckFlow(batch,sample,ok,noop);
  const note=csvHandoff(sample,flow,'命令行');
  assert(note.includes('私聊逐行核对 · 可核日期和方向 4 / 13 行（本人 2 · 对方 2）'));
  assert(note.includes('未唯一关联 1 · 已关联无可查文字 3 · 文字日期待核 3 · 日期可用但方向待核 2'));
  assert(note.includes('群聊逐行核对 · 可核日期 1 / 1 行'));
  for(const change of [{noSide:'姓名'}, {mine:0,other:4}, {other:3},{noWords:-1},{noDay:.5}]){
   const rowChecks={...sample.rowChecks,direct:{...sample.rowChecks.direct,...change}};
   assert.throws(()=>csvHandoff({...sample,rowChecks},flow,'命令行'),SheetFault);
  }
  assert.throws(()=>csvHandoff({...sample,rowChecks:null},flow,'命令行'),SheetFault);
  assert(note.includes('私聊档案 5 份 · 双方都有 1 · 仅本人 1 · 仅对方 1 · 方向待核 1 · 日期待核 1'));
  assert(!/同名|群词|两行|A9|报价多少|第 \d+ 行|2024|2100/.test(note));
  for(const broken of [null,{}, {...counts,noDay:-1,noSide:3},{...counts,both:1.5},{...counts,noSide:'合成私密'},{...counts,both:2}]){
   assert.throws(()=>csvHandoff({...sample,directions:broken},flow,'命令行'),SheetFault);
  }
  linked.clear();assert.equal(linked.read('directions-both',0),null);
  const aggregate=await joinLocalSheets(batch,ok,noop);
  assert.deepEqual(aggregate.directions,counts);
  assert.deepEqual(aggregate.rowChecks,sample.rowChecks);
  assert.equal(deskLinks.get(daily).rowExamples,null);
  assert.equal(deskLinks.get(daily).rosterPages,null);
  const exact=map([await info('人物','conv_id,evidence_id,称呼\nA,E1,样本'),rooms,
    await info('证据','conv_id,evidence_id,时间,is_me,chat_type,原文\nA,E1,2024-02-02,1,private,小样'),
    await info('月度','月份,数量\n2024-02,1')]);
  const rowOnly=await joinLocalSheets(exact,ok,noop,true);
  assert.equal(rowOnly.rowChecks.direct.mine,1);
  assert(csvRowCheckLines(rowOnly).join('').includes('本批没有明确标为群聊的行'));
  assert.equal(rowOnly.directions,null);assert(csvRosterLines(rowOnly).join('').includes('不按整段私聊统计'));
  assert.throws(()=>csvRosterLines({...rowOnly,directions:counts}),SheetFault);
  const noProfile=map([await info('人物','代号,称呼\nA,档案'),rooms,daily,batch.get('月度')]);
  const partial=await joinLocalSheets(noProfile,ok,noop,true);
  assert.equal(partial.directions,null);
  assert(csvRowCheckLines(partial).join('').includes('私聊逐行核对 · 共同编号列待核'));
  const noTime=await info('证据','conv_id,chat_type,方向,时间,原文\nA,group,未知,2024-02-03,有日期\nA,group,我,2024-02,只有月份\nA,group,我,2024-02-03,[语音消息]\nA,不知道,我,2024-02-02,类型不明');
  const groupDates=await joinLocalSheets(map([roster,rooms,noTime,batch.get('月度')]),ok,noop,true);
  assert.deepEqual(groupDates.rowChecks.group,{noWords:1,noDay:1,dated:1});
  assert.equal(groupDates.totals.unclear,1);
  assert.deepEqual(deskLinks.get(noTime).rowExamples.get('group-noDay'),[3]);
  assert(csvRowCheckLines(groupDates).join('').includes('群聊逐行核对 · 可核日期 1 / 3 行'));
  console.log('PASS distinct private profiles, same-row direction/date, ambiguous keys, paired samples, privacy and invalid counts');
 }
 const dualRows=['conv_id,时间,方向,会话类型,原文,evidence_id',
  'GR,2024-02-01,我,群聊,错误的复合关联,B1','GA,2024-02-01,我,群聊,可查记录,A1'];
 const dualTest=await inspectGroups(dualRows,'conv_id,分类,evidence_id\nGR,一组,B2\nGA,二组,A1');
 assert.equal(dualTest.step.state,'已核对');
 assert.equal(dualTest.data.reach.group.linkedFull,1);
 assert.equal(dualTest.data.reach.group.full,2);
 assert.equal(dualTest.data.totals.groupMatch,1);
 assert.equal(dualTest.data.totals.uniqueGroups,1);
 assert.equal(dualTest.data.totals.groupConflict,1);
 assert.deepEqual(dualTest.data.groupIssues.conflict,[2]);
 const mixedKeys=await info('证据',[dualRows[0],
  'GR,2024-02-01,我,群聊,合成线索一,B1','GR,2024-02-02,我,群聊,合成线索二,B2',
  'GR,2024-02-03,我,群聊,合成线索三,','GR,2024-02-04,我,群聊,合成线索四,unknown',
  'GR,2024-02-05,我,群聊,合成线索五,B3','GZ,2024-02-05,我,群聊,合成线索六,B1',
  ',2024-02-05,我,群聊,合成线索七,B1','GD,2024-02-05,我,群聊,合成线索八,B1',
  'C7,2024-02-05,我,私聊,私聊线索,B1','C8,2024-02-05,我,不明,不明线索,B2'].join('\r\n'));
 const classes=await info('群分类','conv_id,分类,evidence_id\nGR,合成标签,B2\nGD,合成标签,B1\nGD,合成标签,B2');
 const connected=map([mixedKeys,classes,await info('人物','conv_id,称呼\nNA,示例好友'),validRows[2]]);
 const checkData=await joinLocalSheets(connected,ok,noop,true);
 const located=deskLinks.get(mixedKeys).positions;
 assert.deepEqual(located.read('groupConflict',0).rows.map(x=>x.line),[2,4,5,6]);
 assert(located.read('groupConflict',0).rows.every(x=>x.related.join()==='2'));
 assert.deepEqual(located.read('groupAmbiguous',0).rows,[{line:9,related:[3,4]}]);
 for(const [key,line] of [['groupMissing',7],['groupBad',8],['missing',10],['unknown',11]]){
  assert.deepEqual(located.read(key,0).rows,[{line,related:[]}]);
 }
 assert.equal(located.locate('groupConflict',3),-1);
 const problemRows=csvLinkIssues(checkData);
 assert.equal(problemRows.total,9);
 assert.deepEqual(problemRows.list.map(x=>x.count),[4,1,1,1,1,1]);
 assert.deepEqual(problemRows.list[0].lines,[2,4,5]);
 assert.deepEqual(checkData.groupIssues,{missing:[7],repeated:[3,4],ambiguous:[9],bad:[8],conflict:[2,4,5]});
 assert.equal(checkData.totals.groupMatch,1);
 const auditLines=localSheetReceipt(checkData).join('\n');
 assert(auditLines.includes('未关联证据 9 行')&&auditLines.includes('缺失或不一致 4 行'));
 assert(!/合成|标签|示例好友|GR|B1|B2|C7|起始行|第 \d+ 行/.test(auditLines+JSON.stringify(checkData)));
 const mixedHits=await rowsFor(mixedKeys,null,'合成线索');
 assert.deepEqual(mixedHits.filter(hit=>deskMatch(mixedKeys,hit.keys)?.ok).map(hit=>hit.line),[3]);
 const correctKeys=mixedHits[1].keys;
 const mixedBound=csvBind(mixedKeys,classes,correctKeys);
 assert.deepEqual((await rowsFor(classes,mixedBound)).map(h=>h.line),[2]);
 assert.deepEqual((await rowsFor(mixedKeys,csvBind(classes,mixedKeys,correctKeys))).map(h=>h.line),[3]);
 for(const h of mixedHits.filter(x=>x.line!==3)){
  assert.equal(csvBind(mixedKeys,classes,h.keys),null);
  assert.equal(csvCardIdentity(mixedKeys,h.keys,new Map()).label,'群分类待核');
 }
 const unpaired=await inspectGroups(dualRows,'conv_id,分类,证据编号\nGR,一组,B1\nGA,二组,A1');
 assert(!unpaired.data.groupsChecked&&!unpaired.data.plan.checks[4].ok);
 assert.equal(csvLinkIssues(unpaired.data).total,2);
 const blankKey=await inspectGroups(dualRows,'conv_id,分类,evidence_id\nGR,一组,\nGA,二组,unknown');
 assert.equal(blankKey.data.totals.groupConflict,2);
 assert.equal(blankKey.step.state,'无样本');
 assert.equal((await inspectGroups(dualRows,'conv_id,分类,evidence_id\nGR,https://domain.invalid,B1')).step.state,'无样本');
 assert.equal((await inspectGroups(dualRows,'conv_id,分类,evidence_id\nGR,一组,B2\nGA,二组,A2')).step.state,'无样本');

 // The first six contacts lack eligible labels. Continue to the next
 // verified ID and keep namesakes, groups, invalid IDs and duplicates separate.
 const roster=['conv_id,称呼'];
 const sampleRows=['conv_id,时间,方向,会话类型,原文'];
 for(let i=0;i<6;i++){
  roster.push('U'+i+','+['','NA','unknown','未知','@示例','https://test.invalid'][i]);
  sampleRows.push('U'+i+',2024-02-01,对方,私聊,普通来往');
 }
 roster.push('R7,Ａ 档案','R8,a  档案','RD,a 档案','RD,重复档案','RM,a 档案','RX,a 档案');
 sampleRows.push('R7,2024-02-23,对方,私聊,合成私聊七','R7,2024-02-05,我,私聊,早期记录',
  'R7,2025-01-01,对方,群聊,不能当成最近私聊','R8,2024-02-11,我,私聊,合成私聊八',
  'RD,2024-02-09,我,私聊,重复不得关联','RM,2024-02-14,我,群聊,只有群聊','RX,2024-02-14,我,未知,类型不明');
 const profilesOnly=await info('人物',roster.join('\n'));
 const chatsOnly=await info('证据',sampleRows.join('\n'));
 const laterNames=map([await info('月度','月份,数量\n2024-02,12'),profilesOnly,chatsOnly,
  await info('群分类','conv_id,群名\nR7,不同的群\nRM,同名群')]);
 const roomData=await joinLocalSheets(laterNames,ok,noop);
 assert.deepEqual(roomData.profiles.names,{usable:2,shared:2,sets:1,unavailable:6});
 const tags=deskLinks.get(profilesOnly);
 assert.deepEqual(tags.card({会话编号:'R7'}),{last:'2024-02-23',rows:2,namesakes:2});
 for(const id of ['RD','RX','RM','missing']){
  assert.equal(tags.card({会话编号:id}),null);
  assert(!csvCardIdentity(profilesOnly,{会话编号:id},new Map()).photoKey);
 }
 const first=csvCardIdentity(profilesOnly,{会话编号:'R7'},new Map());
 assert(first.photoKey&&first.photoKey!==csvCardIdentity(profilesOnly,{会话编号:'R8'},new Map()).photoKey);
 assert(!csvCardIdentity(await info('人物',roster.join('\n')),{会话编号:'R7'},new Map()).photoKey);
 const roomRun=await csvCheckFlow(laterNames,roomData,ok,noop);
 assert.equal(roomRun.steps[2].state,'已核对');
 const aliasProof=localSheetReceipt(roomData).join('\n');
 assert(aliasProof.includes('同名 1 组，涉及 2 份档案'));
 assert(!/U0|R7|R8|test.invalid|合成私聊|Ａ 档案|a  档案|2024-02-23/.test(aliasProof+JSON.stringify(roomRun)));
 assert(!/合成私聊|Ａ 档案|a  档案|test.invalid/.test(JSON.stringify(roomData)));
 const slim=map([await info('月度','月份,数量\n2024-02,6'),await info('人物',roster.slice(0,7).join('\n')),
   await info('群分类','conv_id,群名\nR7,不同的群'),await info('证据',sampleRows.slice(0,7).join('\n'))]);
 const slimFlow=await csvCheckFlow(slim,await joinLocalSheets(slim,ok,noop),ok,noop);
 assert.equal(slimFlow.steps[2].state,'无样本');assert(slimFlow.steps[2].note.includes('称呼'));

 const specificPeople=await info('人物','conv_id,person_id,evidence_id,称呼\nCZ,PZ,EZ1,甲样例\nCZ,PZ,EZ2,乙样例');
 const specificRows=await info('证据','conv_id,person_id,evidence_id,时间,方向,会话类型,原文\nCZ,PZ,EZ1,2024-02-01,我,私聊,单行甲\nCZ,PZ,EZ2,2024-02-02,我,私聊,单行乙');
 const specificSheets=map([specificPeople,specificRows,await info('月度','月份,数量\n2024-02,2'),await info('群分类','conv_id,群名\nG9,样例群')]);
 const specificReport=await joinLocalSheets(specificSheets,ok,noop);
 const specificIDs={会话编号:'CZ',人物编号:'PZ',证据编号:'EZ1'};
 assert.equal(csvRecapBinding(specificPeople,specificRows,specificIDs),null);
 assert.equal(csvCardIdentity(specificPeople,specificIDs,new Map()).photoKey,'');
 const tight=csvBind(specificPeople,specificRows,specificIDs);
 assert.equal(tight.length,3);
 const oneRow=await rowsFor(specificRows,tight,'单行');
 assert.deepEqual(oneRow.map(row=>row.value),['单行甲']);
 assert.equal(csvTrackKeys(specificRows,oneRow[0]),null);
 const specificTest=await csvCheckFlow(specificSheets,specificReport,ok,noop);
 assert.equal(specificTest.steps[2].state,'缺条件');
 assert(specificTest.steps[2].note.includes('共用证据编号'));

 const ky={会话编号:'CY',人物编号:'PX'};
 const privateOnly=csvBind(persons,talks,ky);
 assert(privateOnly);
 const privateHits=await rowsFor(talks,privateOnly);
 assert.deepEqual(privateHits.map(h=>h.line),[4]);
 assert.equal(csvBind(talks,rooms,privateHits[0].keys),null);
 assert.deepEqual((await rowsFor(persons,csvBind(talks,persons,privateHits[0].keys))).map(h=>h.line),[3]);
 const groupOnly=csvBind(rooms,talks,{会话编号:'CY'});
 assert(groupOnly);
 const roomHits=await rowsFor(talks,groupOnly);
 assert.deepEqual(roomHits.map(h=>h.line),[8]);
 assert.equal(csvBind(talks,persons,roomHits[0].keys),null);
 assert.equal(csvCardIdentity(talks,roomHits[0].keys,new Map()).photoKey,'');
 const duplicate={会话编号:'CX',人物编号:'PZ'};
 assert.equal(csvBind(persons,talks,duplicate),null);
 assert.equal(csvCardIdentity(persons,duplicate,new Map()).photoKey,'');
 const allHits=await rowsFor(talks,null,'HIDE');
 for(const hit of allHits.filter(h=>[5,6,7,9].includes(h.line))){
  assert(!deskMatch(talks,hit.keys).ok);
  assert.equal(csvBind(talks,persons,hit.keys),null);
  assert.equal(csvBind(talks,rooms,hit.keys),null);
 }
 const twice=await info('群分类','conv_id,分类\nCY,SECRETGROUP\nCY,SECRETGROUP');
 const second=await joinLocalSheets(map([persons,talks,validRows[2],twice]),ok,noop);
 assert.deepEqual(second.groupIssues,{missing:[],repeated:[2,3],ambiguous:[8],bad:[],conflict:[]});
 assert.equal(csvBind(twice,talks,{会话编号:'CY'}),null);
 assert.equal(csvBind(rooms,talks,{会话编号:'CY'}),null);
 assert(!/SAME|HIDE|SECRETGROUP|PX|CY/.test(localSheetReceipt(second).join('')));
 const firstConnection=await joinLocalSheets(map(validRows),ok,noop);
 assert.equal(deskLinks.get(validRows[1]).positions,null);
 assert.equal(firstConnection.profiles.people.linked,1);
 const keysOk={会话编号:'CX',人物编号:'PX'};
 const recap=csvRecapBinding(validRows[0],validRows[1],keysOk);
 assert(recap&&boundKinds.get(recap)==='direct');
 assert.deepEqual((await rowsFor(validRows[1],recap)).map(h=>h.line),[5]); // Protected first row is excluded.
 const mixed=await info('证据','conv_id,person_id,时间,is_me,chat_type,原文\nCX,PX,2024-01-01,1,private,HIDE\nCX,PX,2024-01-02,1,group,HIDE\nCX,PX,2024-01-03,0,,HIDE');
 await joinLocalSheets(map([validRows[0],mixed,validRows[2],validRows[3]]),ok,noop);
 const found=await rowsFor(mixed,null,'HIDE');
 assert.equal(found.length,3);
 const history=await csvTrack(mixed,found[0],ok,noop);
 assert.equal(history.total,1);
 assert.equal(boundKinds.get(history.scope),'direct');
 assert.equal(csvTrackKeys(mixed,found[1]),null);
 assert.equal(csvTrackKeys(mixed,found[2]),null);
 assert.equal(csvRecapBinding(mixed,mixed,found[2].keys),null);
 assert.equal(await joinLocalSheets(map(validRows),()=>false,noop),null);
 await assert.rejects(joinLocalSheets(map([validRows[0],invalid,validRows[2],validRows[3]]),ok,noop),SheetFault);

 // Joining can accumulate the recent-contact index in the same read.
 // A late duplicate message ID must invalidate even an earlier voice cut.
 for(const duplicate of [false,true]){
  const lines=[
   'conv_id,时间,is_me,chat_type,原文,msg_id,voice_transcript',
   'XA,2025-02-03,1,private,单号 T42 报价多少？,Q1,',
   'XA,2025-02-04,0,private,[语音消息],V1,合成样品转写',
   'XZ,2025-02-06,0,private,单号 T58 有库存吗？,Q2,'
  ];
  if(duplicate)lines.push('XA,2025-02-07,0,group,群里另一条消息,V1,');
  const t=await info('证据',lines.join('\r\n'));
  const set=map([t,await info('人物','conv_id,称呼\nXA,合成同名\nXZ,合成同名'),
    await info('月度','月份,数量\n2025-02,'+(lines.length-1)),await info('群分类','conv_id,群名\nXA,合成群')]);
  const slice=t.file.slice.bind(t.file);
  let bytes=0,first;
  t.file.slice=(...args)=>{const b=slice(...args);bytes+=b.size;return b};
  const data=await joinLocalSheets(set,ok,noop,true,scan=>{assert(!first);first=scan});
  assert(first&&first.stats.total===data.counts['证据']);
  assert.equal(bytes,t.file.size);
  assert.equal(csvCircleRecent(t,first).get('我这边').length,1);
  const item=first.sources.get(first.entries[0]).get('手动核实').row;
  assert.equal(csvHintCanRead(set,t,item),!duplicate);
  if(!duplicate)assert.equal((await csvHintRead(set,t,item,ok,noop)).value,'合成样品转写');
  const check=await csvCircleScan(t,null,ok,noop,first.today);
  assert.deepEqual(check.entries,first.entries);
  assert.deepEqual(csvCircleRecent(t,check),csvCircleRecent(t,first));
  let active=true,emitted=false;
  assert.equal(await joinLocalSheets(set,()=>active,name=>{if(name==='证据')active=false},true,()=>{emitted=true}),null);
  assert.equal(emitted,false);
 }


 // A large history must remain searchable without partial or zero counts.
 {
  const t=await info('证据','conv_id,时间,is_me,chat_type,原文\n'+
    Array.from({length:20001},(_,i)=>'B'+i+',2025-01-01,0,private,普通文字').join('\n'));
  const files=map([t,await info('人物','conv_id,称呼\nB1,合成测试'),await info('月度','月份,数量\n2025-01,20001'),
   await info('群分类','conv_id,群名\nBG,合成群')]);
  const joined=await joinLocalSheets(files,ok,noop,true,()=>assert.fail('partial recent list'));
  assert.equal(joined.counts['证据'],20001);
  assert.equal(deskLinks.get(t).briefLimited,true);
  assert.equal(joined.profiles.people.linked,1);
 }
 // An explicit disclosure seeks the exact linked profile, never a namesake.
 for(const encoding of ['utf8','utf16le']){
  const encode=s=>{
   if(encoding==='utf8')return new TextEncoder().encode(s);
   const bytes=new Uint8Array(s.length*2),view=new DataView(bytes.buffer);
   for(let i=0;i<s.length;i++)view.setUint16(i*2,s.charCodeAt(i),encoding==='utf16le');
   return bytes;
  };
  const people=label=>make('人物',encode('\ufeffconv_id,称呼\r\nXA,'+label+'\r\nXZ,同名案例\r\n'));
  const p=await csvInspect(people('同名案例'),true);
  const t=await info('证据','conv_id,时间,is_me,chat_type,原文\nXA,2025-02-03,0,private,单号 T42 报价多少？\nXZ,2025-02-04,0,private,普通文字');
  const files=map([p,t,await info('月度','月份,数量\n2025-02,2'),await info('群分类','conv_id,群名\nXG,合成群')]);
  let first;
  await joinLocalSheets(files,ok,noop,true,scan=>first=scan);
  const binding=first.bindings.get(first.entries[0]);
  const slice=p.file.slice.bind(p.file);
  let bytes=0;
  p.file.slice=(...args)=>{const part=slice(...args);bytes+=part.size;return part};
  assert.equal(await csvCirclePerson(t,p,binding,()=>false),null);
  assert.equal(bytes,0);
  const person=await csvCirclePerson(t,p,binding,ok);
  assert.equal(person.name,'同名案例');assert.equal(person.line,2);assert.equal(person.namesakes,2);
  assert(bytes>0&&bytes<p.file.size/2);
  const changed=people('变更案例');
  assert.equal(p.file.size,changed.size);
  p.file.slice=changed.slice.bind(changed);
  await assert.rejects(csvCirclePerson(t,p,binding,ok),e=>e instanceof SheetFault&&!e.message.includes('案例'));
  await assert.rejects(csvCirclePerson(t,await info('人物','conv_id,称呼\nXA,另一批'),binding,ok),SheetFault);
 }

 // Action, context and direction must all agree. These rows use the
 // normalized side stored by csvSide(), not the text printed in the UI.
 {
  for(const phrase of ['请不要再联系我','別聯繫我','退订','Please do not contact me','STOP messaging me'])
   assert(csvStopRequest(phrase));
  assert(!csvStopRequest('我想联系你核对样品规格'));
  const ask={kind:'提问',side:'其他',topic:'报价、库存',matched:['库存']};
  const label='对方问过的';
  const plan=csvResponsePlan(ask,label);
  assert.equal(plan.action,'拟回复');
  assert.equal(plan.subject,'报价');
  assert(!plan.short.includes('库存')&&!plan.polite.includes('库存'));
  assert.equal(csvResponsePlan(ask,'我问过的'),null);
  for(const alt of [{duplicate:true},{cancel:true},{promised:true},{mediaHint:true},{reason:'需手动查往来'},
    {newer:true},{checkLines:[{}]},{topic:'支付'},{side:'未知'},{progress:['报价']},{askedAgain:['报价']}])
   assert.equal(csvResponsePlan({...ask,...alt},label),null);
  assert.equal(csvResponsePlan({...ask,side:'本人'},'我问过的').action,'拟跟进');
  const pledge={kind:'承诺',side:'其他',topic:'样品'};
  assert.equal(csvResponsePlan(pledge,'对方约期').action,'拟跟进');
  assert.equal(csvResponsePlan({...pledge,side:'本人'},'我的约期').action,'拟回复');
  assert.equal(csvResponsePlan({...pledge,later:[{kind:'完成'}]},'对方约期'),null);
 }
 // Do not copy decoder errors, header names or physical positions into a handoff.
 {
  const scope=validRows.map(x=>x.file);
  const f=body=>Object.assign(new Blob([body]),{name:localSheetNames['证据']});
  // Same public filenames, different sources. An unmarked month is not identity.
  const legacy=Object.entries(deskExampleContents).map(([k,v])=>Object.assign(new Blob([v]),{name:localSheetNames[k]}));
  const labeled=Object.entries(deskExampleContents).map(([k,v])=>Object.assign(new Blob([
    v.split('\n').map((row,i)=>row+(i?',1':',WX_DEMO_377')).join('\r\n')]),{name:localSheetNames[k]}));
  for(const [samples,version] of [[legacy,376],[labeled,377]]){
   await assert.rejects(csvBatchHeaders(samples,ok),/仅供体验/);
   const set=await csvBatchHeaders(samples,ok,noop,true);
   assert.equal(set.size,4);
   for(const entry of set.values()){
    assert.equal(entry.exampleVersion,version);
    assert(!entry.columns.some(i=>entry.headers[i]==='WX_DEMO_377'));
   }
   const trial=await joinLocalSheets(set,ok,noop);
   assert.equal(trial.counts['证据'],11);
   assert.equal(trial.totals.voiceTranscripts,1);
  }
  const replace=(alternate,key)=>scope.map(item=>item.name===localSheetNames[key]?
      alternate.find(f=>f.name===item.name):item);
  for(const role of Object.keys(localSheetNames))
   await assert.rejects(csvBatchHeaders(replace(labeled,role),ok,noop,true),/混选/);
  for(const role of ['人物','证据'])
   await assert.rejects(csvBatchHeaders(replace(legacy,role),ok,noop,true),/混选/);
  assert.equal((await csvBatchHeaders(replace(legacy,'月度'),ok)).size,4);
  const opened=await csvBatchHeaders(scope,ok);
  assert.equal(opened.size,4);
  const cases=[['','empty'],['a,b,b','sameHeading'],['bad','delimiter'],['a,b;c','delimiter'],
   ['a,','noHeading'],['"a,b','unclosed'],['a,b"c','quote'],
   ['a'.repeat(65537),'headerLength'],[Array.from({length:257},(_,i)=>'h'+i).join(','),'limit'],
   [new Uint8Array([239,187,191,97,44,98,10,255]),'encoding']];
  for(const [bytes,code] of cases){
   const list=scope.filter(x=>x.name!==localSheetNames['证据']).concat(f(bytes));
   await assert.rejects(csvBatchHeaders(list,ok),e=>e instanceof CsvBatchFault&&e.issues.length===1&&e.issues[0].code===code);
  }
  let alive=true;
  assert.equal(await csvBatchHeaders(scope,()=>alive,kind=>{if(kind==='人物')alive=false}),null);
  const rejected={name:localSheetNames['证据'],size:5,slice(){throw Error('SECRETROW HIDE UNKNOWN')}};
  await assert.rejects(csvBatchHeaders([rejected,...scope.filter(x=>x.name!==rejected.name)],ok),
   e=>e.issues[0].code==='read'&&!/SECRETROW|HIDE|UNKNOWN/.test(e.message+e.summary));
  // Read failures at the end of the full pass must not publish a partial join.
  for(const ending of ['\r','\n','\r\n']){
   const broken='conv_id,原文'+ending+'CX,"HIDE'+ending+'SECRETROW""ok"'+ending+'CX,bad,more';
   for(const bytes of [broken,new Uint8Array(Array.from('\ufeff'+broken,h=>h.charCodeAt(0)).flatMap(i=>[i&255,i>>8]))]){
    const changed=await csvInspect(f(bytes)),bad=new Map(opened);bad.set('证据',changed);
    await assert.rejects(joinLocalSheets(bad,ok,noop,true),err=>err instanceof CsvBatchFault&&
     err.message.includes('起始行 4')&&err.message.includes('应有 2 列，读到 3 列')&&
     !/CX|HIDE|SECRETROW|起始行|应有/.test(err.summary));
    assert(!deskLinks.has(changed));
   }
  }
  const late=new Blob(['conv_id,原文\n','A,X\n'.repeat(35000),new Uint8Array([255])]);
  const invalid=new Map(opened);invalid.set('证据',await csvInspect(f(late)));
  await assert.rejects(joinLocalSheets(invalid,ok,noop),err=>err.issues?.[0]?.code==='encoding');
  const onlyHead=new Map(opened);onlyHead.set('证据',await csvInspect(f('conv_id,原文\n')));
  await assert.rejects(joinLocalSheets(onlyHead,ok,noop),err=>err.summary.includes('只有表头'));
  console.log('PASS grouped diagnostics, encodings, CR/LF positions, cancellation, no partial link or content leak');
 }
 const scan=await csvReadThrough(map(validRows),ok,noop);
 assert.deepEqual([scan.read,scan.empty,scan.supported],[4,0,6]);
 assert.deepEqual(scan.lines.map(x=>x.records),[1,1,1,2]);
 assert(!/SECRET|HIDE|CX|PX|GX|\.csv|NEXT/.test(JSON.stringify(scan)+csvReadSummary(scan).join('')));
 const partial2=await csvReadThrough(map([validRows[0],validRows[1],m,await info('群分类','conv_id,分类\nX,Y\nshort')]),ok,noop);
 assert.deepEqual([partial2.read,partial2.empty,partial2.lines[2].records,partial2.lines[3].records],[3,1,null,2]);
 assert(csvReadSummary(partial2).join('').includes('起始行 3'));
 await assert.rejects(csvReadThrough(map([validRows[1]]),ok,noop),SheetFault);
 let active=true;
 assert.equal(await csvReadThrough(map(validRows),()=>active,(name)=>{if(name==='人物')active=false}),null);
 assert.deepEqual(receiptStages([1,1,2,0,1,1,0]),['微信备份 · 已登记，待复审 · 手动通过 1/1','Windows 导入与重启 · 有未通过项 · 手动通过 2/4','iPhone 核对与回传 · 部分登记 · 手动通过 1/2']);
 assert(receiptStages(Array(7).fill(0)).every(s=>s.includes('待核实')));
 localTablesGuide('schema');
 const picker4=findEl('input');picker4.files=validRows.slice(0,3).map(x=>x.file);await picker4.onchange();
 assert(!findEl('button','逐行检查四表'));
 picker4.files=validRows.map(x=>x.file);await picker4.onchange();
 assert(!has('读完 4/4')&&!has('SECRETROW'));
 await click('逐行检查四表');
 assert(has('读完 4/4')&&has('证据表 · 2 行')&&!has('SECRET')&&!has('HIDE'));
 const save=findEl('button','保存本机检查摘要');assert(save);
 await click('保存本机检查摘要');assert.equal(downloads.length,1);
 assert(!/SECRET|CX|PX|GX|NEXT|HIDE|\.csv/.test(downloads[0][2]));
 assert(downloads[0][2].includes('未验证聊天内容'));
 await click('查看接入进度');assert.equal(lastNote,'四表逐行检查 · 读完 4/4 · 仅表头 0 份');
 save.onclick();assert.equal(downloads.length,1);
 localTablesGuide('schema');const replacement=findEl('input');replacement.files=validRows.map(x=>x.file);
 await replacement.onchange();const job=click('逐行检查四表');
 await click('清空本次检查');await job;
 assert(!has('读完 4/4')&&!findEl('button','保存本机检查摘要'));
 window.dispatchEvent(new Event('secretarypause'));
 localTablesGuide('schema');
 const file=findEl('input');file.files=[e.file,c.file,g.file,m.file];await file.onchange();
 assert(has('表头支持 6 项查询')&&!has('不应显示')&&!has('HIDE')&&!search());
 await click('进入本机四表查询');assert(search()&&!has('HIDE'));
 window.dispatchEvent(new Event('secretarypause'));
 localTablesGuide('schema');const fresh=findEl('input');
 fresh.files=[e.file,pair.file];await fresh.onchange();
 assert(has('2、3'));await click('清空本次检查');assert(!has('2、3'));
 fresh.files=[e.file,make('月度','a,a')];await fresh.onchange();
 assert(has('表头可读 1 / 2')&&!findEl('button','进入本机四表查询'));
 fresh.files=[e.file];const flight=fresh.onchange();window.dispatchEvent(new Event('pagehide'));await flight;
 assert(!tool.open&&!has('表头支持'));
 location.protocol='https:';location.host='example.invalid';localTablesGuide('schema');assert(!findEl('input'));
}

"""
def check_local_reader():
    # Temporary synthetic files only. The Node module never receives a user path.
    import tempfile
    with tempfile.TemporaryDirectory() as folder:
        base=Path(folder).resolve()
        files=api['FILES']
        (base/files['月度']).write_text('月份,数量\n2024-03,3',encoding='utf-8-sig')
        (base/files['人物']).write_text('conv_id,称呼\nA1,测试甲',encoding='utf-8-sig')
        def invoke(script):
            subprocess.run([node,'-'],cwd=root,check=True,encoding='utf-8',
                input="const dir="+json.dumps(str(base))+";\n"+r"""
const assert=require('node:assert/strict');
const {inspectFolder,verifyFolder,reportFolder}=require('./tools/verify-tables.cjs');
async function check(fn){
 try{await fn()}catch(e){assert(!/测试甲|A1|Z8|\.csv|报价|2024|未泄露/.test(e.message));assert(!e.message.includes(dir));return e.message}
 assert.fail('Expected a local read failure');
}
(async()=>{
"""+script+"\n})().catch(e=>{console.error(e);process.exitCode=1});")
        invoke(r"""
const note=await check(()=>verifyFolder(dir));
assert(note.includes('群分类表')&&note.includes('证据表')&&note.includes('未找到文件'));
const output=[];
await check(()=>reportFolder(dir,'--summary',line=>output.push(line)));
assert.deepEqual(output,[]);
assert.equal(await reportFolder(dir,'--receipt',line=>output.push(line)),1);
assert.equal(output.length,1);
const receipt=JSON.parse(output[0]);
assert.equal(receipt.exitCode,1);assert(!receipt.rows&&!receipt.queries&&!output[0].includes(dir));
assert.equal(receipt.phase,'files');
assert.deepEqual(receipt.diagnostics.map(d=>[d.table,d.code]),[['群分类','missing'],['证据','missing']]);
const where=[];
assert.equal(await reportFolder(require('node:path').join(dir,'private-未泄露'),'--receipt',x=>where.push(JSON.parse(x))),1);
assert.equal(where[0].phase,'directory');
assert.equal(where[0].diagnostics[0].code,'folder');
assert(!JSON.stringify(where).includes('未泄露'));
const open=require('node:fs').openSync;
try{
 require('node:fs').openSync=()=>{const e=new Error('private-未泄露');e.code='EACCES';throw e};
 const denied=[];
 assert.equal(await reportFolder(dir,'--receipt',line=>denied.push(JSON.parse(line))),1);
 assert.equal(denied.length,1);
 assert.deepEqual(denied[0].diagnostics.map(d=>d.code),['busy','busy','missing','missing']);
 assert(!JSON.stringify(denied).includes('未泄露'));
}finally{require('node:fs').openSync=open}
const fs=require('node:fs');
const original=fs.readFileSync;
try{
 fs.readFileSync=()=>{throw new Error('private-未泄露')};
 const unavailable=[];
 assert.equal(await reportFolder(dir,'--receipt',x=>unavailable.push(JSON.parse(x))),1);
 assert.equal(unavailable[0].phase,'version');
 assert(!JSON.stringify(unavailable).includes('未泄露'));
}finally{fs.readFileSync=original}
""")
        (base/files['群分类']).write_text('conv_id,群名\nG1,测试群',encoding='utf-8-sig')
        # The local reader limits a single read to 128 KiB. A valid source
        # row may span multiple chunks, including a split UTF-8 character.
        (base/files['证据']).write_text(
            'conv_id,日期,方向,会话类型,原文,附注\nA1,2024-03-02,我,私聊,单号 Z8 报价多少？,"'
            + '🌱' * 65000 + '\n未泄露"\r\nA1,2024-03-03,对方,私聊,收到,\nG1,2024-03-04,对方,群聊,未泄露,',
            encoding='utf-8-sig')
        invoke(r"""
const reports=[];
const code=await reportFolder(dir,'--receipt',v=>reports.push(JSON.parse(v)));
assert.equal(code,0);
assert.equal(reports[0].passed,5);
assert(reports[0].source.sameProfile);
assert(!/测试甲|Z8|未泄露|🌱/.test(JSON.stringify(reports)));
""")
        (base/files['证据']).write_text(
            'conv_id,日期,方向,会话类型,原文,voice_transcript\nA1,2024-03-02,我,私聊,单号 Z8 报价多少？,隐藏词\n'
            'A1,2024-03-03,对方,私聊,[语音消息],蓝盒样件\nG1,2024-03-04,对方,群聊,未泄露,',encoding='utf-8-sig')
        before={p.name:p.read_bytes() for p in base.iterdir()}
        invoke(r"""
const messages=[];
const result=await inspectFolder(dir,v=>messages.push(v),true);
assert.equal(result.passed,5);assert(result.lines.join('').includes('5/5'));
assert(result.lines.join('').includes('私聊可对应唯一档案的正文 1 行'));
assert(result.lines.join('').includes('群聊可对应唯一分类行的正文 1 行'));
assert(result.lines.join('').includes('未关联证据 0 行'));
assert(!/测试甲|测试群|A1|Z8|G1|2024|报价|未泄露|\.csv/.test(JSON.stringify([result,messages])));
assert(!(await verifyFolder(dir)).join('').includes('本批查询抽查'));
const compact=[],verbose=[];
assert.equal(await reportFolder(dir,'--summary',line=>compact.push(line)),0);
assert.equal(await reportFolder(dir,'--verify-flow',line=>verbose.push(line)),0);
assert.deepEqual(compact,[result.summary]);
const packed=[];
assert.equal(await reportFolder(dir,'--receipt',line=>packed.push(line)),0);
assert.equal(packed.length,1);
const receipt=JSON.parse(packed[0]);
assert.deepEqual(receipt,JSON.parse(JSON.stringify({...result.receipt,exitCode:0})));
assert.equal(receipt.schema,'WX-LOCAL-001/1');
assert.equal(receipt.coverage.voiceMarkers,1);
assert.equal(receipt.coverage.voiceTranscripts,1);
assert(compact[0].includes('可查语音转写 1 / 1 行'));
assert(!/蓝盒样件|隐藏词|voice_transcript/.test(JSON.stringify([result,packed,compact,verbose])));
assert.equal(receipt.months.equal,1);assert.equal(receipt.months.different,0);
assert(!receipt.months.oppositeDifferences);assert.equal(receipt.months.undatedEvidence,0);
assert.equal(receipt.phase,'checked');assert.deepEqual(receipt.diagnostics,[]);
assert.deepEqual(receipt.rows,{monthly:1,people:1,groups:1,evidence:3});
assert.equal(receipt.source.route,'manual');assert(receipt.source.sameProfile&&receipt.source.manual);
assert.equal(receipt.queries.length,5);assert.equal(receipt.passed,5);
assert([receipt.windowsInterface,receipt.iphoneRoundTrip,receipt.completeness].every(x=>x==='未验证'));
assert.equal(compact[0],verbose.at(-1));
assert(compact[0].includes('命令行只读抽查')&&compact[0].includes('查询 5/5'));
assert(compact[0].includes('已关联可查 · 私聊正文 1 · 私聊文本 0 · 群聊正文 1 · 群聊文本 0'));
assert(compact[0].includes('来源抽查首条 · 正文列'));
assert(compact[0].includes('私聊逐行核对 · 可核日期和方向 1 / 2 行（本人 1 · 对方 0）'));
assert(compact[0].includes('群聊逐行核对 · 可核日期 1 / 1 行'));
assert(compact[0].includes('私聊档案 · 已关联 1 份 · 有正文 1'));
assert(compact[0].includes('双方都有 0 · 仅本人 1 · 仅对方 0 · 方向待核 0 · 日期待核 0'));
assert(compact[0].includes('群聊分类 · 已关联 1 个 · 有正文 1'));
assert(compact[0].includes('证据有日期的月份 1 个')&&compact[0].includes('两表可比 1 个月'));
assert(compact[0].startsWith('WX-LOCAL-001 · V0.385 · '));
assert(!compact[0].includes('%')&&!compact[0].includes(dir)&&!compact[0].includes('第 2 行'));
await assert.rejects(reportFolder(dir,'--unknown',line=>compact.push(line)),/mode/);
assert.equal(compact.length,1);
""")
        assert before=={p.name:p.read_bytes() for p in base.iterdir()}
        invoke(r"""
const fs=require('node:fs'),path=require('node:path');
let changed=false;
const msg=await check(()=>inspectFolder(dir,label=>{
 if(!changed&&label.includes('查询抽查')){
  changed=true;
  fs.appendFileSync(path.join(dir,'老C-群分类清单.csv'),'\nG2,未泄露');
 }
},true));
assert(changed&&msg.includes('群分类表')&&msg.includes('变化'));
const original=fs.lstatSync;
let reads=0;
try{
 fs.lstatSync=(file,...args)=>{
   const stat=original(file,...args);
   if(file.endsWith('老C-evidence.csv')&&++reads===4)stat.mtimeNs+=1000n;
   return stat;
 };
 const updates=[];
 assert.equal(await reportFolder(dir,'--receipt',line=>updates.push(JSON.parse(line))),1);
 assert.equal(updates.length,1);
 assert.equal(updates[0].phase,'query');
 assert.equal(updates[0].diagnostics[0].code,'changed');
 assert.equal(updates[0].diagnostics[0].table,'证据');
 assert(!updates[0].rows&&!updates[0].queries&&!updates[0].source);
}finally{fs.lstatSync=original}
""")
        (base/files['证据']).write_text('conv_id,日期,方向,会话类型,摘要\nA1,2024-03-02,我,私聊,未泄露',encoding='utf-8')
        invoke(r"""
const partial=[];
assert.equal(await reportFolder(dir,'--summary',line=>partial.push(line)),3);
assert.equal(partial.length,1);
const short=[];
assert.equal(await reportFolder(dir,'--receipt',line=>short.push(line)),3);
assert.equal(short.length,1);
const receipt=JSON.parse(short[0]);
assert.equal(receipt.exitCode,3);assert.equal(receipt.passed,0);
assert.equal(receipt.phase,'checked');
assert.deepEqual(receipt.diagnostics.map(x=>[x.table,x.field,x.code]),[['证据','正文或文本','summaryOnly']]);
assert(partial[0].includes('证据表 · 正文或文本 · 只有摘要可查'));
assert.equal(receipt.source.route,'none');assert(!receipt.source.sameProfile);
assert(!/未泄露|测试甲|2024/.test(short[0]));
assert(partial[0].includes('查询 0/5')&&partial[0].includes('摘要 1')&&!/未泄露|测试甲|2024/.test(partial[0]));
""")
        (base/files['证据']).write_text('原文,原文\n未泄露,测试甲',encoding='utf-8')
        invoke("assert((await check(()=>verifyFolder(dir))).includes('证据表'));")
        (base/files['人物']).write_text('未泄露,\nA1,测试甲',encoding='utf-8')
        invoke(r"""
const out=[];
const msg=await check(()=>reportFolder(dir,'--summary',v=>out.push(v)));
assert.deepEqual(out,[]);
assert(msg.includes('人物表 · 列名为空')&&msg.includes('证据表 · 列名重复'));
assert(msg.includes('未执行五项抽查')&&!msg.includes('起始行'));
assert.equal(await reportFolder(dir,'--receipt',v=>out.push(v)),1);
assert.equal(out.length,1);const report=JSON.parse(out[0]);
assert.equal(report.phase,'header');
assert.deepEqual(report.diagnostics.map(x=>[x.table,x.code]),[['人物','noHeading'],['证据','sameHeading']]);
assert(!report.rows&&!report.queries&&!report.passed);
assert(!/测试甲|未泄露|起始行|[.]csv|A1|第 2 行/.test(out[0]));
""")
        (base/files['人物']).write_text('conv_id,称呼\nA1,"测试甲\n未泄露',encoding='utf-8')
        (base/files['证据']).write_text('conv_id,原文\nA1,"未泄露\n报价"\nA1,多列,未泄露',encoding='utf-8')
        state={p.name:p.read_bytes() for p in base.iterdir()}
        invoke(r"""
const local=await check(()=>reportFolder(dir,'--verify-flow',()=>{}));
const out=[];
const brief=await check(()=>reportFolder(dir,'--summary',v=>out.push(v)));
assert.deepEqual(out,[]);
assert(local.includes('人物表 · 引号未闭合 · 起始行 2'));
assert(local.includes('证据表 · 列数不符（应有 2 列，读到 3 列） · 起始行 4'));
assert(brief.includes('人物表 · 引号未闭合')&&brief.includes('证据表 · 列数不符'));
assert(!/起始行|应有|读到|多列|查询 [0-9]/.test(brief));
assert.equal(await reportFolder(dir,'--receipt',v=>out.push(v)),1);
assert.equal(out.length,1);const report=JSON.parse(out[0]);
assert.equal(report.phase,'rows');
assert.deepEqual(report.diagnostics.map(x=>[x.table,x.code]),[['人物','unclosed'],['证据','width']]);
assert(!report.queries&&!report.rows&&!report.coverage);
assert(!/未泄露|起始行|应有|读到|多列|第 4 行|A1|测试甲|报价|[.]csv/.test(out[0]));
assert(brief.startsWith('WX-LOCAL-001 · V0.385 · 逐行检查未通过'));
""")
        assert state=={p.name:p.read_bytes() for p in base.iterdir()}
        print('PASS local reader, missing files, privacy, no writes and changed source')



if __name__=='__main__':
    check_local_reader()
    run_checks(checks,adapter)
    webcrypto="if(!globalThis.crypto)globalThis.crypto=require('node:crypto').webcrypto;\n"
    run_checks(webcrypto+adapter.split('async function setup()')[0],schema+"runSchema().then(()=>console.log('PASS header checks, monthly row quality and isolation')).catch(e=>{console.error(e);process.exitCode=1});")

if __name__=='__main__':
    run_checks('',r"""
const assert=require('node:assert/strict');
if(!globalThis.crypto)globalThis.crypto=require('node:crypto').webcrypto;
const localStamp=d=>d.toISOString().slice(0,16);
(async()=>{
 const yes=()=>true,nop=()=>{},instant=Date.UTC(2026,0,5,11,20);
 const body=['conv_id,person_id,时间,is_me,chat_type,原文,msg_id',
 'CX,PX,2024-02-01,0,private,单号 Q1 有库存吗？,M1',
 'CX,PX,2024-02-02,1,private,单号 Q2 我明天发货,M2',
 'CX,PX,2024-02-03,1,private,单号 Q3 我明天寄样品,M3',
 'CX,PX,2024-02-04,0,private,单号 Q4 我明天发货,M4',
 'CX,PX,2024-02-05,1,private,单号 Q5 报价多少？,M5',
 'CX,PX,2024-02-06,1,private,单号 Q6 我明天发货,M6',
 'CX,PX,2024-02-07,0,private,单号 Q7 我明天发货,M7',
 'CX,PX,2024-02-08,1,private,单号 Q8 运费多少？,M8',
 'CX,PX,2024-02-09,1,private,单号 Q2 我改到明天发货,M9',
 'CX,PX,2024-02-10,1,private,单号 Q3 我已寄样品,M10',
 'CX,PX,2024-02-11,1,private,单号 Q4 订单取消了,M11',
 'CX,PX,2024-02-12,0,private,单号 Q5 报价 AUD 30,M12',
 'CX,PX,2024-02-13,1,group,单号 Q1 有库存,M13',
 'CX,PA,2024-02-14,1,private,单号 Q1 有库存,M14',
 'CX,PX,2024-02-15,0,private,单号 Q8 运费 AUD 18,M15'];
 let read=0,total=0;
 const files=new Map();
 for(const [role,value] of [['证据',body.join('\n')],['人物','conv_id,person_id,称呼\nCX,PX,合成人物'],['群分类','conv_id,群名\nCX,虚构群'],['月度','月份,数量\n2024-02,15']]){
  const blob=new Blob([value]);
  const obj={name:localSheetNames[role],size:blob.size,slice(a,b){const part=blob.slice(a,b);if(role==='证据')read+=part.size;return part}};
  if(role==='证据')total=obj.size;
  files.set(role,await csvInspect(obj));
 }
 await joinLocalSheets(files,yes,nop);
 const t=files.get('证据'),items=[],fields=csvReviewFields(t,false);
 for(let i=1;i<=8;i++){
  const found=csvOriginCandidate(t,fields,body[i].split(','),i+1);
  items.push({time:instant+60000*i,link:await csvSealCandidate(found),task:'私人自填标题'});
 }
 const batch=await csvBatchVerify(t,items,yes,nop);
 const copy=JSON.stringify(items);
 read=0;
 const slots=await csvPocketCheck(t,batch,items,yes,nop);
 assert.equal(read,total);
 assert.deepEqual(slots.map(x=>!!x.title),[true,false,false,false,false,true,true,false]);
 assert.deepEqual(slots.map(s=>s.hold||''),['','提到改期，请核对新日期','提到已办理，请核实实际进展',
  '提到取消整单，请核对原句','有同题答复线索','','','有同题答复线索']);
 const selected=slots.filter(s=>s.title),rows=csvPocketRows(selected,items);
 assert.deepEqual(rows.map(row=>row[2]),['核对待回复问题 · 库存','核对我的承诺 · 发货','确认对方进展 · 发货']);
 assert(rows.every(row=>row.length===3));
 assert(!/CX|PX|单号|Q\d|M\d|自填|姓名|合成人物|2024|csv1|有库存吗/.test(JSON.stringify(rows)));
 assert.equal(JSON.stringify(items),copy);
 assert.equal(csvPocketRows([slots[1]],items),null);
 assert.equal(csvPocketRows([selected[0],selected[0]],items),null);
 assert.equal(csvPocketRows(selected,items.concat({...items[0]})),null);
 for(const field of [{paused:true},{done:true},{link:items[1].link},{time:instant}]){
  const prior={...items[0]};Object.assign(items[0],field);
  assert.equal(csvPocketRows(selected,items),null);Object.assign(items[0],prior);
  delete items[0].paused;delete items[0].done;
 }
 const again=(file=null,chosen=selected,valid=yes,cb=nop)=>csvReceiptReview(t,chosen,items,valid,cb,file);
 const updated=(add=[],transform=s=>s,name=localSheetNames['证据'])=>Object.assign(
  new Blob([transform(body.concat(add).join('\n'))]),{name});
 read=0;
 assert.deepEqual(await again(),['','','']);assert.equal(read,total);
 const later=updated(['CX,PX,2024-02-17,1,private,单号 Q1 已有库存,M16',
  'CX,PX,2024-02-18,1,private,单号 Q1 有库存,M17',
  'CX,PX,2024-02-19,1,private,单号 Q6 我改到明天发货,M18',
  'CX,PX,2024-02-20,1,private,单号 Q7 订单取消了,M19']);
 const notes=await again(later);
 assert.deepEqual(notes,['有同题答复线索','提到改期，请核对新日期','提到取消整单，请核对原句']);
 assert(!/CX|PX|单号|Q\d|M\d|自填|姓名|合成人物|2024|csv1|有库存/.test(JSON.stringify(notes)));
 assert.deepEqual(await again(updated(['CX,PX,2024-02-17,1,private,单号 Q1 我查一下,M16'])),['同单后续已变化','','']);
 assert.deepEqual(await again(updated(['CX,PR,2024-02-17,1,private,单号 Q1 有库存,M16',
  'CX,PX,2024-02-18,1,group,单号 Q1 有库存,M17'])),['','','']);
 assert.deepEqual(await again(updated([],s=>s.replace('有库存吗','有现货吗'))),['原行或提醒状态待核','','']);
 assert.deepEqual(await again(updated([],s=>s.replace('Q1 有库存吗','Q1 有库存吗？运费多少'))),['原行或提醒状态待核','','']);
 assert.deepEqual(await again(),['','','']);assert.equal(JSON.stringify(items),copy);
 const scoped=updated(['CX,PX,2024-02-17,1,private,单号 Q1 收到,M16']);
 const scopedTable=await csvInspect(scoped);
 await joinLocalSheets(new Map([...files,['证据',scopedTable]]),yes,nop);
 const scopeReceipt=await csvPocketCheck(scopedTable,await csvBatchVerify(scopedTable,items,yes,nop),items,yes,nop);
 const kept=scopeReceipt.filter(s=>s.title);
 assert.equal(kept.length,3);
 const edited=updated(['CX,PX,2024-02-17,1,private,单号 Q1 好的,M16']);
 assert.deepEqual(await csvReceiptReview(scopedTable,kept,items,yes,nop,edited),['同单后续已变化','','']);
 assert.deepEqual(await csvReceiptReview(scopedTable,kept,items,yes,nop),['','','']);
 deskLinks.delete(scopedTable);
 await assert.rejects(csvReceiptReview(scopedTable,kept,items,yes,nop),SheetFault);
 for(const bad of [updated([],s=>s.slice(0,100)),updated([],s=>s.replace('msg_id','message_id')),
    updated([],s=>s,'other.csv'),updated(['"truncated'])])await assert.rejects(again(bad));
 await assert.rejects(again(null,[{...selected[0]}]),SheetFault);
 await assert.rejects(again(null,[selected[0],selected[0]]),SheetFault);
 assert.equal(await again(null,selected,()=>false),null);
 let active=true;
 const cancelled=again(null,selected,()=>active);active=false;assert.equal(await cancelled,null);
 const saved=t.file;
 const race=again();t.file=updated();assert.equal(await race,null);t.file=saved;
 const ref=items[0].link;items[0].link=ref.slice(0,-1)+(ref.endsWith('0')?'1':'0');
 assert(!(await csvPocketCheck(t,batch,items,yes,nop))[0].title);items[0].link=ref;
 assert.equal(await csvPocketCheck(t,batch,items,()=>false,nop),null);
 await assert.rejects(csvPocketCheck(t,batch.concat(batch[0]),items,yes,nop),SheetFault);
 deskLinks.delete(t);
 await assert.rejects(csvPocketCheck(t,batch,items,yes,nop),SheetFault);
 console.log('PASS one scan for pocket, reminder changes, cancellation, cross-chat isolation, duplicates and privacy');
})().catch(e=>{console.error(e);process.exitCode=1})
""")

if __name__=='__main__' and '--scale' in sys.argv:
    scale=r"""
const assert=require('node:assert/strict');
(async()=>{
 const files=new Map(),ok=()=>true,nop=()=>{};
 let bytes=0;
 async function add(k,parts){
  const b=new Blob(parts);
  const file={name:localSheetNames[k],size:b.size,slice(a,c){
   const chunk=b.slice(a,c);if(k==='证据')bytes+=chunk.size;return chunk;
  }};
  files.set(k,await csvInspect(file));
  return b.size;
 }
 await add('月度',['月份,数量\n2025-02,2000000']);
 const people=['conv_id,称呼\n'],groups=['conv_id,群名\n'];
 const records=['conv_id,日期,方向,会话类型,原文\n'];
 for(let i=0;i<2000;i++){
  groups.push('G'+i+',虚构群名\n');
  records.push(('G'+i+',2025-02-01,对方,群聊,[图片]\n').repeat(i===1999?799:800));
 }
 for(let i=0;i<4000;i++){
  people.push('C'+i+',虚构同名\n');
  records.push(('C'+i+',2025-02-03,对方,私聊,样例往来\n').repeat(i===0?99:100));
 }
 records.push('C0,2025-02-04,我,私聊,单号 S1 报价多少？\nG1999,2025-02-04,对方,群聊,末行抽查\n');
 await add('人物',people);await add('群分类',groups);
 const size=await add('证据',records);records.length=0;
 bytes=0;
 const start=performance.now();
 const data=await joinLocalSheets(files,ok,nop,true);
 assert.equal(bytes,size);
 assert.equal(data.reach.direct.linkedFull,400000);
 assert.equal(data.reach.group.linkedFull,1);
 assert.equal(data.reach.group.media,1599999);
 assert.equal(data.profiles.people.linked,4000);
 assert.deepEqual(data.profiles.names,{usable:4000,shared:4000,sets:1,unavailable:0});
 assert.equal(data.totals.uniqueGroups,2000);
 assert.deepEqual(data.roster.direct,{matched:4000,full:4000,text:0,none:0,unlabeled:0});
 assert.deepEqual(data.roster.group,{matched:2000,full:1,text:0,none:1999,unlabeled:0});
 assert.deepEqual(data.directions,{both:1,mine:0,theirs:3999,noSide:0,noDay:0});
 assert.deepEqual(data.rowChecks.direct,{mine:1,other:399999,noWords:0,noSide:0,noDay:0});
 assert.deepEqual(data.rowChecks.group,{dated:1,noWords:1599999,noDay:0});
 const gaps=deskLinks.get(files.get('证据')).rowExamples;
 assert.equal(gaps.size,1);assert.deepEqual(gaps.get('group-noWords'),[2,3,4]);
 const annual=csvYearIndex(data);
 assert.deepEqual(annual.summary,{dated:1,mine:1,other:1,group:1,unlisted:0});
 const feb=annual.byMonth.get('2025-02');
 assert.deepEqual(feb.checked,{mine:1,other:399999,group:1});
 const samplesIndex=deskLinks.get(files.get('证据')).rosterPages;
 assert.equal(samplesIndex.read('directions-both',0).rows[0].related[0],2000000);
 assert.equal(samplesIndex.read('directions-theirs',499).rows.at(-1).line,4001);
 assert.equal(samplesIndex.read('group-none',249).rows.at(-1).line,2000);
 assert.equal(samplesIndex.read('group-full',0).rows[0].related[0],2000001);
 console.log('PASS single evidence pass, 2000000 rows, 4000 profiles and 2000 groups',Math.round(performance.now()-start),'ms');
 bytes=0;
 const personal=await csvMonthPeek(files.get('证据'),feb,'linked-mine',ok);
 assert.equal(personal.line,2000000);assert.equal(personal.side,'本人');
 assert.equal(bytes,Buffer.byteLength('C0,2025-02-04,我,私聊,单号 S1 报价多少？'));
 console.log('PASS 2M attributable month sample read',bytes,'bytes');
 bytes=0;
 const tail=await csvMonthPeek(files.get('证据'),data.report.records[0],'group-full',ok);
 assert.equal(tail.line,2000001);
 assert.equal(tail.value,'末行抽查');
 assert.equal(bytes,Buffer.byteLength('G1999,2025-02-04,对方,群聊,末行抽查'));
 console.log('PASS 2M final monthly sample, one row read',bytes,'bytes');
 const seen=new Set();
 const result=await csvCheckFlow(files,data,ok,stage=>{
  if(!seen.has(stage)){console.log('sample',stage,Math.round(performance.now()-start),'ms');seen.add(stage)}
 });
 assert.equal(result.passed,5);
 assert(!/虚构|样例|末行|G1999|报价/.test([...localSheetReceipt(data),...csvFlowReceipt(result)].join('')));
 console.log('PASS 5/5 queries including final group row',Math.round(performance.now()-start),'ms');
 bytes=0;
 const reopened=await csvWalkOpen(files,result.route,ok,nop);
 assert.equal(reopened.rows[0].line,2000000);
 assert.equal(csvWalkProfile(files,reopened).namesakes,4000);
 assert.equal(bytes,Buffer.byteLength('C0,2025-02-04,我,私聊,单号 S1 报价多少？'));
 console.log('PASS follow-up source near end of 2M rows, one evidence row read',bytes,'bytes');
 bytes=0;
 const evidence=files.get('证据');
 const recent=await csvCircleScan(evidence,null,ok,nop,'2025-02-05');
 assert.equal(bytes,size);
 const picks=csvCircleRecent(evidence,recent);
 assert.deepEqual([...picks.values()].map(list=>list.length),[0,1,0]);
 assert.equal(picks.get('等对方')[0].line,2000000);
 assert.equal(bytes,size);
 console.log('PASS recent follow-up, 2M rows, one pass across all lanes');
 const focus=picks.get('等对方')[0];
 for(let i=0;i<2;i++){
  bytes=0;
  const preview=await csvCircleRead(evidence,recent,focus.p,focus.labels[0],ok,nop,true);
  assert.deepEqual(preview.hits.map(h=>[h.line,h.value]),[[2000000,'单号 S1 报价多少？']]);
  assert.equal(bytes,Buffer.byteLength('C0,2025-02-04,我,私聊,单号 S1 报价多少？'));
 }
 console.log('PASS recent follow-up preview and reopen, one source row each',bytes,'bytes');
 bytes=0;
 const personScope=recent.bindings.get(focus.p);
 const recap=await csvContactScan(evidence,personScope,ok,nop);
 assert.equal(bytes,size);
 for(let i=0;i<2;i++){
  bytes=0;
  const single=await csvContactSources(evidence,personScope,[recap.asks.rows[0]],ok,nop,true);
  assert.deepEqual(single.hits.map(h=>[h.line,h.value]),[[2000000,'单号 S1 报价多少？']]);
  assert.equal(bytes,Buffer.byteLength('C0,2025-02-04,我,私聊,单号 S1 报价多少？'));
 }
 console.log('PASS contact recap and reopen, one source row each',bytes,'bytes');
 // Prove that preparing a reminder at the end of a large export needs
 // just one more pass including subsequent events, not a scan per reminder.
 if(!globalThis.crypto)globalThis.crypto=require('node:crypto').webcrypto;
 const candidate=csvOriginCandidate(evidence,csvReviewFields(evidence,false),
  ['C0','2025-02-04','我','私聊','单号 S1 报价多少？'],2000000);
 const alerts=[{link:await csvSealCandidate(candidate),time:Date.UTC(2026,0,1,0,1)}];
 const verified=await csvBatchVerify(evidence,alerts,ok,nop);
 bytes=0;
 const reopenedOrigin=await csvReopenReminder(evidence,verified[0].hit,alerts[0].link,ok);
 assert.equal(reopenedOrigin.value,candidate.hit.value);
 assert.equal(bytes,Buffer.byteLength('C0,2025-02-04,我,私聊,单号 S1 报价多少？'));
 console.log('PASS reopen verified reminder at end of 2M rows',bytes,'bytes');
 bytes=0;
 const handoff=await csvPocketCheck(evidence,verified,alerts,ok,nop);
 assert.equal(bytes,size);
 assert.equal(handoff[0].title,'核对对方答复 · 报价');
 console.log('PASS pocket source and later events in one pass, 2M rows');
 bytes=0;
 assert.deepEqual(await csvReceiptReview(evidence,handoff,alerts,ok,nop),['']);
 assert.equal(bytes,size);
 console.log('PASS receipt recheck across 2M rows, one pass');
 // Exercise the worst index width on a separate synthetic full-size batch.
 const positions=csvIssueIndex();
 for(let i=0;i<2000000;i++)positions.add('repeated',2+i*2,3,6);
 assert.equal(positions.locate('repeated',4000000),249999);
 assert.equal(positions.locate('repeated',3999999),-1);
 assert.equal(positions.read('repeated',250000),null);
 assert.deepEqual(positions.read('repeated',249999).rows.at(-1),{line:4000000,related:[3,6]});
 positions.clear();assert.equal(positions.locate('repeated',2),-1);
 console.log('PASS 2M issue positions, sparse physical lines, last page, mismatched lookup and clear');
})().catch(e=>{console.error(e);process.exitCode=1})
"""
    subprocess.run([node,'--max-old-space-size=160','-'],input=panel+scale,encoding='utf-8',check=True)

def check_voice_sources(page):
    """Exercise only synthetic four-sheet inputs on an unconnected local desk."""
    def sample(name,body):
        return dict(name=api['FILES'][name],mimeType='text/csv',buffer=body.encode())
    def press(name):
        page.get_by_role('button',name=name,exact=True).click()
    page.click('#deskStart')
    page.set_input_files('.deskSetup input[type=file]',[
        sample('月度','月份,数量\n2024-02,5'),
        sample('人物','conv_id,person_id,称呼\nCA,PA,示例小雨\nCB,PB,重复甲\nCB,PB,重复乙'),
        sample('群分类','conv_id,群名,分类\nGA,示例群甲,其他\nCA,蓝盒讨论群,样品讨论'),
        sample('证据','conv_id,person_id,时间,is_me,chat_type,原文,msg_id,voice_transcript\n'
               'CA,PA,2024-02-01,1,private,[语音消息],V1,蓝盒请核对样件\n'
               'CA,PA,2024-02-02,0,group,[语音],V2,蓝盒先看包装\n'
               'CB,PB,2024-02-03,?,private,[语音],V3,蓝盒检查附件\n'
               'CA,,2024-02-04,0,private,[语音],V4,蓝盒查看说明\n'
               'CA,PA,2024-02-05,?,unknown,[语音],V5,蓝盒备选方案')])
    page.locator('.deskTabs button').nth(1).click()
    page.evaluate("""() => {
      const id=csvCardIdentity(sheetDesk.files.get('人物'),{会话编号:'CA',人物编号:'PA'},sheetDesk.aliases);
      const c=document.createElement('canvas');c.width=c.height=112;
      const ctx=c.getContext('2d');const bg=ctx.createLinearGradient(0,0,112,112);
      bg.addColorStop(0,'#137688');bg.addColorStop(1,'#064767');ctx.fillStyle=bg;ctx.fillRect(0,0,112,112);
      ctx.fillStyle='white';ctx.textAlign='center';ctx.textBaseline='middle';ctx.font='bold 61px sans-serif';ctx.fillText('雨',56,57);
      sheetDesk.photos.set(id.photoKey,c.toDataURL('image/jpeg').split(',')[1]);
    }""")
    page.fill('.deskFind input','蓝盒')
    press('查记录')
    local=page.locator('.localSheet')
    local.get_by_text('命中 5 行',exact=False).wait_for()
    cards=local.locator('details').filter(has=page.locator('summary').filter(has_text='语音转写 · 证据表第'))
    assert cards.count()==5
    assert not any(s in local.text_content() for s in ('请核对样件','先看包装','示例小雨','蓝盒讨论群','CA','PA','CB'))
    a,b=cards.nth(0),cards.nth(1)
    assert '私聊' in a.inner_text() and '本人发言' in a.inner_text()
    assert '群聊' in b.inner_text() and '其他发言' in b.inner_text()
    assert '方向未知' in cards.nth(2).inner_text()
    a.locator('summary').click()
    a.get_by_text('蓝盒请核对样件',exact=True).wait_for()
    press('查看来源档案')
    a.get_by_text('示例小雨',exact=True).wait_for()
    a.locator('canvas[data-photo=true]').wait_for()
    assert '人物表第 2 行' in a.inner_text() and '发言人' in a.inner_text()
    assert '请核对样件' not in local.text_content() and not b.locator('canvas').count()
    press('返回原检索')
    a.get_by_text('蓝盒请核对样件',exact=True).wait_for()
    assert '示例小雨' not in local.text_content() and local.locator('input[type=search]').input_value()=='蓝盒'
    a.locator('summary').click()
    a.locator('.sheetCell').wait_for(state='detached')
    b.locator('summary').click()
    b.get_by_text('蓝盒先看包装',exact=True).wait_for()
    press('查看群分类')
    b.get_by_text('蓝盒讨论群 · 样品讨论',exact=True).wait_for()
    assert '群分类表第 3 行' in b.inner_text() and '发言人' in b.inner_text()
    assert not b.locator('canvas').count() and not b.get_by_role('button',name='查看来源档案').count()
    assert page.evaluate('tool.scrollWidth<=tool.clientWidth')
    b.locator('summary').click()
    b.get_by_text('蓝盒讨论群 · 样品讨论',exact=True).wait_for(state='detached')
    for i,reason in enumerate(('编号组合重复','没有唯一且匹配的私聊档案','会话类型不明确'),2):
        card=cards.nth(i)
        card.locator('summary').click()
        card.locator('.sheetCell').wait_for()
        assert reason in card.inner_text() and not card.locator('button,canvas').count()
    assert not any(s in local.text_content() for s in ('重复甲','起草跟进提醒','先看包装','请核对样件','示例小雨'))
    press('停止并清空')
    assert not cards.count() and '检查附件' not in local.text_content()
    page.click('#toolClose')
    page.locator('.deskFind input').fill('示例小雨')
    press('查人')
    person=local.locator('summary').filter(has_text='示例小雨').first
    person.click()
    press('查这位的语音')
    word=local.get_by_label('本机检索词')
    assert word.input_value()=='' and word.evaluate('e=>e===document.activeElement')
    press('搜索')
    assert '请输入语音关键词' in local.inner_text() and not cards.count()
    word.fill('蓝盒')
    word.press('Enter')
    cards.first.wait_for()
    assert cards.count()==1 and '请核对样件' not in local.text_content()
    cards.first.locator('summary').click()
    cards.first.get_by_text('蓝盒请核对样件',exact=True).wait_for()
    assert all(text not in local.text_content() for text in ('先看包装','检查附件','查看说明','备选方案'))
    press('查看来源档案')
    cards.first.locator('canvas[data-photo=true]').wait_for()
    press('返回原检索')
    cards.first.get_by_text('蓝盒请核对样件',exact=True).wait_for()
    press('返回上次查询')
    person.wait_for()
    assert person.evaluate('el=>!el.parentElement.open && el===document.activeElement')
    assert word.input_value()=='示例小雨' and not cards.count()
    page.click('#toolClose')
    press('断开并返回')
    assert page.evaluate("!sheetDesk && !document.querySelector('#localDesk').textContent")
    print('PASS browser voice links, direction, private photo, group label, ambiguity, back, collapse and clear')

def check_followup_voice(page):
    """One direct question with a nearby private recording and a group decoy."""
    def sample(name,body):
        return dict(name=api['FILES'][name],mimeType='text/csv',buffer=body.encode())
    def press(name):
        page.get_by_role('button',name=name,exact=True).click()
    value='蓝色样品还要核对尺寸，明早给你报价。'
    def connect(reverse=0):
        page.click('#deskStart')
        page.set_input_files('.deskSetup input[type=file]',[
            sample('月度','月份,数量\n2024-02,3'),
            sample('人物','conv_id,person_id,称呼\nA1,P1,示例小雨'),
            sample('群分类','conv_id,群名\nA1,示例讨论群'),
            sample('证据','conv_id,person_id,时间,is_me,chat_type,原文,msg_id,voice_transcript\n'
                   'A1,P1,2024-02-03 10:32:00,'+str(reverse)+',private,[语音消息],V1,'+value+'\n'
                   'A1,P1,2024-02-02 18:36:00,'+str(1-reverse)+',private,单号 Q1 报价多少？,M1,文字行旁注\n'
                   'A1,P1,2024-02-03 10:33:00,0,group,[语音消息],V2,群聊旁注')])
    connect()
    def open_voice(side='对方'):
        button=page.locator('.hintVoice button')
        button.wait_for()
        assert button.get_attribute('aria-expanded')=='false' and value not in page.locator('body').text_content()
        press('核对语音转写')
        box=page.locator('.hintVoice')
        box.get_by_text(value,exact=True).wait_for()
        assert side+' · 2024-02-03 · 证据表第 2 行' in box.inner_text()
        assert '旁注' not in page.locator('#toolBody').text_content() and button.get_attribute('aria-expanded')=='true'
        assert page.evaluate('tool.scrollWidth<=tool.clientWidth')
        assert page.evaluate("s=>![JSON.stringify(localStorage),JSON.stringify(sessionStorage),task.value].some(x=>x.includes(s))",value)
    press('查看核对结果')
    press('抽查本批查询')
    press('在本机核对这条跟进')
    open_voice()
    press('收起语音转写')
    assert value not in page.locator('body').text_content()
    page.get_by_text('查看交接摘要',exact=True).click()
    assert value not in page.get_by_label('四表交接摘要',exact=True).input_value()
    page.click('#toolClose')
    page.locator('.deskTabs button').nth(2).click()
    page.locator('.deskGrid button').first.click()
    press('核对第 3 行及后续')
    open_voice()
    press('收起本条原句')
    assert not page.locator('.hintVoice').count()
    page.click('#toolClose')
    page.locator('.deskGrid button').nth(1).click()
    press('媒体待核 · 1')
    press('查看第 3 行及后续')
    open_voice()
    assert '媒体待核 · 1' in page.inner_text('#toolBody') and '可选关联原句' not in page.inner_text('#toolBody')
    press('收起语音转写')
    # Closing and reopening must invalidate any earlier slow read.
    page.evaluate("""() => {
      window.savedHint=csvHintRead;
      csvHintRead=()=>new Promise(resolve=>{window.lastRead=resolve});
    }""")
    press('核对语音转写')
    press('收起语音转写')
    page.evaluate("() => {csvHintRead=window.savedHint;lastRead({value:'过期结果',side:'本人',date:'2024-02-01',line:8})}")
    assert '过期结果' not in page.locator('body').text_content()
    open_voice()
    page.click('#toolClose')
    press('断开并返回')
    assert value not in page.locator('body').text_content() and not page.locator('.hintVoice').count()
    connect(1)
    page.locator('.deskTabs button').nth(2).click()
    page.locator('.deskGrid button').nth(1).click()
    press('媒体待核 · 1')
    press('查看第 3 行及后续')
    open_voice('我')
    assert '对方实际说了什么' not in page.inner_text('#toolBody')
    page.click('#toolClose')
    press('断开并返回')
    print('PASS explicit local voice review, handoff, follow-up, question, late read and disconnect')

if __name__=='__main__' and ('--browser' in sys.argv or '--local-browser' in sys.argv):
    from contextlib import contextmanager
    from threading import Thread

    @contextmanager
    def test_url():
        if '--local-browser' not in sys.argv:
            yield (root/'Secretary.html').as_uri()
            return
        http=runpy.run_path(str(root/'serve.py'))
        with http['LocalServer'](('127.0.0.1',0),http['Viewer']) as server:
            thread=Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                yield f'http://127.0.0.1:{server.server_port}/'
            finally:
                server.shutdown()
                thread.join()

    from playwright.sync_api import sync_playwright
    with test_url() as url, sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=shutil.which('chromium'))
        page=browser.new_page(viewport={'width':1000,'height':820})
        page.set_default_timeout(5000)
        requests=[];errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(url+'#connect' if '--local-browser' in sys.argv else url)
        page.locator('#deskWelcome .deskPicker').wait_for()
        page.on('request',lambda req:requests.append(req.url))
        landing=page.locator('#deskWelcome')
        def welcome_btn(name):return landing.get_by_role('button',name=name,exact=True)
        assert not page.locator('#source').is_visible() and not page.locator('#deskStart').is_visible()
        assert not page.evaluate('!!sheetDesk || tool.open')
        assert not landing.get_by_label('连接后抽查五项查询').is_checked()
        for width in (320,390,1360):
            page.set_viewport_size(dict(width=width,height=785))
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        page.set_viewport_size(dict(width=1000,height=820))
        welcome_btn('用虚构示例体验').click()
        page.locator('#localDesk .deskExample').wait_for()
        assert page.evaluate('!!sheetDesk.example && !sheetDesk.timing')
        assert not page.locator('.deskProofMini').count()
        page.get_by_role('button',name='断开并返回').click()
        landing.wait_for()
        rows={'月度':'月份,数量\n2025-02,1','人物':'conv_id,称呼\nXA,起始页样例',
              '群分类':'conv_id,群名\nG1,示例群','证据':'conv_id,时间,is_me,chat_type,原文\nXA,2025-02-03,0,private,单号 T42 报价多少？'}
        files=[dict(name=api['FILES'][n],mimeType='text/csv',buffer=s.encode()) for n,s in rows.items()]
        picker=landing.locator('input[type=file]')
        assert landing.locator('.entryDrop').is_visible()
        landing.locator('.entryDrop').evaluate('''zone=>{
         const d=new DataTransfer();
         for(const name of ['x.csv','y.csv','z.csv','z.csv'])d.items.add(new File(['sample'],name));
         zone.dispatchEvent(new DragEvent('drop',{dataTransfer:d,cancelable:true,bubbles:true}));
        }''')
        landing.locator('.deskChooseStatus').filter(has_text='同批').wait_for()
        assert not page.evaluate('!!sheetDesk') and picker.is_enabled()
        picker.set_input_files(files[:2])
        landing.locator('.deskChooseStatus').filter(has_text='未接入').wait_for()
        assert not page.evaluate('!!sheetDesk')
        picker.set_input_files(files)
        proof=page.locator('#localDesk .deskProofMini')
        proof.locator('summary').click()
        assert '已读 1 行' in proof.inner_text()
        assert '尚未逐条展开' in proof.inner_text()
        assert not any(x in proof.inner_text() for x in ('起始页样例','T42','2025-02','示例群','第 2 行'))
        page.locator('.deskSingle').click()
        page.locator('.circleSingle .sheetCell').first.wait_for()
        assert '起始页样例' in page.locator('.circleSingle').inner_text()
        card=page.locator('.circleSingle')
        card.get_by_role('button',name='拟回复',exact=True).click()
        draft=card.locator('.sheetResponse')
        field=draft.locator('textarea')
        ok=draft.locator('input[type=checkbox]')
        copy=draft.get_by_role('button',name='复制草稿',exact=True)
        assert '报价' in field.input_value() and copy.is_disabled()
        ok.check()
        draft.get_by_role('button',name='客气',exact=True).click()
        assert not ok.is_checked() and '您好' in field.input_value()
        field.fill('请不要再联系我')
        assert ok.is_disabled() and copy.is_disabled()
        draft.get_by_role('button',name='恢复建议',exact=True).click()
        assert not ok.is_checked() and copy.is_disabled()
        page.evaluate("""()=>{window.replyTest=[];Object.defineProperty(navigator,'clipboard',
         {configurable:true,value:{writeText:async text=>window.replyTest.push(text)}})}""")
        ok.check()
        copy.click()
        draft.locator('.responseNotice').filter(has_text='已复制，未发送').wait_for()
        assert page.evaluate('replyTest')==[field.input_value()]
        assert not ok.is_checked() and copy.is_disabled()
        page.evaluate("()=>{delete navigator.clipboard;delete window.replyTest}")
        page.click('#toolClose')
        assert '首次逐条展开距打开网页' in proof.inner_text()
        page.evaluate("""()=>{window.statTest=[];Object.defineProperty(navigator,'clipboard',
         {configurable:true,value:{writeText:async text=>window.statTest.push(text)}})}""")
        proof.get_by_role('button',name='复制接入统计').click()
        proof.locator('[role=status]').filter(has_text='未发送').wait_for()
        receipt=page.evaluate('statTest')
        assert len(receipt)==1 and '私聊 1 行' in receipt[0] and '未关联 0 行' in receipt[0]
        assert not any(x in receipt[0] for x in ('起始页样例','单号','报价','T42','2025-02','示例群','.csv','XA'))
        page.evaluate("()=>{delete navigator.clipboard;delete window.statTest}")
        proof.locator('summary').click()
        page.get_by_role('button',name='查看核对结果').click()
        page.locator('.deskTiming summary').click()
        assert '首次逐条展开原句' in page.locator('.deskTiming').inner_text()
        assert '起始页样例' not in page.locator('.deskTiming').text_content()
        page.click('#tool .quickPause')
        page.click('#resume')
        landing.wait_for()
        assert page.evaluate('!sheetDesk && !tool.open && !document.querySelector("#localDesk").textContent')
        assert '起始页样例' not in page.locator('body').inner_text()
        welcome_btn('打开其他工具').click()
        page.wait_for_selector('#status:not(:empty)')
        print('PASS local landing, no automatic example, explicit trial, incomplete selection, timing, pause and recovery')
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
        page.fill('#task','')
        assert not errors and not requests
        # Explicit opt-in, ordinary connection, cancellation and stale-result isolation.
        def press(name):page.get_by_role('button',name=name,exact=True).click()
        check_voice_sources(page)
        check_followup_voice(page)
        # True four-file UI, synthetic inputs. A manual-review case must not
        # leak the missing-side record into drafts or the active reminder list.
        page.click('#deskStart')
        page.set_input_files('.deskSetup input[type=file]',[
            sample('月度','月份,数量\n2024-02,4'),
            sample('人物','conv_id,person_id,称呼\nA1,P1,验证档案'),
            sample('群分类','conv_id,群名\nA1,群样本'),
            sample('证据','conv_id,person_id,时间,is_me,chat_type,原文,文本,msg_id\nA1,P1,2024-02-01,0,private,"两行\n内容",,M0\nA1,P1,2024-02-02,1,private,单号 X9 有库存吗？,,M1\nA1,P1,2024-02-03,?,private,,单号 X9 暂无库存,M2\nA1,P1,2024-02-03,0,group,单号 X9 有库存,,M3')])
        press('查看核对结果')
        page.click('#toolClose')
        page.locator('.deskTabs button').nth(2).click()
        page.locator('.deskGrid button').first.click()
        press('核对第 4 行及后续')
        page.get_by_role('button',name='查看待核原句',exact=True).wait_for()
        assert '暂无库存' not in page.inner_text('#toolBody')
        press('查看待核原句')
        assert '证据表第 5 行 · 方向待核' in page.inner_text('#toolBody')
        assert '单号 X9 暂无库存' in page.inner_text('#toolBody')
        assert '关联原句起草提醒' not in page.inner_text('#toolBody')
        press('收起本条原句')
        assert '暂无库存' not in page.inner_text('#toolBody')
        page.click('#toolClose')
        page.locator('.deskGrid button').nth(1).click()
        press('日期或方向待核 · 1')
        assert '等对方确认的 · 0' in page.inner_text('#toolBody')
        press('查看第 4 行及后续')
        press('查看待核原句')
        assert '暂无库存' in page.inner_text('#toolBody')
        press('收起待核原句')
        assert '暂无库存' not in page.inner_text('#toolBody')
        page.click('#toolClose')
        press('断开并返回')
        assert not errors and not requests
        def connect_check(count=3,extra='',check=True,summary_only=False,custom=False):
            page.click('#deskStart')
            control=page.get_by_label('连接后抽查五项查询',exact=True)
            assert not control.is_checked()
            if check:control.check()
            role='自定内容' if custom else '摘要' if summary_only else '文本'
            page.set_input_files('.deskSetup input[type=file]',[
                sample('月度','月份,数量\n2024-02,'+str(count)),
                sample('人物','conv_id,person_id,称呼\nA1,P1,验收示例联系人'),
                sample('群分类','conv_id,群名\nG1,演练群'),
                sample('证据','conv_id,person_id,时间,is_me,chat_type,'+role+',msg_id\nA1,P1,2024-02-03,0,private,[语音消息],V1\nA1,P1,2024-02-02,1,private,单号 Q1 报价多少？,M1\nG1,,2024-02-03,0,group,求购十箱产品,V2'+extra)])
        def checked(n):
            page.get_by_text('本批查询抽查 · 已核对 '+str(n)+'/5 项',exact=True).wait_for()
            assert page.locator('.deskChecks>div').count()==5
            assert page.locator('.deskChecks>div[data-checked=yes]').count()==n
            assert not any(v in page.inner_text('#toolBody') for v in ('求购十箱产品','报价多少','验收示例联系人','演练群'))
            assert page.evaluate('tool.scrollWidth<=tool.clientWidth')
        page.set_viewport_size({'width':320,'height':780})
        page.click('#deskStart')
        page.get_by_label('连接后抽查五项查询',exact=True).check()
        files=[sample('月度','月份,数量\n2024-02,3'),sample('人物','conv_id,称呼\nA1,"私密示例'),
            sample('群分类','conv_id,群名\nG1,演练群'),sample('证据','conv_id,文本\nA1,"跨\n行"\nA1,不展示,多列')]
        page.set_input_files('.deskSetup input[type=file]',files)
        page.get_by_text('请先核对 2 张表',exact=True).wait_for()
        assert '起始行 4' in page.inner_text('.deskProblems') and '起始行 2' in page.inner_text('.deskProblems')
        assert not page.locator('.deskChecks').count() and page.evaluate('!sheetDesk')
        page.get_by_text('查看脱敏排查摘要',exact=True).click()
        diagnostic=page.get_by_label('四表排查摘要',exact=True).input_value()
        assert '列数不符' in diagnostic and '引号未闭合' in diagnostic
        assert not any(word in diagnostic for word in ('私密示例','不展示','多列','演练群','A1','起始行','应有','2024','.csv'))
        assert not any(word in page.inner_text('.deskTrouble') for word in ('私密示例','不展示','多列','演练群','A1','2024','.csv'))
        assert page.evaluate('tool.scrollWidth<=tool.clientWidth')
        with page.expect_download() as note:press('下载排查摘要')
        assert note.value.path().read_text()==diagnostic
        assert note.value.suggested_filename=='Tables-issue-'+page.evaluate('deviceVersion')+'.txt'
        with page.expect_file_chooser() as choice:press('重新选择四表')
        choice.value.set_files(files[:1]+[sample('人物','私密列名,私密列名')]+files[2:3]+[sample('证据','a,b;c')])
        page.get_by_text('列名重复',exact=True).wait_for()
        assert '分隔符不明确' in page.inner_text('.deskProblems')
        assert '私密列名' not in page.inner_text('.deskTrouble') and '起始行 4' not in page.inner_text('.deskTrouble')
        assert page.get_by_label('连接后抽查五项查询',exact=True).is_checked()
        page.set_input_files('.deskSetup input[type=file]',[files[0],files[2],sample('人物','conv_id,称呼\nA1,示例'),
            sample('证据','conv_id,时间,is_me,chat_type,文本\nA1,2024-02-02,1,private,单号 Q1 报价多少？\nG1,2024-02-03,0,group,想要一份')])
        checked(5)
        assert not page.locator('.deskTrouble').count()
        page.click('#toolClose')
        press('断开并返回')
        assert not requests and not errors
        print('PASS private failure summary, download, second batch, retry and 5/5 in narrow Chromium')
        page.click('#deskStart')
        page.set_input_files('.deskSetup input[type=file]',[
            sample('月度','月份,数量\n2024-02,12'),
            sample('人物','conv_id,称呼\n'+''.join('C%d,档案示例\n'%i for i in range(10))),
            sample('群分类','conv_id,群名\nC0,群档案'),
            sample('证据','conv_id,时间,is_me,chat_type,原文,文本\n'+''.join('C%d,2024-02-01,1,private,[图片],\n'%i for i in reversed(range(10)))+
                'C0,2024-02-02,1,private,跨月示例,\nC0,2024-02-04,0,group,,仅有文本')])
        coverage=page.locator('#localDesk .deskRoster')
        coverage.locator('summary').click()
        assert '私聊档案 1 / 10 · 群聊 1 / 1' in coverage.inner_text()
        coverage.get_by_role('button',name='私聊档案 · 无可查文字 9').click()
        assert coverage.locator('.rosterLine').count()==8
        coverage.get_by_role('button',name='下一页',exact=True).click()
        assert coverage.locator('.rosterLine').count()==1
        assert '人物表第 11 行' in coverage.inner_text() and '证据表第 2 行' in coverage.inner_text()
        assert not any(w in coverage.inner_text() for w in ('跨月示例','群档案','档案示例','C0','仅有文本'))
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        page.evaluate("window.oldRoster=deskLinks.get(sheetDesk.files.get('证据')).rosterPages")
        press('断开并返回')
        assert page.evaluate("oldRoster.read('direct-none',0)===null")
        print('PASS roster metrics and local line pairs, narrow paging and release on disconnect')
        # Keep same-code follow-ups in one profile only. Mixed case,
        # same-name profiles and a group must never enter the same card.
        page.click('#deskStart')
        rows=['conv_id,person_id,时间,is_me,chat_type,原文,msg_id',
              'C1,P1,2024-03-01,1,private,单号 T1 报价多少？什么时候发货？,M1',
              'C1,P1,2024-03-02,0,private,单号 T1 报价 AUD 29,M2',
              'C1,P1,2024-03-03,0,private,单号 T1 我明天发货,M3',
              'C1,P1,2024-03-04,0,private,单号 T1 我改到明天发货,M4',
              'C1,P1,2024-03-05,1,private,单号 T1 有现货吗？,M5',
              'C1,P1,2024-03-06,0,private,单号 T1 我查一下,M6',
              'C1,P1,2024-03-07,0,private,单号 T1 有现货,M7',
              'C1,P1,2024-03-08,1,private,单号 t1 样品寄出了吗？,M8',
              'C2,P2,2024-03-09,0,private,单号 T1 报价 AUD 60,M9',
              'G1,P1,2024-03-10,0,group,单号 T1 报价 AUD 90,M10']
        rows+=['C1,P1,2024-03-%d,1,private,单号 U%d 我会发图纸,M%d'%(i,i,i) for i in range(11,16)]
        page.set_input_files('.deskSetup input[type=file]',[
            sample('月度','月份,数量\n2024-03,15'),sample('群分类','conv_id,群名\nG1,合成群'),
            sample('人物','conv_id,person_id,称呼\nC1,P1,合成甲\nC2,P2,合成甲'),sample('证据','\n'.join(rows))])
        page.locator('.deskGrid').wait_for()
        # A rail control changes to an inline editor on desktop. A locator click
        # scrolls into view, so verify visibility before the next click.
        prev_size=page.viewport_size
        page.set_viewport_size({'width':1350,'height':800})
        initially_open=page.locator('#planner').evaluate('el=>el.open')
        for expanded in (not initially_open,initially_open):
            page.click('#planner > summary')
            page.wait_for_function('''expanded=>{
                const p=document.getElementById('planner'), b=p.getBoundingClientRect();
                return p.open===expanded && b.top>=0 && b.bottom<=innerHeight;
            }''',arg=expanded)
        page.set_viewport_size(prev_size)
        press('按月核对记录')
        page.locator('.qualityRow').filter(has_text='2024-03').get_by_role('button',name='私聊正文',exact=True).click()
        press('核对联系人');press('查看提问与承诺')
        press('按订单核对 · 7 组')
        area=page.locator('.orderBook')
        assert area.locator('.orderCard').count()==4 and 'T1' not in area.inner_text()
        press('下一页订单')
        assert area.locator('.orderCard').count()==3 and '仅大小写不同' in area.inner_text()
        search=page.get_by_label('在此人记录中查单号',exact=True)
        search.fill('T')
        assert '没有完全相同' in area.inner_text()
        search.fill('T1')
        press('显示单号')
        assert 'T1' in area.inner_text() and '单号 T1 报价' not in area.inner_text()
        press('隐藏单号')
        assert 'T1' not in area.inner_text()
        press('查看同单原句')
        area.get_by_text('单号 T1 报价 AUD 29',exact=True).wait_for()
        assert area.locator('article').count()==6 and '改期' in area.inner_text()
        assert all(w not in area.inner_text() for w in ['单号 t1','AUD 60','AUD 90'])
        for width in (320,390,920):
            page.set_viewport_size({'width':width,'height':825})
            assert page.evaluate('tool.scrollWidth<=tool.clientWidth')
        page.set_viewport_size({'width':375,'height':812})
        press('更早同单记录')
        area.get_by_text('单号 T1 报价多少？什么时候发货？',exact=True).wait_for()
        assert area.locator('article').count()==1 and '证据表第 2 行' in area.inner_text()
        search.fill('t1')
        assert not area.locator('article').count()
        press('查看同单原句')
        area.get_by_text('单号 t1 样品寄出了吗？',exact=True).wait_for()
        assert '单号 T1' not in area.inner_text()
        press('改期或取消 · 1 组')
        assert area.locator('.orderTools').evaluate('''el=>{
          const active=el.querySelector('[aria-pressed=true]'),other=el.querySelector('[aria-pressed=false]');
          return getComputedStyle(active).backgroundColor!==getComputedStyle(other).backgroundColor;
        }''')
        assert not search.input_value() and not area.locator('article').count()
        press('承诺 · 1')
        assert '只看所选单号' in page.inner_text('#toolBody')
        press('返回上次查询')
        assert area.locator('.orderCard').count()==1 and not area.locator('article').count()
        press('返回原月份')
        assert '单号 T1' not in page.inner_text('#toolBody')
        page.click('#toolClose')
        press('断开并返回')
        assert not errors and not requests
        print('PASS exact-order cards, six-row pages, isolated profiles, scoped review and private return')
        # Different months can disagree even if the overall number matches.
        page.click('#deskStart')
        page.set_input_files('.deskSetup input[type=file]',[
           sample('月度','月份,数量,附注\r\n2024-01,2,"不显示\r\n附注"\r\n\r\n2024-02,0,\r\n2024-03,1,\r\n2024-03,2,\r\n2024-04-01,无效,\r\n2024-05,7,\r\n未识别,4,'),
           sample('人物','conv_id,称呼\nC1,私密示例'),
           sample('群分类','conv_id,群名\nG1,合成群'),
           sample('证据','conv_id,时间,is_me,chat_type,原文\nC1,2024-01-01,1,private,演示内容一\nC1,2024-02-02,0,private,演示内容二\nC1,2024-07-03,0,private,演示内容三\nC1,日期无效,0,private,演示内容四')])
        press('按月核对记录')
        assert '可比月份合计相同，各月仍有差异' in page.inner_text('.monthScope')
        assert '起始行示例 10' in page.inner_text('.monthScope')
        press('无法对照 · 1')
        assert page.locator('.monthRows .qualityRow > strong:first-child').inner_text()=='日期未知'
        press('数量待核 · 6')
        scope=page.get_by_label('按月度差异筛选',exact=True)
        page.set_viewport_size({'width':320,'height':830})
        # A native select can clip its label without increasing scrollWidth.
        longest,available=scope.evaluate(r'''el=>{
          const style=getComputedStyle(el),ctx=document.createElement('canvas').getContext('2d');
          ctx.font=style.font;
          const widths=Array.from(el.options,o=>ctx.measureText(o.label.replace(/\d+/,'8888')).width);
          return [Math.max(...widths),el.clientWidth-parseFloat(style.paddingLeft)-parseFloat(style.paddingRight)-28];
        }''')
        assert longest<=available,(longest,available)
        scope.select_option('按可比差额从大到小')
        assert scope.locator('option:checked').inner_text()=='差额降序 · 2 个月'
        assert page.locator('.qualityRow').count()==2
        scope.select_option('证据偏少')
        assert '2024-01' in page.inner_text('.qualityRow') and '证据少 1 行' in page.inner_text('.qualityRow')
        press('私聊正文')
        page.get_by_text('演示内容一',exact=True).wait_for()
        scope.select_option('证据偏多')
        assert '演示内容一' not in page.inner_text('#toolBody')
        assert '2024-02' in page.inner_text('.qualityRow') and '证据多 1 行' in page.inner_text('.qualityRow')
        scope.select_option('只在一张表')
        assert page.locator('.qualityRow').count()==2
        assert '仅月度表' in page.locator('.qualityRow').last.inner_text()
        scope.select_option('月度值待核')
        assert page.locator('.monthClue').count()==2
        first=page.locator('.monthClue').first.inner_text()
        assert '月度表第 8 行' in first and '数量格式无效' in first and '是否汇总整月' in first
        assert '同月有 2 行，不相加' in page.locator('.monthClue').last.inner_text()
        assert '月度表起始行 6、7' in page.locator('.monthClue').last.inner_text()
        assert all(x not in page.inner_text('#toolBody') for x in ('附注','不显示','私密示例','演示内容'))
        for width in (320,390,920):
            page.set_viewport_size({'width':width,'height':830})
            assert page.evaluate('tool.scrollWidth<=tool.clientWidth')
        press('按年选月')
        press('返回月份列表')
        assert scope.input_value()=='月度值待核'
        page.click('#toolClose')
        press('断开并返回')
        assert not errors and not requests
        print('PASS offsetting deltas, filters, local-only source lines, years, privacy and disconnect')
        # Trace one real browser flow through namesakes and a partial answer.
        page.click('#deskStart')
        page.get_by_label('连接后抽查五项查询',exact=True).check()
        page.set_input_files('.deskSetup input[type=file]',[
           sample('月度','月份,数量\n2024-02,4'),
           sample('人物','conv_id,person_id,称呼\nC1,P1,同名甲\nC2,P2,同名甲'),
           sample('群分类','conv_id,群名\nG1,合成群'),
           sample('证据','conv_id,person_id,时间,is_me,chat_type,原文,msg_id\nC1,P1,2024-02-01,1,private,单号 S1 报价多少？运费多少？,M1\nC1,P1,2024-02-02,0,private,单号 S1 报价 AUD 20,M2\nC2,P2,2024-02-03,0,private,单号 S1 运费 AUD 60,M3\nG1,,2024-02-04,1,group,群样例,M4')])
        checked(5)
        walk=page.locator('.deskWalk')
        assert '后续 1 行' in walk.inner_text() and '同名甲' not in page.inner_text('#toolBody')
        press('在本机核对这条跟进')
        walk.get_by_text('单号 S1 报价 AUD 20',exact=True).wait_for(timeout=5000)
        assert '同名甲' in walk.inner_text() and '运费 AUD 60' not in walk.inner_text()
        assert '同名档案 2 份' in walk.inner_text() and '人物表第 2 行' in walk.inner_text()
        assert walk.locator('.walkPerson .face').count()==1
        assert '头像占位' in walk.inner_text() and '本次编号' in walk.inner_text()
        assert all(x not in walk.inner_text() for x in ['C1','P1','C2','P2'])
        assert '第 2 行' in walk.inner_text() and '第 3 行' in walk.inner_text()
        assert 'S1' not in page.locator('.deskHandoff').inner_text()
        for width in (320,390,920):
            page.set_viewport_size({'width':width,'height':830})
            assert page.evaluate('tool.scrollWidth<=tool.clientWidth')
        press('收起跟进样本')
        assert '同名甲' not in page.inner_text('#toolBody') and not walk.locator('p').count()
        press('在本机核对这条跟进')
        press('查看这位联系人的提问与承诺')
        page.locator('.sheetRecap').wait_for()
        assert '同名甲' in page.locator('.recapHead').inner_text()
        assert '联系前回顾 · 可查 2 行' in page.inner_text('#toolBody')
        assert '运费 AUD 60' not in page.inner_text('#toolBody')
        press('返回四表核对')
        checked(5)
        assert '同名甲' not in page.inner_text('#toolBody') and not walk.locator('canvas').count()
        assert all(x not in page.inner_text('#toolBody') for x in ['S1','AUD 20','AUD 60'])
        assert page.evaluate("document.activeElement.textContent==='在本机核对这条跟进'")
        press('在本机核对这条跟进')
        walk.get_by_text('单号 S1 报价 AUD 20',exact=True).wait_for(timeout=5000)
        page.click('#toolClose')
        press('断开并返回')
        assert not errors and not requests
        assert '同名甲' not in page.inner_text('body') and '报价 AUD 20' not in page.inner_text('body')
        print('PASS five queries, opt-in source sample, namesake separation, close and disconnect')
        # Empty interior months are unknown. Explicit zero, group-only, and
        # repeated monthly rows must remain distinguishable on every screen.
        page.click('#deskStart')
        page.set_input_files('.deskSetup input[type=file]',[
           sample('月度','月份,数量\n2019-12,0\n2020-02,4\n2020-05,1\n2020-11,0\n2020-12,1\n2020-12,1\n2022-02,1'),
           sample('人物','conv_id,称呼\nA,日历演示人物'),
           sample('群分类','conv_id,群名\nA,日历示例群'),
           sample('证据','conv_id,时间,is_me,chat_type,原文,文本\nX,2020-02-01,1,private,没有关联,\nA,2020-02-02,0,private,对方演示,\nA,2020-02-03,1,private,,本人演示文字\nA,2020-02-04,1,private,本人正文,\nA,2020-05-01,?,group,群示例,\nA,2020-08-01,0,private,[图片],不可替代\nA,2020-09,0,private,待核,')])
        page.locator('.deskGrid').wait_for()
        press('按月核对记录');press('按年选月')
        year=page.get_by_label('按年核对记录',exact=True)
        year.select_option('2021')
        assert '范围内未列出 12 个月' in page.inner_text('.annualNote')
        press('2021-01 · 未列出')
        assert '不能认定当月没有联系' in page.inner_text('.yearDetail')
        year.select_option('2020')
        assert page.locator('.yearMatrix button').count()==12
        press('2020-11 · 月度为零')
        assert '明确记为零' in page.inner_text('.yearDetail')
        press('2020-12 · 数量待核')
        press('2020-05 · 群聊 1')
        assert '可核日期的群聊 1 行' in page.inner_text('.yearDetail')
        press('2020-08 · 无文字')
        press('2020-09 · 待核对')
        press('2020-02 · 本人 2')
        for width in (320,390,920):
            page.set_viewport_size({'width':width,'height':820})
            assert page.evaluate('tool.scrollWidth<=tool.clientWidth')
            assert page.locator('.yearMatrix').evaluate('''e=>[...e.querySelectorAll("button")].every(
              b=>b.offsetHeight>=44&&b.scrollWidth<=b.clientWidth+1)''')
        press('本人私聊样本')
        page.get_by_text('本人演示文字',exact=True).wait_for()
        assert '通用文本可能是摘录' in page.inner_text('.yearDetail')
        assert all(w not in page.inner_text('.yearDetail') for w in ['没有关联','对方演示','本人正文','日历演示人物'])
        press('2020-08 · 无文字')
        assert '本人演示文字' not in page.inner_text('#toolBody')
        page.click('#toolClose');press('断开并返回')
        page.set_viewport_size({'width':320,'height':780})
        print('PASS annual jump, empty year, missing vs zero, group-only, same month supplied by both tables and private month lookup')
        # A profile can have both speakers and still contain many unusable rows.
        extra='\nA1,P1,2024-02-03,0,private,"跨行\n应答",M2'+''.join(
            '\nA1,P1,2024-02-04,?,private,待核发言,M'+str(x) for x in range(3,8))
        connect_check(11,extra+'\nG1,,2024-02,?,group,待核月份,V3\nA1,P1,2024-02,0,private,待核日期,M8')
        checked(5)
        press('按行核对来源')
        widget=page.locator('.deskAudit .deskEvidence')
        assert widget.evaluate('e=>e.open')
        assert '私聊可核日期和方向 2 / 9 行' in widget.inner_text()
        assert '群聊可核日期 1 / 2 行' in widget.inner_text()
        assert '22.2%' in widget.inner_text()
        assert '证据表第 7、8、9 行' in widget.inner_text()
        assert '待核发言' not in widget.inner_text() and '待核月份' not in widget.inner_text()
        for width in (320,390,924):
            page.set_viewport_size({'width':width,'height':780})
            assert widget.evaluate('''e=>e.scrollWidth<=e.clientWidth+1&&
              [...e.querySelectorAll("button")].every(b=>b.offsetHeight>=44&&b.scrollWidth<=b.clientWidth+1)''')
        page.set_viewport_size({'width':320,'height':780})
        widget.get_by_role('button',name='群聊逐行核对 · 日期待核 1 行').click()
        assert '证据表第 12 行' in widget.inner_text() and '7、8、9' not in widget.inner_text()
        widget.locator('summary').click()
        widget.locator('.rowHints strong').first.wait_for(state='detached')
        page.get_by_text('查看交接摘要',exact=True).click()
        note=page.get_by_label('四表交接摘要',exact=True).input_value()
        assert '查询 5/5' in note and '可核日期和方向 2 / 9 行' in note and '可核日期 1 / 2 行' in note
        assert not any(tag in note for tag in ('第 12 行','7、8、9','待核月份','应答','A1','P1','求购十箱产品'))
        page.click('#toolClose')
        widget=page.locator('#localDesk .deskEvidence')
        widget.locator('summary').click()
        widget.get_by_role('button',name='私聊逐行核对 · 无可查文字 1 行').click()
        assert '证据表第 2 行' in widget.inner_text()
        page.evaluate("window.previousRows=deskLinks.get(sheetDesk.files.get('证据')).rowExamples")
        press('断开并返回')
        assert not page.locator('.deskEvidence').count() and page.evaluate('previousRows.size===0')
        print('PASS five sample hits with limited attributable rows, capped positions, layout, redaction and disconnect')
        # 5/5 is a sample result, even when ten other profiles need review.
        page.click('#deskStart')
        page.get_by_label('连接后抽查五项查询',exact=True).check()
        page.set_input_files('.deskSetup input[type=file]',[
            sample('月度','月份,数量\n2024-02,13'),
            sample('人物','conv_id,称呼\nA,已核样例\n'+''.join('C%d,同名演示\n'%i for i in range(10))),
            sample('群分类','conv_id,群名\nG,演示群'),
            sample('证据','conv_id,时间,is_me,chat_type,原文\nA,2024-02-02,1,private,单号 X9 报价多少？\nG,2024-02-03,1,group,合成群话题\nA,2024-02-02,0,private,合成回应\n'+
                ''.join('C%d,2024-02-01,?,private,某条未明记录\n'%i for i in reversed(range(9)))+
                'C9,2024-02,0,private,只有月份')])
        checked(5)
        assert '10 份私聊档案' in page.inner_text('.deskGuide')
        press('核对日期与方向')
        coverage=page.locator('.deskAudit .deskRoster')
        assert coverage.evaluate('e=>e.open')
        assert coverage.get_by_role('button',name='私聊方向 · 方向待核 9').get_attribute('aria-expanded')=='true'
        assert coverage.locator('.rosterLine').count()==8
        coverage.get_by_role('button',name='末页',exact=True).click()
        assert '人物表第 11 行' in coverage.inner_text() and '证据表第 5 行' in coverage.inner_text()
        coverage.get_by_role('button',name='私聊方向 · 日期待核 1').click()
        assert '人物表第 12 行' in coverage.inner_text() and '证据表第 14 行' in coverage.inner_text()
        coverage.get_by_role('button',name='私聊方向 · 双方都有 1').click()
        assert '本人 · 证据表第 2 行' in coverage.inner_text() and '对方 · 证据表第 4 行' in coverage.inner_text()
        def check_direction_layout(widget):
            for width in [320,390,924]:
                page.set_viewport_size({'width':width,'height':780})
                assert widget.locator('.rosterItem').nth(1).evaluate("""item=>{
                    const box=e=>e.getBoundingClientRect();
                    const grid=item.querySelector('.rosterChoices');
                    const buttons=[...grid.querySelectorAll('button')];
                    const note=item.querySelector('small');
                    return buttons.length===5&&box(grid).top>=box(note).bottom&&
                      box(grid).width>=item.clientWidth-26&&
                      buttons.every(e=>box(e).width>=44&&box(e).height>=44&&e.scrollWidth<=e.clientWidth+1)&&
                      buttons.every((e,i)=>!i||box(e).left>=box(buttons[i-1]).right||
                         box(e).top>=box(buttons[i-1]).bottom);
                }"""),width
            page.set_viewport_size({'width':320,'height':780})
        check_direction_layout(coverage)
        assert not any(word in coverage.inner_text() for word in ('同名演示','报价多少','合成回应','未明记录','演示群','已核样例'))
        assert page.evaluate('tool.scrollWidth<=tool.clientWidth')
        page.get_by_text('查看交接摘要',exact=True).click()
        handoff=page.get_by_label('四表交接摘要',exact=True).input_value()
        assert '查询 5/5' in handoff and '方向待核 9 · 日期待核 1' in handoff
        assert not any(word in handoff for word in ('第 2 行','同名演示','已核样例','2024','X9','报价多少','合成回应','未明记录'))
        page.click('#toolClose')
        assert '10 份私聊档案' in page.inner_text('.deskVerified')
        coverage=page.locator('#localDesk .deskRoster')
        assert '10 份私聊档案' in coverage.inner_text()
        coverage.locator('summary').click()
        check_direction_layout(coverage)
        press('断开并返回')
        assert not page.locator('.deskRoster').count()
        print('PASS 5/5 alongside 10 unresolved profiles, pagination, same-batch positions, handoff, narrow viewport and disconnect')
        connect_check()
        checked(5)
        assert '确认通用文本' in page.inner_text('.deskGuide')
        coverage=page.locator('.deskAudit .deskRoster')
        coverage.locator('summary').click()
        assert '私聊档案 1 / 1 · 群聊 1 / 1' in coverage.inner_text()
        coverage.get_by_role('button',name='私聊档案 · 仅通用文本 1').click()
        assert '人物表第 2 行' in coverage.inner_text() and '证据表第 3 行' in coverage.inner_text()
        coverage.get_by_role('button',name='群聊 · 仅通用文本 1').click()
        assert '人物表第' not in coverage.inner_text() and '群分类表第 2 行' in coverage.inner_text()
        assert '证据表第 4 行' in coverage.inner_text()
        assert page.evaluate('tool.scrollWidth<=tool.clientWidth')
        coverage.locator('summary').click()
        page.locator('.deskAudit .rosterLine').first.wait_for(state='detached')
        page.get_by_text('查看交接摘要',exact=True).click()
        expected=page.get_by_label('四表交接摘要',exact=True).input_value()
        with page.expect_download() as output:press('下载交接摘要')
        assert output.value.suggested_filename=='Tables-check-'+page.evaluate('deviceVersion')+'.txt'
        assert output.value.path().read_text()==expected and '查询 5/5' in expected and '来源抽查首条 · 通用文本列' in expected
        assert not any(v in expected for v in ('报价','求购','演练','示例联系人','V1','2024','Q1','A1','csv'))
        press('登记真机验收')
        assert '本次四表只读抽查 5/5' in page.inner_text('#toolBody')
        assert page.evaluate('Array.from(toolBody.querySelectorAll("select")).length===8 && Array.from(toolBody.querySelectorAll("select")).every(x=>x.selectedIndex===0)')
        page.click('#toolClose')
        page.locator('.deskVerified').filter(has_text='本次抽查 · 5/5').wait_for()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        press('看抽查详情')
        press('去找人核对')
        assert page.locator('.deskFind input').evaluate('(el)=>el===document.activeElement')
        page.locator('.deskTabs button').first.click()
        press('断开并返回')
        page.click('#deskStart')
        page.get_by_label('连接后抽查五项查询',exact=True).check()
        page.set_input_files('.deskSetup input[type=file]',[
            sample('月度','月份,数量\n2024-01,0\n2024-02,2\n2024-03,1\n2024-04,1\n2024-06,8'),
            sample('人物','conv_id,person_id,称呼\nA1,P1,验收示例联系人'),
            sample('群分类','conv_id,群名\nG1,演练群'),
            sample('证据','conv_id,person_id,时间,is_me,chat_type,文本,msg_id\nA1,P1,2024-02-03,0,private,[语音消息],V1\nA1,P1,2024-02-02,1,private,单号 Q1 报价多少？,M1\nG1,,2024-03-03,0,group,求购十箱产品,V2\nA1,P1,2024-04-05,1,private,[图片],V3')])
        checked(5)
        assert '没有可查正文或通用文本' in page.inner_text('.deskGuide')
        page.get_by_text('查看交接摘要',exact=True).click()
        proof=page.get_by_label('四表交接摘要',exact=True).input_value()
        assert '两表可比 3 个月' in proof and '仅月度且数量大于零 1' in proof and '两者都无 1' in proof
        assert not any(v in proof for v in ('2024','十箱','Q1','V2','演练','验收示例'))
        press('查看无文字月份')
        assert not page.locator('.monthSample').count()
        assert '2024-04 · 行数相同' in page.inner_text('.qualityRow')
        assert '正文 0 行 · 通用文本 0 行 · 其他 1 行' in page.inner_text('.qualityRow')
        page.click('#toolClose')
        press('按月核对记录')
        assert '有日期的月份 3 个' in page.inner_text('.monthScope')
        assert page.locator('.monthStats b').all_text_contents()==['0','2','1']
        page.get_by_text('月份和行数怎么算？',exact=True).click()
        assert '差额不代表丢失消息' in page.inner_text('#toolBody')
        assert '2024-01 · 月度为零' in page.inner_text('#toolBody')
        assert '2024-06 · 仅月度表' in page.inner_text('#toolBody')
        assert not any(v in page.inner_text('#toolBody') for v in ('求购十箱产品','报价多少','验收示例联系人','演练群'))
        assert page.evaluate('tool.scrollWidth<=tool.clientWidth')
        press('仅通用文本 · 2')
        assert page.locator('.qualityRow').count()==2
        assert not page.locator('.monthEntry:not(:empty)').count()
        press('私聊通用文本')
        page.get_by_text('单号 Q1 报价多少？',exact=True).wait_for()
        assert '证据表第 3 行起' in page.inner_text('#toolBody')
        assert '求购十箱产品' not in page.inner_text('#toolBody')
        press('群聊通用文本')
        page.get_by_text('求购十箱产品',exact=True).wait_for()
        assert '报价多少' not in page.inner_text('#toolBody')
        press('收起文字')
        assert '求购十箱产品' not in page.inner_text('#toolBody')
        press('私聊通用文本')
        page.get_by_text('单号 Q1 报价多少？',exact=True).wait_for()
        assert page.evaluate('tool.scrollWidth<=tool.clientWidth')
        # A row that finishes loading late must not replace a newer choice.
        page.evaluate('''() => {
          window.actualPeek=csvMonthPeek;
          csvMonthPeek=async(...args)=>{
           const value=await actualPeek(...args);
           if(args[2]!=='group-text')return value;
           document.querySelector('.monthScope').dataset.waiting='yes';
           return new Promise(resolve=>{window.releasePeek=()=>resolve(value)});
          };
        }''')
        press('群聊通用文本')
        page.locator('.monthScope[data-waiting=yes]').wait_for()
        assert '报价多少' not in page.inner_text('#toolBody')
        press('私聊通用文本')
        page.get_by_text('单号 Q1 报价多少？',exact=True).wait_for()
        page.evaluate('() => {csvMonthPeek=actualPeek;releasePeek()}')
        assert '求购十箱产品' not in page.inner_text('#toolBody')
        assert page.locator('.monthEntry:not(:empty)').count()==1
        press('数量待核 · 1')
        assert '报价多少' not in page.inner_text('#toolBody')
        assert '2024-06' in page.inner_text('.qualityRow')
        page.click('#toolClose')
        press('看抽查详情')
        page.get_by_text('查看交接摘要',exact=True).click()
        assert page.get_by_label('四表交接摘要',exact=True).input_value()==proof
        press('私聊通用文本')
        page.get_by_text('单号 Q1 报价多少？',exact=True).wait_for()
        page.click('#toolClose')
        page.locator('.monthEntry').first.wait_for(state='detached')
        press('断开并返回')
        connect_check(count=8)
        checked(5)
        press('查看月份差异')
        assert '数量待核' in page.locator('.deskAudit').locator('..').locator('button[aria-pressed=true]').first.inner_text()
        page.click('#toolClose')
        press('断开并返回')
        connect_check(count=6,extra='\nZ1,P2,2024-02-04,0,private,未归档示例,V3\nG2,,2024-02-04,0,group,群示例,V4\nZ2,P3,2024-02-04,0,private,另一条示例,V5')
        checked(5)
        assert '未关联 3 行' in page.inner_text('.deskGuide')
        assert '私聊没有对应档案' in page.inner_text('.deskGuide')
        page.evaluate('window.priorReview=sheetDesk.review')
        page.locator('.deskReasons summary').click()
        press('群聊找不到分类 · 1 行')
        assert page.locator('.issueLine').inner_text()=='证据表第 6 行'
        assert '群示例' not in page.inner_text('#toolBody')
        press('返回四表核对')
        checked(5)
        assert page.evaluate('sheetDesk.review===window.priorReview')
        assert page.evaluate('document.activeElement.textContent')=='群聊找不到分类 · 1 行'
        page.locator('.deskGuide').get_by_role('button',name='核对未关联行',exact=True).click()
        assert '私聊没有对应档案' in page.inner_text('#toolBody') and '未归档示例' not in page.inner_text('#toolBody')
        assert page.locator('.issueLine').all_inner_texts()==['证据表第 5 行','证据表第 7 行']
        page.click('#toolClose')
        assert '未关联 3 行' in page.inner_text('.deskVerified')
        page.locator('.deskVerified').get_by_role('button',name='核对未关联行').click()
        assert page.locator('.issueLine').count()==2
        press('返回简报')
        assert page.evaluate('!tool.open && sheetDesk.review===window.priorReview')
        page.evaluate('window.priorReview=null')
        press('断开并返回')
        connect_check(summary_only=True)
        checked(0)
        issues=page.locator('.deskFieldIssues')
        assert issues.is_visible() and '证据表 · 正文或文本 · 只有摘要可查' in issues.inner_text()
        assert '不要把摘要当成正文' in issues.inner_text()
        assert 'Q1' not in issues.inner_text() and '求购' not in issues.inner_text()
        press('核对列名')
        page.locator('.deskAlign').wait_for()
        page.click('#toolClose')
        press('断开并返回')
        connect_check(custom=True)
        checked(0)
        assert issues.is_visible() and '正文或文本 · 未识别' in issues.inner_text()
        assert '自定内容' not in issues.inner_text()
        press('核对列名')
        page.get_by_label('证据表文本',exact=True).select_option('5-0')
        press('重新核对四表')
        checked(5)
        page.get_by_text('查看交接摘要',exact=True).click()
        assert '手动对齐 1 列' in page.get_by_label('四表交接摘要',exact=True).input_value()
        assert not issues.count() and '列核对 · ' not in page.get_by_label('四表交接摘要',exact=True).input_value()
        print('PASS column diagnosis shown on partial run, redacted, cleared after successful correction')
        page.click('#toolClose')
        press('断开并返回')
        page.evaluate('''() => {
          window.actualFlow=csvCheckFlow;
          window.canResolve=null;
          csvCheckFlow=async(...args)=>{
           const ready=await actualFlow(...args);
           document.querySelector('.deskAudit').dataset.testPending='yes';
           return new Promise(resolve=>{window.canResolve=()=>resolve(ready)});
          };
        }''')
        connect_check()
        page.locator('.deskAudit[data-test-pending=yes]').wait_for()
        assert page.locator('.deskAudit progress').is_visible()
        assert not page.locator('.deskHandoff textarea').count()
        assert page.get_by_role('button',name='保存无原文摘要').is_disabled()
        page.click('#toolClose')
        page.evaluate('() => {csvCheckFlow=actualFlow}')
        press('断开并返回')
        connect_check(check=False)
        page.locator('.deskGrid').wait_for()
        page.evaluate('canResolve()')
        assert page.evaluate('!tool.open && !sheetDesk.review && !sheetDesk.handoff')
        assert not page.locator('.deskVerified button').count()
        press('断开并返回')
        assert not requests and not errors,(requests,errors)
        print('PASS one selection, five queries, next steps, download, no auto-attestation and cancellation')
        page.click('#deskStart')
        months=['2023-11','2023-12']+['2024-%02d'%i for i in range(1,8)]
        people='conv_id,person_id,称呼\nA1,P1,核对示例甲\nA1,P2,核对示例甲'
        events=['conv_id,person_id,时间,is_me,chat_type,原文,msg_id',
                'A1,P1,2023-11-02,1,private,单号 Q1 报价多少？,M1',
                'A1,P2,2023-11-04,0,private,单号 Q1 报价 AUD 40,M2',
                'A1,P1,2023-11-03,1,group,单号 Q1 报价 AUD 47,M3',
                'A1,P1,2023-11-03,1,,单号 Q1 报价 AUD 82,M4',
                'A1,P1,2023-12-21,1,private,单号 A1 我会发图纸,M5',
                'A1,P1,2024-01-01,0,private,单号 T1 我明天发货,M6']
        def contact_files(names):
            return [sample('月度','月份,数量\n'+'\n'.join(m+',5' for m in months)),
                    sample('人物',names),sample('群分类','conv_id,类别\nA1,示例采购群'),
                    sample('证据','\n'.join(events))]
        page.set_input_files('.deskSetup input[type=file]',contact_files(people))
        page.locator('.deskGrid').wait_for()
        press('按月核对记录')
        press('数量待核 · 9')
        assert page.get_by_role('button',name='下一页月份',exact=True).bounding_box()['height']>=44
        press('下一页月份')
        assert page.get_by_role('button',name='上一页月份',exact=True).bounding_box()['height']>=44
        press('按年选月')
        year=page.get_by_label('按年核对记录',exact=True)
        assert year.input_value()=='2024'
        year.select_option('2023')
        assert '私聊本人 2 行、对方 1 行' in page.inner_text('.annualNote')
        assert page.locator('.yearMatrix button:disabled').count()==10
        press('2023-11 · 本人 1')
        assert '私聊 · 本人 1 行 · 对方 1 行' in page.inner_text('.yearDetail')
        assert '报价多少' not in page.inner_text('.yearDetail')
        press('本人私聊样本')
        page.locator('.yearDetail').get_by_text('单号 Q1 报价多少？',exact=True).wait_for()
        year.select_option('2024')
        assert '报价多少' not in page.inner_text('#toolBody')
        press('2024-01 · 对方 1')
        assert '本月没有可核对的本人' in page.inner_text('.yearDetail')
        assert not page.get_by_role('button',name='本人私聊样本').count()
        press('2024-07 · 仅月度')
        assert '证据表没有本月的行' in page.inner_text('.yearDetail')
        year.select_option('2023')
        press('2023-11 · 本人 1')
        press('本人私聊样本')
        press('核对联系人')
        page.get_by_text('核对示例甲',exact=True).wait_for()
        press('查看提问与承诺')
        press('返回原月份')
        assert year.input_value()=='2023' and '2023-11' in page.inner_text('.monthReturn')
        assert '报价多少' not in page.inner_text('#toolBody')
        assert page.get_by_role('button',name='2023-11 · 本人 1').get_attribute('aria-pressed')=='true'
        press('返回月份列表')
        assert '第 2 / 2 页' in page.inner_text('#toolBody')
        november=page.locator('.qualityRow').filter(has_text='2023-11')
        november.get_by_role('button',name='私聊正文',exact=True).click()
        assert '核对示例甲' not in page.inner_text('#toolBody')
        press('核对联系人')
        page.get_by_text('核对示例甲',exact=True).wait_for()
        assert '同名档案 2 份' in page.inner_text('.monthPerson:not(:empty)')
        assert '本次 · 人物 1 · 会话 2' in page.inner_text('.monthPerson:not(:empty)')
        assert '匹配私聊 3 行' in page.inner_text('.monthPerson:not(:empty)')
        assert '示例采购群' not in page.inner_text('#toolBody')
        assert page.locator('.monthPerson canvas').count()==1
        assert page.evaluate('tool.scrollWidth<=tool.clientWidth')
        press('查看提问与承诺')
        page.locator('.sheetRecap').wait_for()
        assert '联系前回顾 · 可查 3 行' in page.inner_text('#toolBody')
        assert '核对示例甲' in page.inner_text('.sheetRecap')
        assert all(w not in page.inner_text('#toolBody') for w in ('P1','AUD','报价多少','图纸','发货'))
        press('跨年核对发言方向')
        press('仅见本人发言 · 2 个月')
        assert '2023-11 · 仅见本人发言' in page.inner_text('.monthSides')
        assert page.locator('.monthSides .proofText:visible').count()==0
        assert page.locator('.monthSides .yearOptions').first.evaluate('''el=>{
          const chosen=el.querySelector('button[aria-pressed="true"]'),other=el.querySelector('button[aria-pressed="false"]');
          return getComputedStyle(chosen).backgroundColor!==getComputedStyle(other).backgroundColor;
        }''')
        assert '报价多少' not in page.inner_text('.monthSides')
        press('2023-11 本人样本')
        page.get_by_text('单号 Q1 报价多少？',exact=True).wait_for()
        assert '证据表第 2 行' in page.inner_text('.monthSides')
        assert page.locator('.monthSides .proofText:visible').count()==1
        assert 'AUD' not in page.inner_text('#toolBody')
        assert page.evaluate('tool.scrollWidth<=tool.clientWidth')
        press('仅见对方发言 · 1 个月')
        assert '报价多少' not in page.inner_text('#toolBody')
        press('2024-01 对方样本')
        page.get_by_text('单号 T1 我明天发货',exact=True).wait_for()
        press('我答应过的 · 1')
        assert '我明天发货' not in page.inner_text('#toolBody')
        press('查看第 6 行及后续')
        page.locator('#toolBody').get_by_text('单号 A1 我会发图纸',exact=True).first.wait_for()
        assert 'AUD' not in page.inner_text('#toolBody')
        press('返回上次查询')
        assert page.get_by_role('button',name='仅见对方发言 · 1 个月',exact=True).get_attribute('aria-pressed')=='true'
        assert '我明天发货' not in page.inner_text('#toolBody')
        press('对方答应过的 · 1')
        assert page.get_by_role('button',name='查看第 7 行及后续').count()==1
        press('返回原月份')
        assert '2023-11' in page.inner_text('.monthReturn')
        assert '第 2 / 2 页' in page.inner_text('#toolBody')
        assert page.get_by_role('button',name='数量待核 · 9').get_attribute('aria-pressed')=='true'
        assert all(w not in page.inner_text('#toolBody') for w in ('核对示例甲','AUD','报价多少','图纸','发货'))
        press('群聊正文')
        press('核对群分类')
        page.get_by_text('示例采购群',exact=True).wait_for()
        assert '核对联系人' not in page.inner_text('#toolBody') and '查看提问与承诺' not in page.inner_text('#toolBody')
        press('收起文字')
        assert '示例采购群' not in page.inner_text('#toolBody')
        page.click('#toolClose')
        press('断开并返回')
        page.click('#deskStart')
        page.set_input_files('.deskSetup input[type=file]',contact_files(people+'\nA1,P1,重复档案'))
        press('按月核对记录')
        press('下一页月份')
        november.get_by_role('button',name='私聊正文',exact=True).click()
        november.get_by_text('人物表的编号组合重复。请核对原表。',exact=True).wait_for()
        assert '核对联系人' not in page.inner_text('#toolBody') and '查看提问与承诺' not in page.inner_text('#toolBody')
        page.click('#toolClose')
        press('断开并返回')
        assert not requests and not errors,(requests,errors)
        print('PASS scoped monthly contact, questions, pledge proof, namesake and group separation, return to page two')
        page.set_viewport_size({'width':375,'height':800})
        page.click('#deskStart')
        page.set_input_files('.deskSetup input[type=file]',[
            sample('月度','月份,数量\n2024-02,2'),
            sample('人物','chat_id,称谓列\nC1,样例档案'),
            sample('群分类','conv_id,分类\nC1,样例分类'),
            sample('证据','conv_id,时间,本人标志,群标志,自定内容,密码,msg_id\nC1,2024-02-01,0,0,样例私聊,,m1\nC1,2024-02-02,1,1,样例群聊,,m2\nC1,2024-02-03,1,1,[语音消息],,m3')])
        def press(name):page.get_by_role('button',name=name,exact=True).click()
        def column(label,value):page.get_by_label(label,exact=True).select_option(value)
        press('对齐列名')
        form=page.locator('.deskAlign')
        assert not any(w in form.inner_text() for w in ('样例','密码','msg_id'))
        column('人物表称呼','1-0')
        column('证据表方向','2-1')
        column('证据表会话类型','3-1')
        column('证据表文本','3-0')
        assert form.get_by_role('button',name='重新核对四表').is_disabled()
        assert '每列限用一次' in form.inner_text()
        column('证据表文本','4-0')
        form.locator('input[type=checkbox]').check()
        assert '1 表示群聊，0 表示私聊' in form.inner_text()
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth && document.querySelector("#tool").scrollWidth<=document.querySelector("#tool").clientWidth')
        press('重新核对四表')
        page.locator('#localDesk').get_by_text('本次人工对齐 5 列',exact=False).wait_for()
        assert page.evaluate('sheetDesk.data.totals.text===2 && sheetDesk.data.totals.full===0 && sheetDesk.data.profiles.evidence.matched===1 && sheetDesk.data.totals.groupMatch===2')
        assert '媒体占位 1 行' in page.inner_text('#localDesk')
        page.get_by_text('私聊和群聊各有多少文字可查',exact=True).click()
        detail=page.inner_text('#localDesk')
        assert '私聊可对应唯一档案的正文 0 行，通用文本 1 行' in detail
        assert '群聊可对应唯一分类行的正文 0 行，通用文本 1 行' in detail
        assert '样例私聊' not in detail and '样例群聊' not in detail
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        press('查看核对结果')
        assert '2 / 3 行（66.6%）' in page.inner_text('#toolBody')
        press('抽查本批查询')
        page.get_by_text('本批查询抽查 · 已核对 2/5 项',exact=True).wait_for()
        page.get_by_text('查看交接摘要',exact=True).click()
        slim=page.get_by_label('四表交接摘要',exact=True).input_value()
        assert '手动对齐 5 列' in slim and '查询 2/5' in slim and '媒体占位 1' in slim
        assert not any(raw in slim for raw in ('样例私聊','样例群聊','C1','2024','样例档案','群标志','起始行'))
        assert page.evaluate('tool.scrollWidth<=tool.clientWidth')
        first=page.locator('.deskChecks>div').first
        assert first.locator('strong').inner_text()=='月报' and first.locator('span').inner_text()=='无样本'
        assert '没有能按日回顾的本人文字' in first.locator('small').inner_text()
        assert '样例档案' not in page.inner_text('#toolBody')
        press('含媒体占位 · 1')
        assert '证据表起始行示例 4' in page.inner_text('#toolBody')
        page.click('#toolClose')
        page.locator('.deskTabs button').nth(1).click()
        page.fill('.deskFind input','样例档案')
        page.locator('.deskFind button').first.click()
        page.locator('.localSheet details summary').filter(has_text='样例档案').first.click()
        press('查证据')
        page.locator('#toolBody').get_by_text('样例私聊',exact=True).wait_for()
        assert '样例群聊' not in page.inner_text('#toolBody')
        page.click('#toolClose')
        press('对齐列名')
        assert page.get_by_label('证据表文本',exact=True).input_value()=='4-0'
        press('恢复自动识别')
        page.locator('#tool').wait_for(state='hidden')
        assert page.evaluate('sheetDesk.data.mapped===0 && !sheetDesk.data.profiles && !sheetDesk.flow')
        # Two aliases, no separate person column. Never infer a group portrait.
        press('断开并返回')
        page.click('#deskStart')
        page.set_input_files('.deskSetup input[type=file]',[
            sample('月度','月份,数量\n2024-02,4'),
            sample('人物','conv_id,称呼\nRC1,同名样例\nRC2,同名样例'),
            sample('群分类','conv_id,群名\nRC1,无关群'),
            sample('证据','conv_id,时间,方向,会话类型,原文\nRC1,2024-02-04,我,私聊,合成记录甲\nRC2,2024-02-05,对方,私聊,合成记录乙\nRC1,2024-02-20,对方,群聊,群样例\nRC1,2024-02-03,我,私聊,旧记录甲')])
        page.locator('.deskTabs button').nth(1).click()
        assert '同名 1 组，涉及 2 份档案' in page.inner_text('#localDesk')
        page.fill('.deskFind input','同名样例')
        page.locator('.deskFind button').first.click()
        cards=page.locator('.localSheet details summary').filter(has_text='同名样例')
        cards.first.wait_for()
        assert cards.count()==2
        assert '同名 2 份 · 私聊 2 行 · 表内最近 2024-02-04' in cards.nth(0).inner_text()
        assert '同名 2 份 · 私聊 1 行 · 表内最近 2024-02-05' in cards.nth(1).inner_text()
        assert '2024-02-20' not in page.inner_text('#toolBody')
        cards.first.click()
        page.locator('.sheetPhoto summary').first.click()
        page.locator('.sheetPhoto input[type=file]').first.evaluate("""async el=>{
          const c=document.createElement('canvas');c.width=c.height=12;
          const ctx=c.getContext('2d');ctx.fillStyle='#234567';ctx.fillRect(0,0,12,12);
          const blob=await new Promise(done=>c.toBlob(done,'image/png'));
          const transfer=new DataTransfer();transfer.items.add(new File([blob],'fixture.png',{type:'image/png'}));
          el.files=transfer.files;el.dispatchEvent(new Event('change'));
        }""")
        press('确认这张头像')
        cards.first.locator('canvas[data-photo=true]').wait_for()
        assert not cards.nth(1).locator('canvas[data-photo=true]').count()
        assert page.evaluate('sheetDesk.photos.size===1 && tool.scrollWidth<=tool.clientWidth')
        press('查证据')
        page.locator('#toolBody').get_by_text('合成记录甲',exact=True).wait_for()
        page.locator('.localSheet summary canvas[data-photo=true]').first.wait_for()
        assert '合成记录乙' not in page.inner_text('#toolBody') and '群样例' not in page.inner_text('#toolBody')
        page.click('#toolClose')
        page.evaluate('window.syntheticOldPhotos=sheetDesk.photos')
        press('断开并返回')
        assert page.evaluate('!sheetDesk && !window.syntheticOldPhotos.size')
        # Choose the 30th of 40 identical names in a 45-row list. Another profile
        # and a group share its room and order number. A multiline field
        # before these records shifts their physical lines by one.
        page.click('#deskStart')
        page.get_by_label('连接后抽查五项查询').uncheck()
        people=['conv_id,person_id,称呼,备注列']
        records=['conv_id,person_id,时间,is_me,chat_type,原文']
        for i in range(1,46):
            room='D30' if i==31 else 'D'+str(i)
            suffix='"第一行\n第二行"' if i==1 else ''
            label='合成同名甲' if i<=40 else '合成同名乙'
            people.append(f'{room},U{i},{label},{suffix}')
            text={30:'单号 Q8 我明天发货',31:'单号 Q8 我后天发货'}.get(i,'合成示例')
            records.append(f'{room},U{i},2025-02-01,1,private,{text}')
        records+=['D30,U30,2025-02-02,1,group,单号 Q8 我今晚发货',
                  'D30,U30,2025-02-03,1,private,单号 Q8 我改到明天发货']
        page.set_input_files('.deskSetup input[type=file]',[
            sample('月度','月份,数量\n2025-02,47'),sample('人物','\r\n'.join(people)),
            sample('群分类','conv_id,群名\nD30,同号样例群'),sample('证据','\n'.join(records))])
        page.locator('.deskTabs button').nth(1).click()
        page.fill('.deskFind input','合成同名')
        press('查人')
        status=page.locator('.localSheet [role=status]').first
        cards=page.locator('.localSheet details summary').filter(has_text='合成同名')
        target=cards.filter(has_text='第 32 行 · 称呼')
        def people_page(number,size):
            status.filter(has_text=f'人物结果第 {number} 页').wait_for()
            assert cards.count()==size and not page.locator('.localSheet details[open] > summary').filter(has_text='合成同名').count()
        people_page(1,20)
        press('下一页')
        people_page(2,20)
        caption=target.inner_text()
        target.click()
        press('联系前回顾')
        head=page.locator('.sheetRecap .recapHead')
        assert all(s in head.inner_text() for s in ('合成同名甲','人物表第 32 行','同名 40 份'))
        press('查看全部承诺 · 1')
        press('查看第 31 行及后续')
        page.locator('.sheetTrack summary').filter(has_text='第 48 行 · 原文').wait_for()
        assert not any(s in page.inner_text('#toolBody') for s in ('合成同名','我今晚发货','我后天发货'))
        press('返回上次查询')
        assert '人物表第 32 行' in head.inner_text()
        press('返回上次查询')
        people_page(2,20)
        assert target.inner_text()==caption and target.evaluate('e=>document.activeElement===e')
        target.click()
        press('查证据')
        page.locator('.localSheet summary').filter(has_text='我改到明天发货').wait_for()
        assert not any(s in page.inner_text('#toolBody') for s in ('我今晚发货','我后天发货'))
        press('返回上次查询')
        people_page(2,20)
        assert target.evaluate('e=>document.activeElement===e')
        press('下一页')
        people_page(3,5)
        press('上一页人物')
        people_page(2,20)
        press('上一页人物')
        people_page(1,20)
        # The last 5 names do not match. Do not offer a third page
        # when the 40th match filled the second batch exactly.
        page.get_by_label('本机检索词').fill('合成同名甲')
        page.get_by_label('本机检索词').press('Enter')
        people_page(1,20)
        press('下一页')
        people_page(2,20)
        assert not page.get_by_role('button',name='下一页',exact=True).is_visible()
        page.click('#toolClose')
        press('断开并返回')
        # Save a real browser reminder with a synthetic source. Its original
        # and follow-ups can be checked without choosing the same files again.
        page.click('#deskStart')
        page.set_input_files('.deskSetup input[type=file]',[
            sample('月度','月份,数量\n2024-02,3'),
            sample('人物','conv_id,称呼\nAQ,样例店'),
            sample('群分类','conv_id,群名\nAG,样例群'),
            sample('证据','conv_id,时间,方向,会话类型,原文,msg_id\nAQ,2024-02-01,对方,私聊,单号 G9 有库存吗？,T1\nAQ,2024-02-02,我,私聊,单号 G9 我查一下,T2\nAQ,2024-02-03,我,群聊,单号 G9 有库存,T3')])
        page.locator('.deskTabs button').nth(2).click()
        def linked_draft():
            page.locator('.deskGrid button').first.click()
            press('核对第 2 行及后续')
            press('关联原句起草提醒')
        linked_draft()
        page.locator('#tool').wait_for(state='hidden')
        assert page.input_value('#task')=='核对待回复问题' and not page.input_value('#when')
        assert page.evaluate('reminders.length===0 && !!draftLink')
        page.fill('#when','2035-01-10T10:00')
        press('添加提醒')
        page.locator('#status').filter(has_text='已安排本机提醒').wait_for()
        assert page.evaluate('reminders.length===1 && !draftLink')
        assert page.evaluate("!/(AQ|库存|样例店|T1|G9|原文)/.test(JSON.stringify(reminders))")
        linked_draft()
        page.get_by_text('已有该来源的未完成提醒，未创建新草稿。',exact=True).wait_for()
        press('查看已有提醒')
        assert page.evaluate('reminders.length===1 && !draftLink')
        press('核对来源 · 第 2 行')
        page.get_by_text('已核对第 2 行 · 2024-02-01 · 其他发言',exact=True).wait_for()
        assert not page.locator('.localSheet input[type=file]').count()
        assert '单号 G9' not in page.inner_text('#toolBody')
        press('核对后续变化')
        page.get_by_text('同单后续 1 条 · 仅简短回应',exact=False).wait_for()
        assert '单号 G9' not in page.inner_text('#toolBody')
        press('另选原批次证据表')
        assert page.locator('.localSheet input[type=file]').count()==1
        page.click('#toolClose')
        press('批量核对提醒')
        page.get_by_text('已核对 1 项 · 未匹配 0 项',exact=True).wait_for()
        assert not page.locator('.localSheet input[type=file]').count()
        assert '单号 G9' not in page.inner_text('#toolBody')
        assert page.evaluate('sheetDesk.files.size===4 && reminders.length===1 && tool.scrollWidth<=tool.clientWidth')
        page.click('#toolClose')
        page.locator('.deskTabs button').first.click()
        page.locator('.deskAgenda button:visible').first.wait_for()
        # Only synthetic reminder times are changed in memory, never the database.
        page.evaluate("""() => {
          window.savedTime=reminders[0].time;
          reminders[0].time=new Date().setHours(-1,0,0,0);
          tick();
        }""")
        assert page.locator('.deskAgenda button:visible').all_text_contents()==['往日逾期 · 1 项']
        assert not any(x in page.inner_text('#localDesk') for x in ('样例店','单号 G9','查一下','核对待回复问题'))
        page.set_viewport_size({'width':320,'height':740})
        assert page.evaluate("document.querySelector('.deskAgenda').scrollWidth<=document.querySelector('.deskAgenda').clientWidth")
        press('往日逾期 · 1 项')
        page.get_by_text('已核对 1 项 · 未匹配 0 项',exact=True).wait_for()
        press('核对第 2 行后续')
        page.get_by_text('同单后续 1 条 · 仅简短回应',exact=False).wait_for()
        assert '单号 G9' not in page.inner_text('#toolBody') and '样例店' not in page.inner_text('#toolBody')
        assert page.evaluate("tool.scrollWidth<=tool.clientWidth && !reminders[0].done")
        if '--local-browser' in sys.argv:
            # Simulate the phone in an independent browser context with no
            # access to the desktop storage. No profile or source ID leaves it.
            import secrets
            secret=secrets.token_hex(16)
            press('准备本页手机简报')
            pick=page.locator('.sheetPocket')
            pick.get_by_text('可选 1 项 · 暂缓 0 项',exact=True).wait_for()
            assert '单号 G9' not in pick.inner_text() and '样例店' not in pick.inner_text()
            toggle=pick.locator('input[type=checkbox]')
            assert not toggle.is_checked() and not pick.locator('.singleTransfer').count()
            toggle.check()
            assert not any(w in pick.inner_text() for w in ['准备系统分享','准备复制密文'])
            assert page.evaluate('tool.scrollWidth<=tool.clientWidth')
            def store_file(device,area,label):
                area.get_by_label('导出交接口令',exact=True).fill(secret)
                area.get_by_label('重复交接口令',exact=True).fill(secret)
                with device.expect_download() as saved:
                    area.get_by_role('button',name=label,exact=True).click()
                return saved.value.path().read_bytes()
            def open_file(device,raw,reply=False):
                area=device.locator('#toolBody .singleTransfer[open]').filter(has=device.locator('input[type=file]'))
                area.get_by_label('核对回执文件' if reply else '简报文件',exact=True).set_input_files(
                    dict(name='r.jwr' if reply else 'p.jwb',mimeType='application/octet-stream',buffer=raw))
                area.get_by_label('接收交接口令',exact=True).fill(secret)
                area.get_by_role('button',name='校验核对回执' if reply else '解密查看简报',exact=True).click()
            page.evaluate("reminders[0].paused=true")
            pick.get_by_role('button',name='下载加密简报').click()
            assert '提醒已变化' in pick.inner_text() and page.evaluate('!sheetDesk.lastPocket')
            page.evaluate("reminders[0].paused=false")
            toggle.uncheck()
            assert not pick.locator('.singleTransfer').count()
            toggle.check()
            raw=store_file(page,pick,'下载加密简报')
            assert raw.startswith(b'JWB1') and '库存'.encode() not in raw
            assert page.evaluate('sheetDesk.lastPocket.selected.length===1&&!reminders[0].done')
            phone=browser.new_page(viewport={'width':375,'height':812},timezone_id='Australia/Brisbane')
            phone.set_default_timeout(5000)
            phone.on('pageerror',lambda e:errors.append(str(e)))
            phone.goto(url+'mobile/')
            phone.on('request',lambda req:requests.append(req.url))
            phone.click('#readPocket')
            open_file(phone,raw)
            phone.locator('#toolBody input[type=checkbox]').first.check()
            body=phone.inner_text('#toolBody')
            assert '核对待回复问题 · 库存' in body
            assert not any(w in body for w in ['样例店','AQ','G9','T1','第 2 行','有库存吗','我查一下','csv1'])
            phone.get_by_text('导出核对回执',exact=True).click()
            receipt=store_file(phone,phone.locator('#toolBody .singleTransfer[open]').filter(has_text='导出核对回执'),'下载加密回执')
            assert receipt.startswith(b'JWR1')
            # The latest matching brief displays source positions only on
            # the PC. A changed reminder loses the locator even mid-review.
            page.click('#toolClose')
            press('核对手机回执')
            open_file(page,raw)
            page.get_by_text('本机对应证据表第 2 行',exact=False).wait_for()
            open_file(page,receipt,True)
            page.get_by_text('已核对 1 项 · 未核对 0 项',exact=True).wait_for()
            assert '本机对应证据表第 2 行' in page.inner_text('#toolBody')
            press('只核对变化')
            page.get_by_text('原行和已识别的后续与导出时一致',exact=True).wait_for()
            assert page.evaluate('!reminders[0].done&&!reminders[0].paused')
            page.evaluate('reminders[0].paused=true')
            press('合并并继续核对')
            page.get_by_text('对应提醒已变化或暂停',exact=False).wait_for()
            assert '本机对应证据表' not in page.inner_text('#toolBody')
            assert '关联提醒已变化，未合并' in page.inner_text('#toolBody')
            assert page.get_by_role('button',name='合并并继续核对',exact=True).is_disabled()
            assert page.evaluate('!reminders[0].done&&reminders[0].paused')
            page.evaluate('reminders[0].paused=false;tick()')
            page.click('#toolClose')
            press('核对手机回执')
            open_file(page,raw);open_file(page,receipt,True)
            scan=page.get_by_label('另选更新后的证据表',exact=True)
            scan.set_input_files(sample('人物','conv_id,称呼\nAQ,任意'))
            press('合并并继续核对')
            page.get_by_text('无法完整复核',exact=False).wait_for()
            assert page.evaluate('!reminders[0].done&&!reminders[0].paused')
            snapshot='conv_id,时间,方向,会话类型,原文,msg_id\nAQ,2024-02-01,对方,私聊,单号 G9 有库存吗？,T1\nAQ,2024-02-02,我,私聊,单号 G9 我查一下,T2\nAQ,2024-02-03,我,群聊,单号 G9 有库存,T3'
            scan.set_input_files(sample('证据',snapshot+'\nAQ,2024-02-04,我,私聊,单号 G9 有现货,T4'))
            press('合并并继续核对')
            page.get_by_text('暂缓 · 有同题答复线索',exact=True).wait_for()
            assert '本次未合并' in page.inner_text('.pocketRecheck')
            assert '本次全部暂缓' in page.inner_text('.pocketReviewStatus')
            assert '请选择要补入' not in page.inner_text('#toolBody')
            assert page.get_by_role('button',name='合并并继续核对',exact=True).is_disabled()
            assert page.get_by_role('checkbox',name='补入原第 1 项',exact=False).is_disabled()
            assert all(word not in page.inner_text('#toolBody') for word in ['单号 G9','有现货','样例店','我查一下','T4'])
            for width in (320,390,920):
                page.set_viewport_size({'width':width,'height':830})
                assert page.evaluate('tool.scrollWidth<=tool.clientWidth')
            page.set_viewport_size({'width':320,'height':740})
            scan.set_input_files(sample('证据',snapshot))
            press('只核对变化')
            page.get_by_text('原行和已识别的后续与导出时一致',exact=True).wait_for()
            assert not page.get_by_text('暂缓 · 有同题答复线索',exact=True).count()
            first=page.get_by_role('checkbox',name='补入原第 1 项',exact=False)
            assert not first.is_checked() and first.is_enabled()
            first.check()
            press('合并并继续核对')
            page.get_by_text('已核对 1 / 1',exact=True).wait_for()
            assert page.evaluate('!reminders[0].done&&!reminders[0].paused&&reminders.length===1')
            page.click('#toolClose')
            press('往日逾期 · 1 项')
            print('PASS private receipt recheck, header mismatch, later answers, explicit reselection and original reminder')
            press('准备本页手机简报')
            toggle.check()
            phone.close()
            other=store_file(page,pick,'下载加密简报')
            assert other!=raw
            page.click('#toolClose')
            press('核对手机回执')
            open_file(page,other)
            page.get_by_text('本机对应证据表第 2 行',exact=False).wait_for()
            open_file(page,receipt,True)
            page.locator('#toolBody').filter(has_text='无法匹配').wait_for()
            page.click('#toolClose')
            press('核对手机回执')
            open_file(page,raw)
            page.get_by_text('没有本次连接的对应位置',exact=False).wait_for()
            assert '本机对应证据表' not in page.inner_text('#toolBody')
            open_file(page,receipt,True)
            page.get_by_text('已核对 1 项 · 未核对 0 项',exact=True).wait_for()
            press('合并并继续核对')
            page.get_by_text('已核对 1 / 1',exact=True).wait_for()
            assert page.evaluate('!reminders[0].done&&!reminders[0].paused&&reminders.length===1')
            page.click('#toolClose')
            press('往日逾期 · 1 项')
            print('PASS two isolated Chromium contexts, JWB1/JWR1, stale state, wrong pair, manual merge and unchanged reminder')
        press('定位这条提醒')
        assert page.evaluate("document.querySelector('#planner').open && !tool.open")
        page.evaluate("reminders[0].time=new Date().setHours(0,0,0,0);tick()")
        assert page.locator('.deskAgenda button:visible').all_text_contents()==['今天已到期 · 1 项']
        page.evaluate('reminders[0].paused=true;tick()')
        assert not page.locator('.deskAgenda').is_visible()
        page.evaluate('reminders[0].paused=false;reminders[0].time=window.savedTime;tick()')
        page.set_viewport_size({'width':375,'height':812})
        if '--local-browser' in sys.argv:
            assert page.evaluate('window.priorDeskSnapshot=sheetDesk;!!sheetDesk.lastPocket')
        press('断开并返回')
        if '--local-browser' in sys.argv:
            assert page.evaluate('!window.priorDeskSnapshot.lastPocket')
            page.evaluate('delete window.priorDeskSnapshot')
        assert page.evaluate('!refreshSheetAgenda && !sheetDesk')
        press('核对来源 · 第 2 行')
        assert page.locator('.localSheet input[type=file]').count()==1
        page.click('#toolClose')
        # Recheck several pending items against a newer export. The phone
        # payload is limited to uncovered topics and never contains hold notes.
        if '--local-browser' in sys.argv:
            page.click('#deskStart')
            newer=['conv_id,person_id,时间,is_me,chat_type,原文,msg_id',
                   'D1,P1,2025-01-01,1,private,单号 A1 什么时候发货？,N1',
                   'D1,P1,2025-01-01,0,private,单号 A2 我明天发货,N2',
                   'D1,P1,2025-01-01,1,private,单号 A3 样品寄出了吗？,N3',
                   'D1,P1,2025-01-01,1,private,单号 A4 什么时候发货？运费多少？,N4',
                   'D1,P1,2025-01-02,0,private,单号 A1 我已发货,N5',
                   'D1,P1,2025-01-02,0,private,单号 A2 我改到明天发货,N6',
                   'D1,P1,2025-01-02,0,private,单号 A3 我取消了寄样品,N7',
                   'D1,P1,2025-01-02,0,private,单号 A4 我已发货,N8']
            page.set_input_files('.deskSetup input[type=file]',[
                sample('月度','月份,数量\n2025-01,8'),sample('人物','conv_id,person_id,称呼\nD1,P1,合成店铺'),
                sample('群分类','conv_id,群名\nG1,合成群'),sample('证据','\n'.join(newer))])
            page.locator('.deskGrid').wait_for()
            page.evaluate("""async rows=>{
              window.beforeReview=reminders;
              const t=sheetDesk.files.get('证据'),fields=csvReviewFields(t,false);
              reminders=[];
              for(const [i,text] of rows.entries()){
                const candidate=csvOriginCandidate(t,fields,text.split(','),i+2);
                reminders.push({task:'合成私有标题',time:Date.UTC(2030,5,1,12,i),link:await csvSealCandidate(candidate),done:false});
              }
              window.unchanged=JSON.stringify(reminders);
              tick();
            }""",newer[1:5])
            page.locator('.deskAgenda button:visible').first.click()
            press('准备本页手机简报')
            pick=page.locator('.sheetPocket')
            pick.get_by_text('可选 1 项 · 暂缓 3 项',exact=True).wait_for()
            assert pick.locator('input[type=checkbox]').count()==1
            assert all(w in pick.inner_text() for w in ['第 2 行 · 提到已办理','第 3 行 · 提到改期','第 4 行 · 提到取消某一事项','只列余下话题','核对对方答复 · 运费'])
            assert all(w not in pick.inner_text() for w in ['单号 A','合成店铺','A4','D1','我已发货','合成私有标题','交期'])
            for width in (320,390,920):
                page.set_viewport_size({'width':width,'height':830})
                assert page.evaluate('tool.scrollWidth<=tool.clientWidth')
            page.set_viewport_size({'width':375,'height':812})
            press('核对第 5 行后续')
            page.get_by_text('另需核实 · 运费',exact=False).wait_for()
            assert page.evaluate("window.unchanged===JSON.stringify(reminders)")
            page.click('#toolClose')
            page.evaluate("reminders=window.beforeReview;delete window.beforeReview;delete window.unchanged;tick()")
            press('断开并返回')
            print('PASS outstanding topics only, per-line holds, masked reasons, unchanged desktop reminders')
        # No body or ID should be needed to check a duplicate or a conflict.
        page.click('#deskStart')
        page.set_input_files('.deskSetup input[type=file]',[
            sample('月度','月份,数量\n2024-02,12'),
            sample('人物','conv_id,person_id,称呼\nRA,PA,"虚构\n称呼"\n\nRA,PA,同号\nRB,PB,另一个'),
            sample('群分类','conv_id,群名\nGG,合成群'),
            sample('证据','conv_id,person_id,时间,is_me,chat_type,原文\nRA,PA,2024-02-01,0,private,"虚构\n正文"\n\n'+'RA,PA,2024-02-01,0,private,核对专用\n'*10+'RB,PA,2024-02-01,0,private,保密样本')])
        press('查看未关联原因 · 12 行')
        page.set_viewport_size({'width':320,'height':735})
        page.get_by_text('查看行号',exact=True).first.click()
        assert page.locator('.issueLine').count()==8
        assert page.locator('.issueLine').first.inner_text()=='证据表第 2 行 · 对照人物表第 2、5 行'
        page.locator('.issuePages').get_by_text('下一页',exact=True).click()
        assert page.locator('.issueLine').count()==3
        page.get_by_placeholder('证据表起始行').fill('15')
        press('定位行号')
        assert page.locator('.issueLine[aria-current]').inner_text()=='证据表第 15 行 · 对照人物表第 6 行'
        assert '第 15 行' in page.inner_text('.issueFind small')
        page.get_by_text('查看行号',exact=True).first.click()
        assert '第 15 行' not in page.inner_text('.issueFind small')
        assert page.get_by_placeholder('证据表起始行').input_value()==''
        page.get_by_placeholder('证据表起始行').fill('2')
        press('定位行号')
        page.locator('.issuePages').get_by_text('下一页',exact=True).click()
        assert '第 2 行' not in page.inner_text('.issueFind small')
        page.get_by_placeholder('证据表起始行').fill('15')
        press('定位行号')
        page.get_by_text('收起行号',exact=True).click()
        assert '第 15 行' not in page.inner_text('.issueFind small')
        assert not any(x in page.inner_text('#toolBody') for x in ('核对专用','虚构','保密样本','另一个','RA','PA'))
        assert page.evaluate("tool.scrollWidth<=tool.clientWidth")
        page.evaluate("window.oldIndex=deskLinks.get(sheetDesk.files.get('证据')).positions")
        page.click('#toolClose')
        press('断开并返回')
        assert page.evaluate("window.oldIndex.read('repeated',0)===null && !sheetDesk")
        page.set_viewport_size({'width':375,'height':812})
        # One group has cues with incompatible evidence keys. It must not
        # inherit the other cue's classification or pass the row coverage test.
        page.click('#deskStart')
        page.set_input_files('.deskSetup input[type=file]',[
            sample('月度','月份,数量\n2024-02,5'),
            sample('人物','conv_id,称呼\nAC,临时称呼'),
            sample('群分类','conv_id,群名,evidence_id\nAG,错误群名,E1\nBG,正确群名,E2'),
            sample('证据','conv_id,时间,is_me,chat_type,原文,evidence_id\nAG,2024-02-01,0,group,求购十箱产品,E1\nAG,2024-02-02,0,group,求购十张桌子,X1\nBG,2024-02-03,0,group,求购十套窗帘,E2\nXX,2024-02-04,0,private,未配私聊,P1\nXX,2024-02-05,0,private,未配私聊,P2')])
        press('查看未关联原因 · 3 行')
        assert '私聊没有对应档案 · 2 行' in page.inner_text('#toolBody')
        assert '证据表示例起始行 3' in page.inner_text('#toolBody')
        assert '其他共同编号缺失或不一致 · 1 行' in page.inner_text('#toolBody')
        assert page.evaluate('tool.scrollWidth<=tool.clientWidth && sheetDesk.data.totals.groupMatch===2')
        assert not any(x in page.inner_text('#toolBody') for x in ('错误群名','正确群名','求购','临时称呼','未配私聊','X1'))
        query=page.get_by_placeholder('证据表起始行')
        query.fill('3')
        press('定位行号')
        assert page.locator('.issueLine[aria-current]').inner_text()=='证据表第 3 行 · 对照群分类表第 2 行'
        query.fill('2')
        query.press('Enter')
        assert not page.locator('.issueLine').count() and '未在本批未关联记录中找到' in page.inner_text('#toolBody')
        query.fill('1')
        press('定位行号')
        assert '从 2 开始' in page.inner_text('#toolBody')
        page.get_by_text('查看表头与缺列',exact=True).click()
        page.get_by_text('逐表核对',exact=True).wait_for()
        press('对齐未识别的列')
        page.locator('.deskAlign').wait_for()
        page.click('#toolClose')
        page.locator('.deskGrid button').nth(3).click()
        press('显示本页群名和分类')
        page.get_by_text('正确群名',exact=True).wait_for()
        assert '群名待核' in page.inner_text('#toolBody') and '错误群名' not in page.inner_text('#toolBody')
        page.click('#toolClose')
        press('断开并返回')
        page.click('#deskStart')
        page.set_input_files('.deskSetup input[type=file]',[
            sample('月度','月份,数量\n2024-02,3'),
            sample('人物','conv_id,person_id,称呼\nA1,P1,合成档案'),
            sample('群分类','conv_id,群名\nA1,合成群'),
            sample('证据','conv_id,person_id,时间,is_me,chat_type,原文,文本,msg_id,voice_transcript\nA1,P1,2024-02-03,0,private,[语音消息],虚构旁列,V1,请核对蓝盒样件\nA1,P1,2024-02-02,1,private,,单号 Q1 报价多少？,M1,蓝盒样件错误旁注\nA1,P1,2024-02-03,0,group,[图片],虚构群旁列,V2,蓝盒样件图片旁注')])
        page.locator('#localDesk').get_by_text('可查语音转写 1 / 1 行',exact=False).wait_for()
        assert '蓝盒' not in page.inner_text('#localDesk')
        page.locator('.deskTabs button').nth(1).click()
        page.fill('.deskFind input','蓝盒 样件')
        press('查记录')
        local=page.locator('.localSheet')
        local.get_by_text('命中 1 行',exact=False).wait_for()
        assert 'voice_transcript' not in local.locator('.sheetPick').text_content()
        assert '请核对蓝盒样件' not in local.inner_text()
        local.locator('summary').filter(has_text='语音转写 · 证据表第 2 行').click()
        local.get_by_text('请核对蓝盒样件',exact=True).wait_for()
        assert '原占位 [语音消息]' in local.inner_text() and '不能当作原话' in local.inner_text()
        assert not any(x in local.inner_text() for x in ('旁注','起草跟进提醒','核对同单记录'))
        assert page.evaluate('tool.scrollWidth<=tool.clientWidth')
        page.click('#toolClose')
        page.locator('.deskTabs button').first.click()
        press('查看核对结果')
        assert page.locator('.deskHandoff textarea').count()==0
        page.evaluate("""() => {
          window.clipAttempts=[];window.allowHandoff=false;
          Object.defineProperty(navigator,'clipboard',{configurable:true,value:{
            readText(){throw Error('unexpected read')},
            async writeText(value){clipAttempts.push(value);if(!allowHandoff)throw Error('denied')}
          }});
        }""")
        press('抽查本批查询')
        page.get_by_text('本批查询抽查 · 已核对 4/5 项',exact=True).wait_for()
        final=page.locator('.deskChecks>div').last
        assert final.locator('strong').inner_text()=='群分类' and final.locator('span').inner_text()=='无样本'
        page.get_by_text('查看交接摘要',exact=True).click()
        compact=page.get_by_label('四表交接摘要',exact=True)
        clipped=compact.input_value()
        assert '来源抽查首条 · 通用文本列' in clipped and '私聊正文 0 · 私聊文本 1' in clipped
        assert '虚构旁列' not in clipped and '虚构群旁列' not in clipped
        assert '可查语音转写 1 / 1 行' in clipped and '蓝盒' not in clipped
        assert '查询 4/5' in clipped and '群分类 无样本' in clipped and '原表头' in clipped
        assert not any(raw in clipped for raw in ('合成群','Q1','A1','报价','[语音消息]','2024','合成档案'))
        assert page.evaluate("clipAttempts.length===0")
        press('复制交接摘要')
        page.get_by_text('无法自动复制，已选中摘要，请手动复制。',exact=True).wait_for()
        assert compact.evaluate('t=>t.readOnly && t.selectionStart===0 && t.selectionEnd===t.value.length')
        page.evaluate("window.allowHandoff=true")
        press('复制交接摘要')
        page.get_by_text('已复制交接摘要，未发送。',exact=True).wait_for()
        assert page.evaluate("clipAttempts")==[clipped,clipped]
        assert not any(x in page.inner_text('#toolBody') for x in ('合成档案','Q1','报价多少','[语音消息]','合成群'))
        page.click('#toolClose')
        press('查看核对结果')
        page.get_by_text('本批查询抽查 · 已核对 4/5 项',exact=True).wait_for()
        assert page.locator('.deskHandoff textarea').input_value()==clipped
        # A failed second scan must not leave the old handoff available.
        page.evaluate("""() => {
          window.savedFlow=csvCheckFlow;
          csvCheckFlow=async()=>{throw Error('合成文件失败细节')};
        }""")
        press('重新抽查本批查询')
        page.get_by_text('抽查中断，未保留部分结果。',exact=True).wait_for()
        assert not page.locator('.deskHandoff textarea').count()
        assert page.evaluate("!sheetDesk.handoff && !sheetDesk.flow && clipAttempts.length===2")
        assert '合成文件失败细节' not in page.inner_text('#toolBody')
        page.evaluate("() => {csvCheckFlow=window.savedFlow}")
        page.click('#toolClose')
        page.locator('.deskTabs button').nth(2).click()
        page.locator('.deskGrid button').first.click()
        page.get_by_role('button',name='核对第 3 行及后续',exact=True).wait_for()
        assert '报价多少' not in page.inner_text('#toolBody')
        press('核对第 3 行及后续')
        page.locator('.circleSource .sheetCell').filter(has_text='报价多少').wait_for()
        assert '通用文本列' in page.locator('.circleSource').inner_text()
        assert '第 2 行有语音占位' in page.inner_text('#toolBody') and '图片' not in page.locator('.circleSource').inner_text()
        assert page.evaluate('tool.scrollWidth<=tool.clientWidth')
        press('收起本条原句')
        assert '报价多少' not in page.inner_text('#toolBody')
        page.click('#toolClose')
        page.locator('.deskGrid button').nth(1).click()
        press('媒体待核 · 1')
        assert '等对方确认的 · 0' in page.inner_text('#toolBody')
        assert '语音 · 证据表第 2 行' in page.inner_text('#toolBody')
        assert '报价多少' not in page.inner_text('#toolBody')
        press('查看第 3 行及后续')
        page.get_by_text('单号 Q1 报价多少？',exact=True).wait_for()
        assert '第 2 行有语音占位' in page.inner_text('#toolBody')
        assert '可选关联原句' not in page.inner_text('#toolBody')
        page.click('#toolClose')
        press('断开并返回')
        lanes=page.locator('#localDesk .deskLanes')
        assert not lanes.count()
        def lane(name):
            return lanes.locator(f'button[data-lane="{name}"]')
        def check_lanes(counts=None):
            lanes.wait_for()
            expected={'我这边':None,'等对方':None,'无单号':None} if counts is None else counts
            assert lanes.locator('button').count()==len(expected)
            for name,value in expected.items():
                button=lane(name)
                assert button.is_visible() and button.is_enabled()
                assert button.locator('b').all_inner_texts()==([] if value is None else [str(value)])
            assert not any(x in page.locator('#localDesk').text_content() for x in
                           ('样例同名','虚拟三','虚拟五','Q2','Q3','Q4','有库存吗','我明天发货','报价多少'))
            assert lanes.evaluate('e=>e.scrollWidth<=e.clientWidth')

        page.click('#deskStart')
        assert page.locator('.deskPlace code').inner_text()==r'%LOCALAPPDATA%\WeChatSecretary'
        # Leave the browser clipboard and native picker untouched. Exercise the
        # actual folder path with a read-only fake that cannot enumerate files.
        page.click('#toolClose')
        page.evaluate("""() => {
          window.previousFolder=window.showDirectoryPicker;
          window.probes={round:0,seen:[],opened:[],bad:0};
          window.showDirectoryPicker=async opts=>{
            if(opts.mode!=='read')probes.bad++;
            const files=deskExamples();
            const round=++probes.round;
            return {kind:'directory',getFileHandle:async(name,opts)=>{
              if(opts.create!==false)probes.bad++;
              const f=files.find(x=>x.name===name);
              if(!f){probes.bad++;throw Error()}
              probes.seen.push(name);
              if(round===1&&[localSheetNames['证据'],localSheetNames['人物']].includes(name))
                throw new DOMException('not for display','NotFoundError');
              return {kind:'file',name,getFile:async()=>{probes.opened.push(name);return f}};
            }};
          };
        }""")
        page.click('#deskStart')
        press('选择整理文件夹')
        page.locator('.deskChooseStatus').filter(has_text='缺少').wait_for()
        decision=page.locator('.deskChooseStatus').inner_text()
        assert all(api['FILES'][k] in decision for k in ('人物','证据')) and 'not for display' not in decision
        probes=page.evaluate('probes')
        assert not probes['opened'] and not probes['bad'] and sorted(probes['seen'])==sorted(api['FILES'].values())
        press('选择整理文件夹')
        page.locator('.deskBar.deskExample').wait_for()
        probes=page.evaluate('probes')
        assert sorted(probes['opened'])==sorted(api['FILES'].values()) and not probes['bad']
        press('断开并返回')
        page.evaluate("window.showDirectoryPicker=undefined")
        page.click('#deskStart')
        assert not page.get_by_role('button',name='选择整理文件夹',exact=True).count()
        assert page.locator('.deskSetup input[type=file]').count()==1
        page.evaluate("() => { window.showDirectoryPicker=window.previousFolder }")
        press('用虚构示例体验')
        page.locator('.deskBar.deskExample').wait_for()
        assert '虚构示例' in page.inner_text('.deskBar')
        assert page.evaluate('sheetDesk.example && !refreshSheetAgenda')
        press('查看核对结果')
        press('抽查本批查询')
        page.locator('.deskChecks>div').last.wait_for()
        assert page.evaluate("sheetDesk.review.passed===5&&!sheetDesk.handoff")
        assert page.locator('#deskExampleHelp').is_visible()
        for forbidden in ['登记真机验收','保存无原文摘要','复制交接摘要','下载交接摘要']:
            assert not page.get_by_role('button',name=forbidden,exact=True).count()
        page.click('#toolClose')
        press('断开并返回')
        assert page.evaluate('!sheetDesk&&document.querySelector("#deskExampleHelp").hidden')
        print('PASS interactive examples isolated from real device checks and clipboard receipts')
        counts={'我这边':4,'等对方':1,'无单号':1}
        page.evaluate('''() => {
          window.scanCount=0;window.captureScan=csvCircleScan;
          csvCircleScan=(...args)=>{window.scanCount++;return window.captureScan(...args)};
        }''')
        page.click('#deskStart')
        page.set_input_files('.deskSetup input[type=file]',[
            sample('月度','月份,数量\n2024-02,10'),
            sample('人物','conv_id,称呼\nA,样例同名\nB,样例同名\nC,虚拟三\nD,虚拟四\nE,虚拟五\nF,虚拟六'),
            sample('群分类','conv_id,群名\nA,样例群'),
            sample('证据','conv_id,时间,is_me,chat_type,原文,msg_id\nA,2018-02-01,0,private,单号 Q1 报价多少？,X0\nA,2024-02-02,0,private,单号 Q2 有库存吗？,X1\nB,2024-02-14,1,private,单号 Q3 我明天发货,X2\nB,2024-02-15,1,private,单号 Q3 我改到明天发货,X3\nC,2024-02-18,1,private,单号 Q4 报价多少？,X4\nD,2024-02-20,0,private,单号 Q5 什么时候发货？,X5\nE,2024-02-21,0,private,单号 Q6 有库存吗？,X6\nF,2024-02-22,1,private,我明天发货,X7\nF,2024-02-23,0,private,请核对进展,X8\nF,2024-02-23,0,group,群聊不应混入,X9\nC,2024-02-10,1,private,单号 U1 我明天发货,X10\nC,2024-02-12,0,private,单号 U1 订单取消了,X11')])
        # Ordinary imports compute counts in the existing read, before any
        # lane is clicked. The first source is not opened until requested.
        check_lanes(counts)
        assert page.evaluate('scanCount')==0 and '2024-02-16' in page.inner_text('#deskNext')
        assert '我答应的约期' in page.inner_text('#deskNext')
        assert not page.locator('#localDesk .sheetCell').count()
        press('逐条看称呼和原句')
        single=page.locator('.circleSingle')
        single.locator('.sheetCell').first.wait_for()
        assert '样例同名' in single.inner_text() and '同名 2 份' in single.inner_text()
        assert '人物表第 3 行' in single.inner_text() and 'Q3' in single.inner_text() and 'Q2' not in single.inner_text()
        press('下一条原句')
        single.locator('.sheetCell').first.wait_for()
        assert '人物表第 2 行' in single.inner_text() and 'Q2' in single.inner_text() and 'Q3' not in single.inner_text()
        press('上一条原句')
        single.locator('.sheetCell').first.wait_for()
        press('收起本条原句')
        assert not single.locator('.sheetCell').count() and '样例同名' not in single.text_content()
        press('回到列表')
        assert page.locator('.circleBrief .circlePerson').count()==3
        assert '样例同名' not in page.locator('.circleBrief').text_content()
        page.click('#toolClose')
        assert page.evaluate('scanCount')==0
        press('先看近期跟进')
        page.locator('.circleBrief').wait_for()
        assert '待核约期 2024-02-16' in page.locator('.circleBrief .circlePerson').first.inner_text()
        assert page.evaluate('scanCount')==0
        page.click('#toolClose')
        press('查看核对结果')
        press('抽查本批查询')
        page.locator('.deskChecks>div').last.wait_for()
        assert page.evaluate('scanCount')==1
        page.click('#toolClose')
        check_lanes(counts)
        press('先看近期跟进')
        short=page.locator('.circleBrief')
        short.wait_for()
        assert page.evaluate('scanCount')==1
        assert '我这边 · 4' in short.inner_text() and '等对方 · 1' in short.inner_text()
        # The first action must fit the initial 375px layout without scrolling.
        first_action=short.get_by_role('button',name='核对第 4 行及后续',exact=True)
        assert first_action.evaluate('e=>e.getBoundingClientRect().bottom<=e.closest("dialog").getBoundingClientRect().bottom')
        assert short.locator('.circlePerson').count()==3
        assert '待核约期 2024-02-16' in short.locator('.circlePerson').first.inner_text()
        assert '第 2 行及后续' not in short.inner_text()
        assert not any(x in short.inner_text() for x in ('样例同名','Q2','有库存吗','我明天发货','请核对进展'))
        assert page.evaluate('tool.scrollWidth<=tool.clientWidth')
        press('显示本页称呼')
        short.get_by_text('样例同名 · 同名 2 份',exact=True).first.wait_for()
        press('核对第 4 行及后续')
        short.get_by_text('单号 Q3 我改到明天发货',exact=True).wait_for()
        cards=short.locator('.circleSource .sourceLine')
        assert cards.count()==2 and short.locator('.sourceLine.mine').count()==2
        assert '第 4 行' in cards.first.locator('small').inner_text()
        assert '改期' in cards.last.locator('strong').inner_text()
        assert cards.last.locator('time').get_attribute('datetime')==cards.last.locator('time').inner_text()
        assert '关联原句起草提醒' in short.inner_text()
        press('核对第 3 行及后续')
        short.get_by_text('单号 Q2 有库存吗？',exact=True).wait_for()
        assert cards.count()==1 and '对方' in cards.first.locator('strong').inner_text()
        assert short.locator('.sourceLine.mine').count()==0
        assert '我改到明天发货' not in short.inner_text()
        press('留到稍后看')
        assert not cards.count()
        page.click('#toolClose')
        check_lanes({**counts,'稍后看':1})
        assert '1条' in ''.join(lane('稍后看').inner_text().split())
        lane('稍后看').click()
        short.get_by_text('刚才留下的跟进',exact=True).wait_for()
        assert not cards.count() and '样例同名' not in short.inner_text()
        assert page.evaluate('scanCount')==1
        press('稍后看 · 1')
        assert short.locator('.circlePerson').count()==1
        press('核对第 3 行及后续')
        short.get_by_text('单号 Q2 有库存吗？',exact=True).wait_for()
        press('移出稍后看')
        assert not cards.count() and '稍后看 ·' not in short.inner_text()
        assert short.locator('.circlePerson').count()==3 and page.evaluate('scanCount')==1
        press('下一页档案')
        assert short.locator('.circlePerson').count()==1 and '样例同名' not in short.inner_text()
        press('等对方 · 1')
        press('我这边 · 4')
        assert '第 2 / 2 页' in short.inner_text()
        press('显示本页称呼')
        short.get_by_text('虚拟五',exact=False).first.wait_for()
        page.click('#toolClose')
        check_lanes(counts)
        lane('无单号').click()
        short.get_by_text('我的承诺 · 发货',exact=True).wait_for()
        assert '我明天发货' not in short.inner_text() and page.evaluate('scanCount')==1
        page.click('#toolClose')
        lane('等对方').click()
        short.get_by_text('我问过的 · 报价',exact=False).first.wait_for()
        assert short.locator('.circlePerson').count()==1 and not short.locator('.sheetCell').count()
        assert '虚拟三' not in short.inner_text() and '报价多少' not in short.inner_text()
        assert page.evaluate('scanCount')==1
        page.click('#toolClose')
        lane('我这边').click()
        short.get_by_text('第 2 / 2 页',exact=True).wait_for()
        assert '虚拟五' not in short.inner_text() and not short.locator('.sheetCell').count()
        assert page.evaluate('scanCount')==1
        page.click('#toolClose')
        press('先看近期跟进')
        short.get_by_text('第 2 / 2 页',exact=True).wait_for()
        assert '虚拟五' not in short.inner_text() and not short.locator('.sheetCell').count()
        assert page.evaluate('scanCount')==1
        press('查看完整跟进名单')
        press('查看近期跟进')
        assert short.locator('.circlePerson').count()==1 and '第 2 / 2 页' in short.inner_text()
        press('回顾档案 5')
        press('返回上次查询')
        short.get_by_text('第 2 / 2 页',exact=True).wait_for()
        press('等对方 · 1')
        assert '我问过的 · 报价' in short.inner_text()
        press('无单号 · 1')
        press('核对第 9 行及后续')
        short.get_by_text('我明天发货',exact=True).wait_for()
        assert '关联原句起草提醒' not in short.inner_text()
        press('查看前后往来')
        press('下次 2024-02-23')
        page.get_by_text('请核对进展',exact=True).wait_for()
        assert '群聊不应混入' not in page.inner_text('#toolBody')
        press('返回上次查询')
        press('返回上次查询')
        assert '对方的' not in short.locator('.circlePerson').inner_text()
        assert '我的承诺 · 发货' in short.inner_text() and '我明天发货' not in short.inner_text()
        press('查看完整跟进名单')
        press('查看近期跟进')
        short.get_by_text('我的承诺 · 发货',exact=True).wait_for()
        page.click('#toolClose')
        press('先看近期跟进')
        short.get_by_text('我的承诺 · 发货',exact=True).wait_for()
        assert not short.locator('.sheetCell').count()
        press('从头查看')
        assert '第 1 / 2 页' in short.inner_text() and page.evaluate('scanCount')==1
        press('下一页档案')
        page.click('#toolClose')
        page.evaluate("window.actualDay=csvCircleToday;csvCircleToday=()=> '2030-03-05'")
        press('先看近期跟进')
        short.get_by_text('第 1 / 2 页',exact=True).wait_for()
        assert page.evaluate('scanCount')==2
        page.click('#toolClose')
        page.evaluate('''() => {
          csvCircleToday=()=> '2030-03-06';
          csvCircleScan=async (...args)=>{
           window.scanCount++;
           const data=await window.captureScan(...args);
           csvCircleToday=()=> '2030-03-07';
           return data;
          };
        }''')
        press('先看近期跟进')
        page.get_by_text('日期或本批文件已变化。请关闭后重新打开近期跟进。',exact=True).wait_for()
        assert page.evaluate('!deskCircles.has(sheetDesk) && scanCount===3')
        assert not short.count()
        page.click('#toolClose')
        check_lanes()
        press('先看近期跟进')
        short.get_by_text('第 1 / 2 页',exact=True).wait_for()
        assert page.evaluate('scanCount')==4
        page.click('#toolClose')
        page.evaluate('''() => {
          const f=sheetDesk.files.get('人物').file;
          f.slice=()=>{throw Error('synthetic only')};
        }''')
        for attempt in range(2):
            press('先看近期跟进')
            page.get_by_text('无法重新核对这批文件。请断开后重新连接同批四表。',exact=True).wait_for()
            assert page.evaluate('!deskCircles.has(sheetDesk) && scanCount===4')
            assert not short.count()
            page.click('#toolClose')
            assert not lanes.locator('button b').count() and not lane('稍后看').count()
        page.evaluate("delete sheetDesk.files.get('人物').file.slice")
        page.evaluate('() => {csvCircleToday=actualDay;csvCircleScan=captureScan;}')
        page.locator('.deskTabs button').nth(2).click()
        page.locator('.deskGrid button').filter(has_text='承诺复查').click()
        press('查看第 12 行及后续')
        page.get_by_text('同单取消线索 · 需核实范围与先后',exact=True).wait_for()
        assert '单号 U1 订单取消了' in page.inner_text('#toolBody')
        assert '关联原句起草提醒' not in page.inner_text('#toolBody')
        page.click('#toolClose')
        press('对齐列名')
        page.locator('#tool .quickPause').click()
        assert page.evaluate('!sheetDesk') and not page.inner_text('#localDesk')
        assert not lanes.count()
        assert not errors and not requests,(errors,requests)
        browser.close()
        print('PASS local Chromium search, draft, session mapping, scoped source, restore and disconnect')
