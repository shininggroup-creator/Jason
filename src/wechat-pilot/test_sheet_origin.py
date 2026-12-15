"""Run the production CSV panel, agenda and submit logic with invented data."""
from pathlib import Path
import runpy

env=runpy.run_path(str(Path(__file__).with_name('test_sheet_panel.py')))
html=env['html']
def part(start,end):
    a=html.index(start)
    return html[a:html.index(end,a)]
adapter=env['adapter'].split('async function setup()')[0]
adapter=adapter.replace('function clearLink(){draftLink=null}',part('function clearLink(){','function editLink('))
checks=r"""
const assert=require('node:assert/strict');
if(!globalThis.crypto)globalThis.crypto=require('node:crypto').webcrypto;
const file=(s,k='证据')=>Object.assign(new Blob([s]),{name:localSheetNames[k]});
const head='conv_id,person_id,时间,is_me,chat_type,原文,msg_id';
const records=[
 head,
 'EXAMPLE-C1,EXAMPLE-P1,2025-03-01,0,private,"普通\n信息",M0',
 'EXAMPLE-C1,EXAMPLE-P1,2025-03-02 09:00:00,0,private,单号 X1 有库存吗？,EXAMPLE-M1',
 'EXAMPLE-C1,EXAMPLE-P1,2025-03-03,1,private,单号 X1 我查一下,M2',
 'EXAMPLE-C2,EXAMPLE-P2,2025-03-04,1,private,单号 Y1 我明天发货,M3',
 'EXAMPLE-C2,EXAMPLE-P2,2025-03-05,1,private,单号 Y1 我改到后天发货,M4',
 'EXAMPLE-C3,EXAMPLE-P3,2025-03-06,1,private,单号 Z1 运费多少？,M5',
 'EXAMPLE-C3,EXAMPLE-P3,2025-03-07,0,private,单号 Z1 运费 AUD 2,M6',
 'EXAMPLE-C4,EXAMPLE-P4,2025-03-08,1,private,单号 K8 我明天发货,M7',
 'EXAMPLE-C4,EXAMPLE-P4,2025-03-09,1,private,单号 K8 我取消了发货,M8'
];
const body=records.join('\r\n'),source=file(body),yes=()=>true,nop=()=>{};
async function run(){
 const t=await csvInspect(source),data=await csvReviewScan(t,null,yes,nop,null,true);
 const question=data.rows.find(x=>x.line===4);
 assert.equal(csvReminderPlan(question,true).title,'核对待回复问题');
 const [hit]=await csvReviewSources(t,null,[question],yes,nop,true);
 const {link}=await csvReminderSource(t,null,hit,yes,nop);
 assert.equal(csvReminderRef(link).line,4);
 assert(!/EXAMPLE|X1|2025-|库存|原文/.test(link));
 const load=async(content,ref=link)=>csvReminderSource(await csvInspect(file(content)),null,ref,yes,nop);
 assert.deepEqual((await load(body)).hit,hit);
 assert.equal((await load(body.replaceAll('\r\n','\n'))).hit.value,hit.value);
 assert.equal(await csvReminderSource(t,null,link,()=>false,nop),null);
 await assert.rejects(csvReminderSource(t,[[0,'EXAMPLE-C2']],link,yes,nop),SheetFault);
 await assert.rejects(csvReminderSource(t,null,{...hit,keys:{...hit.keys,人物编号:'UNKNOWN-P'}},yes,nop),SheetFault);
 for(const bad of ['','csv1:4:not-a-checksum','old/2',link+'a',link.replace(':4:',':0:'),null,{}]){
  assert.equal(csvReminderRef(bad),null);
 }
 for(const [a,b] of [['库存','现货'],['09:00:00','10:00:00'],['EXAMPLE-P1','EXAMPLE-P9'],['EXAMPLE-M1','EXAMPLE-M9'],
  ['EXAMPLE-C1','EXAMPLE-C9'],['原文','文本'],[',0,private,单号 X1',',1,private,单号 X1'],[',0,private,单号 X1',',0,group,单号 X1'],
  ['单号 X1 有库存吗？','验证码'],['普通\n信息','普通信息']]){
  await assert.rejects(load(body.replaceAll(a,b)),SheetFault);
 }
 await assert.rejects(load(head+'\n'),SheetFault);
 await assert.rejects(load(body,link.replace(':4:',':6:')),SheetFault);
 const shifted=[head,...records.slice(2)].join('\n');
 await assert.rejects(load(shifted),SheetFault);
 const moved=await load(shifted,{...hit,line:2});
 assert.notEqual(moved.link,link);assert.equal(csvReminderRef(moved.link).anchor,csvReminderRef(link).anchor);
 assert(csvPendingReminder([{link,done:false}],moved.link));
 assert(!csvPendingReminder([{link,done:true}],moved.link));
 const duplicateText=await load(body.replace('EXAMPLE-M1','EXAMPLE-M9'),hit);
 assert(!csvPendingReminder([{link}],duplicateText.link));
 const standalone=[head,'EXAMPLE-C1,EXAMPLE-P1,2025-03-02 09:00:00,0,private,单号 X1 有库存吗？,'].join('\n');
 const noId=await load(standalone,{...hit,line:2});
 assert.equal((await load(standalone,noId.link)).hit.line,2);
 const promises=await csvScanPledges(t,null,yes,nop);
 assert.equal(csvReminderPlan(promises.rows.find(x=>x.line===6),false).date,'2025-03-07');
 assert(!csvReminderPlan(promises.rows.find(x=>x.line===10),false));
 assert(!csvReminderPlan(data.rows.find(x=>x.line===8),true));
 const seen=await csvReminderHistory(t,hit,yes,nop,question);
 assert.equal(seen.count,1);assert.equal(seen.link,link);assert.equal(seen.note,'仅简短回应');
 assert(!/EXAMPLE|库存|X1|2025/.test(JSON.stringify(seen)));
 assert.equal(await csvReminderHistory(t,hit,()=>false,nop,question),null);
 const before=t.file;
 // A new reply in the same file after the original line was inspected.
 t.file=file(body+'\nEXAMPLE-C1,EXAMPLE-P1,2025-03-12,1,private,单号 X1 有库存,M9');
 await assert.rejects(csvReminderHistory(t,hit,yes,nop,question),SheetFault);
 const reply=await csvReminderHistory(t,hit,yes,nop,null,link);
 assert.equal(reply.count,2);assert.equal(reply.note,'各项有同题表述');
 t.file=file(body.replace('我查一下','稍等'));
 await assert.rejects(csvReminderHistory(t,hit,yes,nop,question),SheetFault);
 t.file=file(body+'\nEXAMPLE-C1,EXAMPLE-P9,2025-03-12,1,private,单号 X1 有库存,M9');
 assert.equal((await csvReminderHistory(t,hit,yes,nop,question)).link,link);
 t.file=before;
 const pledge=promises.rows.find(x=>x.line===6);
 const [pending]=await csvReviewSources(t,null,[pledge],yes,nop,false);
 const changed=await csvReminderHistory(t,pending,yes,nop,pledge);
 assert(changed.note.includes('改期')&&changed.note.includes('2025-03-07'));
 await assert.rejects(csvReminderHistory(t,pending,yes,nop,null,link),SheetFault);
 for(const [phrase,reason] of [['我取消了发货','取消'],['我已发货','已做表述'],['我改到明天发货','2025-03-13']]){
  t.file=file(body+'\nEXAMPLE-C2,EXAMPLE-P2,2025-03-12,1,private,单号 Y1 '+phrase+',M9');
  await assert.rejects(csvReminderHistory(t,pending,yes,nop,pledge),SheetFault);
  const current=await csvReminderHistory(t,pending,yes,nop,null,changed.link);
  assert(current.note.includes(reason));assert(!current.note.includes('2025-03-07'));
 }
 t.file=before;
 await ui(link);
}
"""
agenda=part('let lastDue=',"const healthMarker=")
ui=r"""
let sheetDesk=null,reminders=[],writes=0,failSave=false,saved='',serial=0;
const newId=()=>String(++serial);
const byRow=new Map();
function render(){}
async function write(key,next){
 assert.equal(key,'agenda');writes++;
 if(failSave)return false;
 saved=JSON.stringify(next);return true;
}
$('#schedule').reset=()=>{$('#task').value=$('#when').value=''};
const submit=()=>$('#schedule').onsubmit({preventDefault(){}});
const has=str=>all(content).some(x=>String(x.textContent).includes(str));
const planner=str=>all($('#agenda')).find(x=>x.textContent===str);
async function open(kind='questions',line=4){
 localTablesGuide(kind);
 const f=findEl('input');f.files=[source];await f.onchange();
 await click('查看第 '+line+' 行及后续');
}
async function ui(link){
 await open();
 $('#task').value='已有计划';await click('关联原句起草提醒');
 assert(tool.open&&!draftLink&&has('已保留旧草稿'));
 $('#task').value='';await click('关联原句起草提醒');
 assert(!tool.open&&draftLink===link&&$('#planner').open&&!writes);
 assert.equal($('#task').value,'核对待回复问题');assert.equal($('#when').value,'');
 await submit();assert(!writes);
 $('#when').value='2030-02-11T10:45';$('#task').value='验证码';
 await submit();assert(!writes&&draftLink===link);
 $('#task').value='检查进度';failSave=true;await submit();assert(!saved&&draftLink===link&&!reminders.length);
 failSave=false;await submit();assert(!draftLink&&reminders.length===1);
 assert(!/EXAMPLE|2025-|库存|X1|原文|private|\\.csv|普通/.test(saved));
 assert.equal(JSON.parse(saved)[0].task,'检查进度');
 reminders=JSON.parse(saved);reminders[0].time=1000;showAgenda();
 const due=all($('#due')).find(x=>x.tag==='button');
 assert.equal($('#deskDue').textContent,'已到期 1 项');
 assert.equal(due.textContent,'检查进度 · 核对第 4 行');
 due.onclick();assert(tool.open&&findEl('input')&&!reminders[0].done);
 window.dispatchEvent(new Event('secretarypause'));
 assert(planner('核对来源 · 第 4 行'));planner('核对来源 · 第 4 行').onclick();
 const picker=findEl('input');assert(!picker.multiple);
 picker.files=[file('月份,数量\n2025-01,5','月度')];await picker.onchange();
 assert(has('请只选择原批次证据表'));
 picker.files=[file(body.replace('库存','现货'))];await picker.onchange();
 assert(has('无法核对这条来源')&&!has('现货')&&!findEl('button','显示核对过的原句'));
 picker.files=[source];await picker.onchange();assert(has('已核对第 4 行')&&!has('有库存吗'));
 await click('核对后续变化');assert(has('同单后续 1 条 · 仅简短回应')&&!has('单号 X1'));
 await click('显示核对过的原句');assert(has('单号 X1 有库存吗？'));
 await click('收起核对过的原句');assert(!has('有库存吗'));
 await click('复查这段往来');assert(has('联系前回顾 · 可查 3 行'));
 await click('返回上次查询');assert(has('已核对第 4 行')&&!has('有库存吗'));
 await click('回到提醒列表');assert(!tool.open);
 await open();await click('关联原句起草提醒');assert(has('未完成提醒')&&!draftLink);
 await click('查看已有提醒');assert(!tool.open);
 draftLink=link;$('#task').value='另一个标题';$('#when').value='2030-03-15T10:45';
 await submit();assert.equal(reminders.length,1);assert(statusLine.textContent.includes('未重复创建'));
 await change(reminders[0],true);await submit();assert.equal(reminders.length,2);
 const old=reminders.find(r=>r.done);
 await change(old,false);assert(statusLine.textContent.includes('未重复恢复')&&old.done);
 localTablesGuide('circle');
 const roster=findEl('input');roster.files=[source];await roster.onchange();
 await click('有改期或取消');
 await click('核对第 10 行及后续');assert(!findEl('button','关联原句起草提醒'));
 await click('核对第 6 行及后续');assert(has('表内约期 2025-03-07'));
 await click('关联原句起草提醒');assert(!tool.open&&draftLink&&!$('#when').value);
 assert.equal($('#task').value,'核对我的承诺');
 clearLink();$('#schedule').reset();
 await open('promises',6);assert(has('表内约期 2025-03-07'));
 await click('关联原句起草提醒');assert.equal($('#task').value,'核对我的承诺');assert(draftLink&&draftLink!==link);
 all($('#linked')).find(e=>e.textContent==='解除关联').onclick();assert(!draftLink);
 $('#schedule').reset();
 await open('questions',8);assert(!findEl('button','关联原句起草提醒'));
 window.dispatchEvent(new Event('secretarypause'));
 await open('promises',10);assert(!findEl('button','关联原句起草提醒'));
 window.dispatchEvent(new Event('secretarypause'));
 await open();const pending=click('关联原句起草提醒');window.dispatchEvent(new Event('secretarypause'));await pending;
 assert(!draftLink&&!tool.open&&!$('#task').value);
 localTablesGuide('questions');await click('练习关联提醒');
 assert(!all(content).some(x=>x.type==='file'));
 await click('查看第 4 行及后续');await click('关联原句起草提醒');
 const trial=draftLink;
 assert(trial&&csvReminderRef(trial).practice);
 assert.equal($('#task').value,'练习 · 核对待回复问题');
 assert(!csvPendingReminder(reminders,trial));
 await assert.rejects(csvReminderSource(await csvInspect(source),null,trial,yes,nop),SheetFault);
 $('#when').value='2030-02-11T10:45';await submit();
 assert.equal(reminders.length,3);assert(!saved.includes('库存'));
 await planner('核对练习 · 第 4 行').onclick();
 assert(has('已核对第 4 行')&&!has('有库存吗'));
 assert(!all(content).some(x=>x.type==='file'));
 await click('显示核对过的原句');assert(has('有库存吗'));
 await click('回到提醒列表');
 await localTablesGuide('practice');await click('查看第 4 行及后续');await click('关联原句起草提醒');
 assert(!draftLink&&has('未完成提醒'));await click('查看已有提醒');
 location.protocol='https:';location.host='example.invalid';
 localTablesGuide({origin:link});assert(!findEl('input'));
 await localTablesGuide('practice');assert(!findEl('input')&&!has('查看第 4 行及后续'));
 await localTablesGuide('waiting');await click('查看第 2 行及后续');assert(!findEl('button','关联原句起草提醒'));
}
run().then(()=>console.log('PASS linked draft, consent, proof, mismatch, private source reload, save failure, recovery, restart, dedup and pause')).catch(e=>{console.error(e);process.exitCode=1});
"""
env['run_checks'](checks,adapter+agenda+ui)

