"""Synthetic CSV only. Verify both directions, topic gaps, attribution and safe demo."""
from pathlib import Path
import runpy

env=runpy.run_path(str(Path(__file__).with_name('test_sheet_panel.py')))
checks=r"""
const assert=require('node:assert/strict');
const file=s=>Object.assign(new Blob([s]),{name:localSheetNames['证据']});
const head='conv_id,person_id,时间,is_me,chat_type,原文,msg_id';
const data=file([
 head,
 'C1,P1,2024-12-29,1,private,单号 T1 报价多少？什么时候发货？,M1',
 'C1,P1,2025-01-02,0,private,单号 T1 报价 AUD 40,M3',
 'C1,P1,2024-12-30,0,private,单号 T1 收到,M2',
 'C10,P1,2025-01-03,0,private,单号 T1 明天发货,M4',
 'C1,P10,2025-01-03,0,private,单号 T1 明天发货,M5',
 'C1,P1,2025-01-03,1,private,单号 T1 明天发货,M6',
 'C1,P1,2025-01-03,0,private,单号 T10 明天发货,M7',
 'C1,P1,2025-01-04,0,private,单号 T1 运费20元,M8',
 'C1,P1,2025-01-09,0,private,单号 T2 有现货吗？,M9',
 'C1,P1,2025-01-10,1,private,单号 T2 稍等,MA',
 'C1,P1,2025-01-11,1,私聊,单号 T3 运费多少？,MB',
 'C1,P1,2025-01-12,0,私聊,单号 T3 订单取消了,MC',
 'C1,P1,2025-01-13,0,私聊,单号 T3 运费20元,MD',
 'C1,P1,2025-01-14,1,私聊,单号 T4 发票开了吗？,ME',
 'C1,P1,2025-01-15,1,私聊,单号 T4 开票了吗？,MF',
 'C1,P1,2025-01-16,0,私聊,单号 T4 已开票,MG',
 'C1,P1,2025-01-17,1,私聊,样品寄出了吗？,MH',
 'C1,P1,2025-01-18,0,私聊,单号 T5 交期多久？,MI',
 'C1,P1,2025-01-19,1,group,单号 T5 明天发货,MJ',
 'C1,P1,2025-01-19,?,私聊,单号 T5 明天发货,MK',
 'C1,P1,2025-02-30,1,私聊,单号 T5 明天发货,ML',
 'C1,P1,2025-02-05,0,私聊,"多行\n文本",MM',
 'C1,P1,2025-02-18 11:30,0,私聊,单号 T6 请问价格多少？运费多少？,MN',
 'C1,P1,2025-02-18 12:00,1,私聊,单号 T6 单价80元、包邮,MO'
].join('\r\n'));
const yes=()=>true,nop=()=>{};
const scan=(t,bound=null,live=yes)=>csvReviewScan(t,bound,live,nop,null,true);
async function run(){
 for(const text of ['如果可以明天发货吗','单号 T1 或 T2 有库存吗？','订单 T1 T2 发票开了吗？',
  '单号 T1 “报价多少？”','单号 T1 转发：运费多少？','单号 T1 报价80元？','单号 T1 应该明天发货','单号 T1 还没确定哪天发货',
  '单号 T1 他说明天发货','单号 T1 发票开了吗？验证码','单号 T1 运费多少？\n单号 T2 运费多少？',
  '单号 T1 我今天发货了吗','单号 T1 订单 T2 取消了','单号 T1 订单取消了吗？','单号 T1 库存未知',
  '单号 T1 可能取消','单号 T1 报价80元，交期多久？','单号 T1 价格资料','我已发货','单号 T1 已发货？'])assert.equal(csvReplyParse(text),null,text);
 for(const [text,topic] of [['价格多少？','报价'],['何时发货？','交期'],['单号 T1 库存还有100件','库存'],
  ['单号 T1 我查一下','待核'],['单号 T1 样品已寄出','样品'],['单号 T1 运费 AUD 6.50','运费'],['单号 T1 已开票','发票'],
  ['单号 T1 订单取消了','订单'],['单号 T1 运费多少？报价多少？','运费、报价']])assert.equal(csvReplyParse(text)?.topic,topic,text);
 const t=await csvInspect(data),{rows,stats}=await scan(t);
 assert.equal(rows.length,8);assert.equal(stats.manual,2);assert.equal(stats.linked,5);
 assert.equal(stats.unknown,1);assert.equal(stats.undated,1);assert.equal(stats.groups,1);
 const row=n=>rows.find(r=>r.line===n);
 assert.deepEqual(row(2).later.map(r=>r.line),[4,3]);
 assert.equal(csvReplyState(row(2)),'部分有同题表述');assert.deepEqual(csvUnmatched(row(2)),['交期']);
 assert.equal(csvReplyState(row(10)),'仅简短回应');assert.equal(row(10).side,'其他');
 assert.equal(csvReplyState(row(12)),'有取消表述');assert.deepEqual(row(12).later.map(r=>r.line),[13]);
 assert.equal(csvReplyState(row(15)),'有再次提问');assert(!row(15).later);
 assert.equal(csvReplyState(row(16)),'各项有同题表述');assert.equal(row(16).later[0].line,17);
 assert.equal(csvReplyState(row(18)),'需手动核对');
 assert.equal(csvReplyState(row(19)),'需手动核对');
 assert.deepEqual(row(19).checkLines,[{line:21,reason:'方向待核'},{line:22,reason:'日期待核'}]);
 assert(!csvStillOpen(row(19))&&!csvReminderPlan(row(19),true));
 const simple=await csvReviewSources(t,null,[row(19)],yes,nop,true);
 assert(!csvGapReading.has(simple[0]));
 assert.equal(csvReplyState(row(25)),'各项有同题表述');
 assert.deepEqual(row(25).matched,['报价','运费']);assert.equal(row(25).later.length,1);
 assert.equal(row(25).later[0].side,'本人');
 assert(!/C1|T1|P1|M1|AUD|价格多少/.test(JSON.stringify(rows)));
 const sources=(list,scope=null,live=yes)=>csvReviewSources(t,scope,list,live,nop,true);
 const wanted=[row(2),...row(2).later],hits=await sources(wanted);
 assert.deepEqual(hits.map(x=>x.line),[2,4,3]);assert.equal(hits[2].value,'单号 T1 报价 AUD 40');
 await assert.rejects(sources([row(2),row(10)]),SheetFault);
 await assert.rejects(sources(wanted,[[0,'C10']]),SheetFault);
 assert.equal(await sources(wanted,null,()=>false),null);
 assert.equal(await scan(t,null,()=>false),null);
 assert.equal((await scan(t,[[0,'C10']])).rows.length,0);
 const trial=async records=>(await scan(await csvInspect(file([head,...records].join('\n'))))).rows;
 const ask='X,P,2025-01-01,1,private,单号 Q1 报价多少？,N1';
 const answer='X,P,2025-01-02,0,private,单号 Q1 单价 USD 20,N2';
 // Status reports change only the corresponding subject. They are not
 // payments, deliveries, proof of a reply, or whole-order cancellations.
 const shipping=ask.replace('报价多少？','什么时候发货？');
 const statusLine=phrase=>answer.replace('单价 USD 20',phrase);
 for(const [question,action,topic] of [
  ['什么时候发货？','我已发货','交期'],['哪天交货？','我已取消发货','交期'],
  ['样品寄出了吗？','我已经寄样品了','样品'],['样品寄出了吗？','已寄样品','样品'],
  ['什么时候开票？','已开发票','发票'],['报价多少？','我已经取消发报价','报价']]){
  const initial=ask.replace('报价多少？',question);
  for(const mine of [true,false]){
   const start=mine?initial:initial.replace(',1,private',',0,private');
   const end=mine?statusLine(action):statusLine(action).replace(',0,private',',1,private');
   const table=await csvInspect(file([head,end,start].join('\n')));
   const [one]=(await scan(table)).rows;
   assert(one,question);
   if(['已寄样品','已开发票'].includes(action)){
    assert.deepEqual(one.matched,[topic]);assert.equal(csvReplyState(one),'各项有同题表述');
   }else{
    assert.deepEqual(one.progress,[topic],action);
    assert.equal(csvReplyState(one),'有事项进展待核');assert(!one.matched);
   }
   assert(!one.cancel);
   assert.equal(csvReminderPlan(one,true),null);assert.equal(csvPocketSubject(one),'');
   const original=await csvReviewSources(table,null,[one,...one.later],yes,nop,true);
   assert.equal(original[1].value,'单号 Q1 '+action);
   assert(!/单号|Q1|N1|已发货/.test(JSON.stringify(one)));
  }
 }
 const double=shipping.replace('发货？','发货？运费多少？');
 for(const phrase of ['我已发货','我取消了发货','已取消发货']){
  const [both]=await trial([double,statusLine(phrase)]);
  assert.deepEqual(csvUnmatched(both),['运费']);assert(csvStillOpen(both));
  assert.equal(csvPocketSubject(both),'核对对方答复 · 运费');
  const [same]=await trial([shipping,statusLine(phrase).replace(',0,',',1,')]);
  assert(csvStillOpen(same)&&!same.later);
  const [gap]=await trial([shipping,statusLine(phrase).replace(',0,',',?,')]);
  assert(gap.reason&&!csvStillOpen(gap)&&gap.checkLines[0].line===3);
 }
 for(const other of ['我已安排发货','我已经安排发货了','我已发货吗？','我还没发货','取消发货','他说已发货',
    '我已发货但是又撤回','我已发合同','发货未取消','大概已发货','我取消了发报价','我可能已经发货了']){
  const [q]=await trial([shipping,statusLine(other)]);
  assert(!q.progress&&csvStillOpen(q),other);
 }
 for(const off of [statusLine('我已发货').replace('X,P','X,P2'),statusLine('我已发货').replace('Q1','Q2'),
    statusLine('我已发货').replace('private','group'),statusLine('我已发货').replace('01-02','01-01').replace('2025','2024')]){
  const [q]=await trial([shipping,off]);
  assert(!q.later&&csvStillOpen(q));
 }
 const promised=statusLine('我明天发货');
 const shipped=statusLine('我已发货').replace('01-02','01-03').replace('N2','N3');
 const [shippingOnly]=await trial([double,promised,shipped]);
 assert.equal(csvPocketSubject(shippingOnly),'核对对方答复 · 运费');
 const [otherPromise]=await trial([double.replace('运费','报价'),statusLine('我明天发报价'),shipped]);
 assert.equal(csvPocketSubject(otherPromise),'');
 const [laterAsk,earlierAsk]=await trial([shipping,statusLine('我已发货'),shipping.replace('01-01','01-03').replace('N1','N3')]);
 assert(csvStillOpen(laterAsk)&&!csvStillOpen(earlierAsk));
 const [whole]=await trial([double,statusLine('我已发货'),statusLine('订单取消了').replace('01-02','01-03').replace('N2','N3')]);
 assert(whole.cancel&&!csvStillOpen(whole));
 const early=shipping.replace('什么时候发货？','我明天发货');
 for(const label of ['已发货','已经发货了','已取消发货','已经取消发货']){
  const statement=statusLine(label).replace(',0,',',1,');
  const tab=await csvInspect(file([head,early,statement].join('\n')));
  const [task]=(await csvScanPledges(tab,null,yes,nop)).rows;
  assert.equal(csvReminderPlan(task,false),null,label);
  assert.equal(task.later[0].kind,label.includes('取消')?'取消':'已做表述');
  assert.equal(csvPocketSubject(task),'');
  const alt=await csvInspect(file([head,early,statusLine(label)].join('\n')));
  assert(csvReminderPlan((await csvScanPledges(alt,null,yes,nop)).rows[0],false));
 }
 for(const changed of [answer.replace('N2','N1'),answer.replace('01-02','01-01'),answer.replace('01-02','01-02T10:30:00Z')]){
  const [r]=await trial([ask,changed]);assert(r.reason&&!r.later);
 }
 for(const changed of [ask.replace('private',''),ask.replace(',P,',',unknown,')]){
  const [r]=await trial([changed,answer]);assert(r.reason&&!r.later);
 }
 const many=await trial([ask,ask.replace('01-01','01-02').replace('报价','运费').replace('N1','N2'),
   'X,P,2025-01-03,0,private,单号 Q1 好的,N3']);
 assert(many.every(r=>!r.later));
 const repeat=await trial([ask.replace('报价多少？','报价多少？运费多少？'),ask.replace('01-01','01-02').replace('N1','N2'),
   'X,P,2025-01-03,0,private,单号 Q1 单价90元,N3']);
 assert.equal(repeat.length,2);assert.equal(csvReplyState(repeat[1]),'有再次提问');
 assert.deepEqual(csvUnmatched(repeat[1]),['运费']);assert(csvStillOpen(repeat[1])&&!csvStillOpen(repeat[0]));
 const stop=await trial([ask,ask.replace('01-01','01-02').replace('N1','N2').replace(',1,',',0,'),
   'X,P,2025-01-03,0,private,单号 Q1 这单取消了,N3']);
 assert(stop.every(r=>!csvStillOpen(r)&&csvReplyState(r)==='有取消表述'));
 for(const bad of ['方向,时间,摘要','方向,原文','原文,时间','原文,正文,时间,方向'])
  await assert.rejects(scan(await csvInspect(file(bad+'\n'))),SheetFault);
 // A nearby media token is a cue for manual review only. Reversed file
 // order, same-day ambiguity and an intervening group must not invent a reply.
 const msg='X,P,2025-01-02,0,private,[语音消息],V1';
 const mediaTable=async rowList=>csvInspect(file([head,...rowList].join('\r\n')));
 // Missing direction or date creates a review clue, never an automatic answer.
 const uncertain=answer.replace(',0,',',?,');
 const undecided=answer.replace('2025-01-02','');
 const scope2=[[0,'X'],[1,'P']];
 for(const record of [uncertain,undecided,uncertain.replace('2025-01-02','not-a-date'),
    uncertain.replace('单价 USD 20','这单取消了'),undecided.replace('单价 USD 20','好的')]){
  const tab=await mediaTable([record,ask]),[pending]=(await scan(tab)).rows;
  assert(!pending.later&&!csvStillOpen(pending)&&pending.checkLines[0].line===2);
  assert(!JSON.stringify(pending).includes('Q1'));
  const recap=await csvContactScan(tab,scope2,yes,nop);
  assert.equal(recap.focus.theirs,0);assert.equal(recap.asks.stats.manual,1);
  const circle=await csvCircleScan(tab,null,yes,nop,'2025-01-06');
  assert.equal(circle.entries[0].theyPending,0);
  const hit=await csvCircleRead(tab,circle,circle.entries[0],'手动核实',yes,nop,true);
  assert.equal(csvGapReading.get(hit.hits[0])[0].line,2);
  assert(!JSON.stringify(hit).includes('USD'));
 }
 for(const off of [uncertain.replace('X,P','Y,P'),uncertain.replace('X,P','X,F'),
   uncertain.replace('private','group'),uncertain.replace('private',''),uncertain.replace('Q1','Q11'),
   uncertain.replace('单价 USD 20','包邮'),uncertain.replace('单价 USD 20','验证码'),
   uncertain.replace('2025-01-02','2024-12-31'),undecided.replace(',0,',',1,'),
   undecided.replace('X,P,,','X,P,2024-12,')]){
  const [r]=await trial([ask,off]);assert(csvStillOpen(r)&&!r.checkLines,off);
 }
 const timedAsk=ask.replace('01-01','01-01 08:45:00');
 for(const time of ['08:44:59','08:45','08:45:00','08:45:01']){
  const [r]=await trial([uncertain.replace('01-02','01-01 '+time),timedAsk]);
  assert.equal(csvStillOpen(r),time==='08:44:59',time);
 }
 const [noDay]=await trial([ask,undecided,undecided.replace('X,P,,','X,P,2024-01,')]);
 assert.equal(noDay.checkLines[0].line,3);
 const [solved]=await trial([ask,uncertain,answer]);
 assert.equal(csvReplyState(solved),'各项有同题表述');assert(!solved.checkLines);
 const changedFile=await mediaTable([ask,uncertain]),[held]=(await scan(changedFile)).rows;
 const stale=await mediaTable([ask,uncertain.replace('USD','AUD')]);
 const oldFile=changedFile.file;
 changedFile.file=stale.file;
 await assert.rejects(csvReviewSources(changedFile,null,[held],yes,nop,true,true),SheetFault);
 changedFile.file=oldFile;
 for(const side of ['0','1']){
  const pledge='X,P,2025-01-01,'+side+',private,单号 Z1 我明天发货,Z1';
  for(const line of ['X,P,2025-01-03,?,private,单号 Z1 我已发货,Z2',
    'X,P,,'+side+',private,单号 Z1 我改到后天发货,Z2',
    'X,P,2025-01-03,?,private,单号 Z1 订单取消了,Z2']){
   const tab=await mediaTable([pledge,line]);
   const [r]=(await csvScanPledges(tab,null,yes,nop)).rows;
   assert(!csvReminderPlan(r,false)&&r.checkLines[0].line===3,line);
   assert.equal(csvCircleDue(r,'2025-01-05'),'');
   assert.equal(csvPocketSubject(r),'');
   const hits=await csvReviewSources(tab,null,[r],yes,nop,false,true);
   assert.equal(csvGapReading.get(hits[0])[0].value,line.split(',')[5]);
  }
 }
 const mediaInput=await mediaTable([msg,ask]);
 const check=await scan(mediaInput),candidate=check.rows[0];
 assert.deepEqual(candidate.mediaHint,{line:2,date:'2025-01-02',kind:'语音'});
 assert.equal(check.stats.media,1);assert.equal(check.stats.manual,1);assert.equal(check.stats.linked,0);
 assert.equal(csvReplyState(candidate),'需手动核对');
 assert(!csvStillOpen(candidate)&&!csvReminderPlan(candidate,true)&&!candidate.later);
 assert(!/Q1|N1|V1|报价多少|语音消息/.test(JSON.stringify(check)));
 const scope=[[0,'X'],[1,'P']];
 const contact=await csvContactScan(mediaInput,scope,yes,nop);
 assert.equal(contact.focus.theirs,0);assert.equal(contact.asks.stats.media,1);
 const list=await csvCircleScan(mediaInput,null,yes,nop,'2025-01-04');
 assert.equal(list.entries[0].theyPending,0);assert.equal(list.entries[0].manual,1);
 assert.equal(csvCircleList(list,30,'手动核实').list.length,1);
 assert.equal(csvCircleList(list,30,'等对方确认').list.length,0);
 const readback=tab=>csvReviewSources(tab,null,[candidate],yes,nop,true);
 assert.equal((await readback(mediaInput))[0].line,3);
 await assert.rejects(readback(await mediaTable([msg,ask.replace('X,P','Y,P')])),SheetFault);
 await assert.rejects(readback(await mediaTable([msg,ask.replace('Q1','Q9')])),SheetFault);
 const flip=await trial([ask.replace(',1,',',0,'),msg.replace(',0,',',1,').replace('语音消息','图片')]);
 assert.equal(flip[0].mediaHint.kind,'图片');assert(!csvStillOpen(flip[0]));
 const noCode=await trial([ask.replace('单号 Q1 ',''),msg]);
 assert.equal(noCode[0].mediaHint.line,3);
 const precise=ask.replace('01-01','01-01 09:31:00');
 const sample=stamp=>msg.replace('01-02',stamp);
 for(const off of [msg.replace('X,P','Y,P'),msg.replace('X,P','X,F'),msg.replace('private','group'),
  msg.replace('private',''),msg.replace(',0,',',1,'),msg.replace(',0,',',?,'),
  msg.replace('[语音消息]','[语音消息] 有说明'),sample('01-03'),sample('01-01 09:30:59')]){
   const [unrelated]=await trial([off,precise]);
   assert(!unrelated.mediaHint&&csvStillOpen(unrelated),off);
 }
 for(const edge of [sample('01-01'),sample('01-01 09:31:00'),sample('01-01 09:31'),sample('01-01 11:04+10:00')]){
  const [unclear]=await trial([precise,edge]);
  assert(unclear.mediaHint.unclear&&!csvStillOpen(unclear));
 }
 const [timed]=await trial([sample('01-01 09:31:01'),precise,sample('01-01 09:30:59')]);
 assert(!timed.mediaHint.unclear&&timed.mediaHint.line===2);
 const [answered]=await trial([ask,msg,answer.replace('01-02','01-03')]);
 assert.equal(csvReplyState(answered),'各项有同题表述');assert(!answered.mediaHint);
 const [cancelled]=await trial([ask,msg,answer.replace('单价 USD 20','订单取消了')]);
 assert(cancelled.cancel&&!cancelled.mediaHint);
 const [leapMedia]=await trial([ask.replace('2025-01-01','2024-02-29'),msg.replace('2025-01-02','2024-03-01')]);
 assert.equal(leapMedia.mediaHint.date,'2024-03-01');
 // Simulate a previously linked reminder and a newly arrived, incomplete
 // response. The reminder stays intact but cannot be sent to pocket review.
 if(!globalThis.crypto)globalThis.crypto=require('node:crypto').webcrypto;
 const pendingTable=await mediaTable([ask]);
 const profile=await csvInspect(Object.assign(new Blob(['conv_id,person_id,称呼\nX,P,演示档案']),{name:localSheetNames.人物}));
 const month=await csvInspect(Object.assign(new Blob(['月份,数量\n2025-01,1']),{name:localSheetNames.月度}));
 const group=await csvInspect(Object.assign(new Blob(['conv_id,群名\nG,演示群']),{name:localSheetNames.群分类}));
 await joinLocalSheets(new Map([pendingTable,profile,month,group].map(v=>[v.name,v])),yes,nop);
 const [previous]=(await scan(pendingTable)).rows;
 const [original]=await csvReviewSources(pendingTable,null,[previous],yes,nop,true);
 const proof=await csvReminderHistory(pendingTable,original,yes,nop,previous);
 const reminders=[{link:proof.link,time:Date.UTC(2025,0,2,10,20)}];
 const serial=JSON.stringify(reminders);
 const visible=await csvBatchVerify(pendingTable,reminders,yes,nop);
 const handoff=()=>csvPocketCheck(pendingTable,visible,reminders,yes,nop);
 assert((await handoff())[0].title);
 pendingTable.file=file([head,ask,uncertain].join('\r\n'));
 await assert.rejects(csvReminderHistory(pendingTable,original,yes,nop,previous),SheetFault);
 const note=await csvReminderHistory(pendingTable,original,yes,nop,null,proof.link);
 assert.equal(note.note,'需手动核对 · 同单记录方向待核');
 assert(!JSON.stringify(note).includes('USD'));
 assert(!((await handoff())[0].title));assert.equal(JSON.stringify(reminders),serial);
 const exact=await mediaTable([ask,msg]);
 const tiedProfiles=await csvInspect(Object.assign(new Blob(['conv_id,person_id,称呼\nX,P,重复名\nX,P,重复名']),{name:localSheetNames.人物}));
 const m=await csvInspect(Object.assign(new Blob(['月份,数量\n2025-01,2']),{name:localSheetNames.月度}));
 const g=await csvInspect(Object.assign(new Blob(['conv_id,群名\nX,群']),{name:localSheetNames.群分类}));
 await joinLocalSheets(new Map([exact,tiedProfiles,m,g].map(v=>[v.name,v])),yes,nop);
 const [ambiguous]=(await scan(exact)).rows;
 assert(!ambiguous.mediaHint&&!csvStillOpen(ambiguous)&&ambiguous.reason.includes('档案编号'));

 await ui();
}
"""
adapter=env['adapter'].split('async function setup()')[0]+r"""
async function ui(){
 localTablesGuide();
 const input=findEl('input');input.files=[data];await input.onchange();
 const field=all(content).find(e=>e.type==='search');
 const menus=()=>all(content).filter(e=>e.tag==='select');
 const has=s=>all(content).some(e=>e.textContent.includes(s));
 const filter=(index,val)=>{const el=menus()[index];el.value=val;el.onchange()};
 field.value='运费';await click('等谁回复');assert(has('先清空关键词'));
 field.value='';await click('等谁回复');
 assert(has('提问候选 8 条')&&has('关联档案 · 人物')&&findEl('canvas')&&!has('报价 AUD 40'));
 await click('日期或方向待核 · 1');
 assert(has('当前 1 条')&&has('待核位置 · 证据表第 21、22 行'));
 await click('查看第 19 行及后续');assert(has('查看待核原句')&&!has('单号 T5 明天发货'));
 await click('查看待核原句');assert(has('单号 T5 明天发货')&&has('证据表第 21 行 · 方向待核')&&has('证据表第 22 行 · 日期待核'));
 await click('收起待核原句');assert(!has('单号 T5 明天发货'));
 await click('我可能要回的 · 1');assert(has('当前 1 条')&&has('较早的问题在前'));
 assert.equal(all(content).filter(e=>e.tag==='button'&&e.textContent.startsWith('查看第 '))[0].textContent,'查看第 10 行及后续');
 await click('等对方确认的 · 1');assert(has('当前 1 条')&&has('还需核实 · 交期'));
 await click('部分有同题表述 1');assert(has('当前 1 条')&&has('还需核实 · 交期'));
 filter(2,'对方问的');assert(has('当前 0 条'));
 filter(2,'我问的');filter(3,'全部候选');
 const date=all(content).find(e=>e.type==='date');date.value='2024-12-31';date.onchange();assert(has('当前 1 条'));
 await click('查看第 2 行及后续');assert(has('报价 AUD 40')&&has('单号 T1 收到')&&!has('明天发货'));
 const first=all(content).find(e=>e.tag==='details'&&e.ontoggle);first.open=true;first.ontoggle();
 await click('回顾这段往来');await click('返回上次查询');
 assert(has('当前 1 条')&&menus()[2].value==='我问的'&&all(content).find(e=>e.type==='date').value==='2024-12-31');
 await click('仅简短回应 1');assert(has('还需核实 · 库存'));await click('查看第 10 行及后续');assert(has('单号 T2 稍等'));
 await click('收起原句');assert(!has('单号 T2 稍等'));
 const pending=click('查看第 10 行及后续');await click('停止并清空');await pending;
 assert(!has('单号 T2 稍等')&&!has('提问候选'));
 input.files=[file('时间,方向,原文\n'+'2024-01-01,本人,有库存吗？\n'.repeat(13))];
 await input.onchange();await click('等谁回复');assert(has('第 1 / 2 页'));
 await click('下页提问');assert(has('第 2 / 2 页'));await click('上页提问');
 await click('查看第 2 行及后续');
 const item=all(content).find(e=>e.tag==='details'&&e.ontoggle);item.open=true;item.ontoggle();
 await click('起草跟进提醒');assert(!tool.open&&$('#task').value==='核对后续进展'&&!$('#when').value);
 localTablesGuide('questions');
 const picker=findEl('input');picker.files=[data];await picker.onchange();
 assert(has('提问候选 8 条'));
 window.dispatchEvent(new Event('secretarypause'));
 localTablesGuide('questions');
 const mediaPick=findEl('input');
 mediaPick.files=[file(head+'\nX,P,2025-01-01,1,private,单号 Q1 报价多少？,N1\nX,P,2025-01-02,0,private,[语音消息],V1')];
 await mediaPick.onchange();
 assert(has('媒体待核 · 1')&&has('等对方确认的 · 0'));
 await click('媒体待核 · 1');
 assert(has('语音 · 证据表第 3 行')&&!has('报价多少'));
 await click('查看第 2 行及后续');
 assert(has('第 3 行有语音占位')&&has('报价多少')&&!has('可选关联原句'));
 window.dispatchEvent(new Event('secretarypause'));
 localTablesGuide('promises');
 const another=findEl('input');another.files=[file('日期,方向,原文\n2024-01-01,本人,我明天发货')];await another.onchange();
 assert(has('承诺候选 1 条'));
 window.dispatchEvent(new Event('secretarypause'));
 location.protocol='https:';location.host='example.invalid';localTablesGuide('questions');
 assert(!findEl('input'));await click('试用等谁回复');
 assert(findEl('button','我可能要回的 · 2')&&findEl('button','等对方确认的 · 1'));
 assert(!all(content).some(e=>e.type==='file')&&has('虚构示例')&&has('提问候选 5 条，附有后续 3 条'));
 await click('部分有同题表述 1');await click('查看第 2 行及后续');
 assert(has('单号 X1 报价 AUD 38')&&!has('单号 X1 明天发货')&&has('还需核实 · 交期'));
 const demo=all(content).find(e=>e.tag==='details'&&e.ontoggle);demo.open=true;demo.ontoggle();
 assert(!findEl('button','起草跟进提醒')&&!findEl('button','回顾这段往来'));
 await click('重新查看示例');assert(!has('单号 X1 报价'));
 const interrupted=click('查看第 2 行及后续');
 window.dispatchEvent(new Event('secretarypause'));await interrupted;
 assert(!tool.open&&!findEl('input'));
}
run().then(()=>console.log('PASS questions, partial replies, withdrawals, followups, ambiguous order, source recall and preview')).catch(e=>{console.error(e);process.exitCode=1});
"""
env['run_checks'](checks,adapter)