if __name__=='__main__':
    import sys
    if '--scale' in sys.argv:
        import subprocess
        scale=r"""
const assert=require('node:assert/strict');
if(!globalThis.crypto)globalThis.crypto=require('node:crypto').webcrypto;
(async()=>{
 const block=new Blob(['A,P1,2025-01-09,1,private,普通内容,V1\n'.repeat(1000)]);
 const prefix=['conv_id,person_id,时间,is_me,chat_type,原文,msg_id\n',...Array(1999).fill(block),
   'A,P1,2025-01-09,1,private,普通内容,V1\n'.repeat(999)];
 const value='单号 T1 什么时候发货？';
 const make=text=>new Blob([...prefix,'B,P2,2025-02-03,0,private,'+text+',Z1']);
 let bytes=0;
 const table=blob=>csvInspect({name:localSheetNames['证据'],size:blob.size,slice(a,b){const p=blob.slice(a,b);bytes+=p.size;return p}});
 const blob=make(value),t=await table(blob),other=await table(make('单号 T1 运费多少？'));
 const hit={column:'原文',value,keys:{会话编号:'B',人物编号:'P2'},line:2000001,side:'其他',calendar:'2025-02-03'};
 const yes=()=>true,nop=()=>{},start=performance.now();
 bytes=0;
 const sealed=await csvReminderSource(t,null,hit,yes,nop);
 assert.equal(bytes,blob.size);assert(!sealed.link.includes('T1'));
 const checked=await csvReminderSource(t,null,sealed.link,yes,nop);
 assert.deepEqual(checked.hit,hit);assert.equal(bytes,2*blob.size);
 await assert.rejects(csvReminderSource(other,null,sealed.link,yes,nop),SheetFault);
 console.log('PASS bound, verified and rejected changed final row',hit.line,'in',Math.round(performance.now()-start),'ms');
 bytes=0;let live=true;
 const aborted=await csvReminderSource(t,null,sealed.link,()=>live,()=>{live=false});
 assert(aborted===null&&bytes<blob.size);console.log('PASS cancelled after',bytes,'bytes');
})().catch(e=>{console.error(e);process.exitCode=1});
"""
        subprocess.run([env['node'],'--max-old-space-size=128','-'],
                       input=env['panel']+scale,encoding='utf-8',check=True)
