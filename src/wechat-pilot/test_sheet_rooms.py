"""Group-only synthetic leads. A shared label, person or order never joins two rooms."""
from pathlib import Path
import runpy
import sys

env=runpy.run_path(str(Path(__file__).with_name('test_sheet_panel.py')))
adapter=env['adapter'].split('async function setup()')[0]
checks=r"""
const assert=require('node:assert/strict');
const file=(rows,name='证据')=>Object.assign(new Blob([rows.join('\r\n')]),{name:localSheetNames[name]});
const list=[
 'conv_id,时间,is_me,chat_type,原文,msg_id',
 'A,2025-01-30,0,group,单号 X1 价格多少？运费多少？,m1',
 'B,2025-01-31,1,group,单号 X1 运费 AUD 30,m2',
 'A,2025-02-04,1,group,单号 X1 我改到后天发货,m4',
 'A,2025-02-03,1,group,单号 X1 我明天发货,m3',
 'A,2025-01-31,1,group,单号 X1 报价 AUD 16,m5',
 'C,2025-01-31,0,group,求购一批不锈钢管,m6',
 'C,2025-01-31,0,group,单号 A1 有库存吗？,m7',
 'C,2025-01-31,1,group,单号 A1 有库存,m8',
 'B,2025-02-10,?,group,单号 X1 订单取消了,m9',
 'A,2025-01-31,1,private,单号 X1 运费 AUD 35,m10',
 'Q@chatroom,2025-01-31,1,private,单号 X1 我明天发货,m11',
 'Q,2025-01-31,0,,求购十箱产品,m12',
 'Q@chatroom,2025-02-01,0,,有库存吗？,m13',
 'A,2025-01-31,1,group,验证码,m14',
 'A,2025-01,1,group,有库存吗？,m15',
 'A,2099-05-01,1,group,求购十套窗帘,m16',
 'A,2025-02-01,1,group,"普通消息\n没有线索",m17',
 'A,2025-02-02,1,group,单号 X2 我明天发货,m18',
 'A,2025-02-03,1,group,单号 X2 我改到明天发货,m18'
];
const people=['conv_id,群名,分类','A,示例同名,供货','B,示例同名,报价','C,重复,包装','C,重复,采购','Q@chatroom,验证码,'];
const yes=()=>true,nop=()=>{},day='2025-02-28';
const scan=async rows=>csvRoomScan(await csvInspect(file(rows)),null,yes,nop,day);
const has=text=>all(content).some(e=>e.textContent.includes(text));
async function run(){
 for(const bad of ['不再需要采购一批材料','代发求购纸箱','求购客户账号','转发：求购材料','如果想找供应商','求推荐朋友','求购产品已找到','求购验证码','单号 X1 和 X2 价格多少？'])
  assert.equal(csvRoomCue(bad),null,bad);
 assert.equal(csvRoomCue('请问谁能供应木地板？').kind,'求购或寻源');
 const t=await csvInspect(file(list)),groups=await csvInspect(file(people,'群分类'));
 const data=await scan(list),{rooms,threads,stats,bindings}=data;
 assert.equal(rooms.length,4);
 assert.deepEqual([stats.direct,stats.conflict,stats.unknown,stats.hidden,stats.undated,stats.noSide],[1,1,1,1,2,1]);
 assert(!/chatroom|AUD|单号|X1|不锈钢|报价 AUD/.test(JSON.stringify(rooms)));
 const [a,b,c,d]=rooms;
 const find=(r,line)=>r.items.find(e=>e.line===line);
 const order=threads.get(find(a,2)).list;
 assert.deepEqual(order.map(i=>i.line),[2,6,5,4]);
 assert(find(a,2).answer);assert.deepEqual(find(a,2).pending,['运费']);assert.equal(find(a,4).due,'2025-02-06');
 assert(!threads.has(find(c,8))&&find(c,8).unclear&&find(c,9).unclear);
 assert(!threads.has(find(a,20))&&find(a,21).unclear);
 assert.equal(threads.get(find(b,3)).list.length,2);
 const names=await csvRoomLabels(t,groups,rooms.map(g=>bindings.get(g)),yes,nop);
 assert.deepEqual(names,['示例同名 · 供货','示例同名 · 报价','','']);
 const other=await csvInspect(file(['group_id,群名','A,示例同名'],'群分类'));
 await assert.rejects(csvRoomLabels(t,other,[bindings.get(a)],yes,nop),SheetFault);
 // Do not assign the label from one matching cue to an entire mixed room.
 const composite=await csvInspect(file(['conv_id,时间,is_me,chat_type,原文,evidence_id,person_id',
  'A,2025-01-30,0,group,求购十箱产品,M1,P1','A,2025-01-31,0,group,求购十箱产品,M2,P1',
  'B,2025-01-31,0,group,求购十箱产品,M1,P1','C,2025-01-31,0,group,求购十箱产品,,P1',
  'D,2025-01-31,0,group,求购十箱产品,M1,P2']));
 const relevant=await csvRoomScan(composite,null,yes,nop,day);
 const links=relevant.rooms.map(r=>relevant.bindings.get(r));
 const cats=await csvInspect(file(['conv_id,群名,person_id,evidence_id','A,一组,P1,M1','B,二组,P1,M1','C,三组,P1,M1','D,四组,P1,M1'],'群分类'));
 assert.deepEqual(await csvRoomLabels(composite,cats,links,yes,nop),['','二组','','']);
 assert.deepEqual(await csvRoomLabels(composite,cats,[links[1].slice()],yes,nop),['']);
 assert(!/M1|M2|P1|P2|十箱产品/.test(JSON.stringify(relevant)));
 const noExtra=await csvInspect(file(['conv_id,群名','A,同名组','B,同名组'],'群分类'));
 assert.deepEqual(await csvRoomLabels(composite,noExtra,links,yes,nop),['同名组','同名组','','']);
 const clash=await csvInspect(file(['conv_id,群名,person_id,peer_id','B,二组,P1,P1'],'群分类'));
 await assert.rejects(csvRoomLabels(composite,clash,links,yes,nop),SheetFault);
 assert.equal(csvRoomList(data,'2025-02','我提过的承诺').visible.length,1);
 assert.equal(csvRoomList(data,'2025-01','求购或寻源').visible.length,1);
 assert.equal(csvRoomList(data,'','业务提问').counts.get('顺序待核'),4);
 const hits=await csvRoomSources(t,data,a,order,yes,nop);
 assert(hits.includes('单号 X1 报价 AUD 16')&&!hits.join('').includes('运费 AUD'));
 assert.equal(await csvRoomSources(t,data,a,order,()=>false,nop),null);
 await assert.rejects(csvRoomSources(t,data,b,order,yes,nop),SheetFault);
 for(const [x,y] of [['报价 AUD 16','报价 AUD 86'],['m5','new'],['A,2025-01-30','B,2025-01-30'],['group','private'],['价格多少','验证码']]){
  const bad=await csvInspect(file(list.map(l=>l.replace(x,y))));
  await assert.rejects(csvRoomSources(bad,data,a,order,yes,nop),SheetFault);
 }
 const narrow=await csvRoomScan(t,null,yes,nop,day,'2025-02');
 assert.deepEqual(narrow.months,['2025-02']);
 assert.deepEqual(narrow.rooms.map(r=>narrow.bindings.get(r)[0][1]),['A','B','Q@chatroom']);
 await assert.rejects(csvRoomScan(t,null,yes,nop,day,'2025-03'),SheetFault);
 const directed=await csvRoomScan(t,[[0,'B']],yes,nop,day);assert.equal(directed.rooms.length,1);
 assert.equal(await csvRoomScan(t,null,()=>false,nop,day),null);
 const same=await scan(['group_id,时间,原文','A,2024-01-31,有库存吗？']);
 assert.equal(same.stats.noSide,1);
 await assert.rejects(scan(['conv_id,时间,摘要','A,2024-01-31,有库存吗？']),SheetFault);
 const seq=async pair=>(await scan([list[0],...pair.map(([stamp,body],i)=>'A,'+stamp+',1,group,单号 Y2 '+body+',s'+i)])).rooms[0].items;
 assert((await seq([['2025-01-01 08:00','运费多少？'],['2025-01-01 08:01','运费 AUD 7']]))[1].answer);
 assert(!(await seq([['2025-01-01','运费多少？'],['2025-01-02','订单取消了'],['2025-01-03','运费 AUD 7']]))[2].answer);
 assert((await seq([['2025-01-01 08:00Z','运费多少？'],['2025-01-01 09:00+08:00','运费 AUD 7']])).every(e=>e.unclear));
 await topics();
 await ui();
}
async function topics(){
 const inspect=async lines=>{
  const data=await scan([list[0],...lines.map(([who,what],i)=>'G,2025-01-'+String(i+1).padStart(2,'0')+','+who+',group,单号 K1 '+what+',p'+i)]);
  const room=data.rooms[0],question=room.items.find(e=>e.line===2);
  return {data,room,question};
 };
 const ask=['0','价格多少？运费多少？有库存吗？'];
 const partial=await inspect([ask,['1','报价 AUD 50'],['1','收到'],['1','有库存']]);
 assert.deepEqual(partial.question.pending,['运费']);
 assert.deepEqual(partial.question.parts.map(p=>p.at),[1,undefined,3]);
 assert.equal(csvRoomList(partial.data,'','有话题待核').counts.get('有话题待核'),1);
 assert.equal(csvRoomList(partial.data,'','同单同题').visible.length,1);
 const full=await inspect([ask,['1','报价 AUD 50；运费 AUD 6；没有库存']]);
 assert.deepEqual(full.question.pending,[]);
 assert.deepEqual(full.question.parts.map(p=>p.at),[1,1,1]);
 assert.equal(csvRoomList(full.data,'','有话题待核').visible.length,0);
 const again=await inspect([ask,['0','价格多少？'],['1','报价 AUD 50']]);
 assert.deepEqual(again.question.pending,['运费','库存']);
 assert.equal(again.question.parts[0].state,'后来又问');
 assert.equal(again.room.items.find(e=>e.line===3).parts[0].at,2);
 const cancel=await inspect([ask,['1','报价 AUD 50'],['1','订单取消了'],['1','运费 AUD 6'],['0','运费多少？']]);
 assert.equal(cancel.question.parts[1].state,'后有整单取消表述');
 assert.deepEqual(cancel.question.pending,[]);
 assert.deepEqual(cancel.room.items[0].pending,['运费']);
 const action=await inspect([['0','什么时候发货？运费多少？'],['1','我已取消发货'],['1','运费 AUD 6'],['1','明天发货']]);
 assert.deepEqual(action.question.parts.map(p=>p.state),['后有该事项取消表述','后有同题说法']);
 assert.equal(action.question.parts[1].at,2);
 const promise=await inspect([['0','什么时候发货？'],['1','我明天发货'],['1','我改到后天发货']]);
 assert.deepEqual(promise.question.pending,['交期']);
 assert.equal(promise.question.parts[0].note,2);
 const noCode=await scan([list[0],'R,2025-01-01,1,group,价格多少？,a1']);
 assert.equal(csvRoomList(noCode,'','有话题待核').visible.length,0);
 const self=await inspect([['1','价格多少？'],['1','价格 13']]);
 assert.equal(self.room.items[0].side,'本人');
 const unlinked=await scan([list[0],'R,2025-01-01,1,group,单号 A7 价格多少？,p1','R,2025-01-01,0,group,单号 A7 价格 45,p2']);
 assert.equal(csvRoomList(unlinked,'','有话题待核').visible.length,0);
 const rows=[list[0],'G,2025-01-01,0,group,单号 K2 价格多少？运费多少？,b1',
   ...Array.from({length:6},(_,i)=>'G,2025-01-0'+(i+2)+',1,group,单号 K2 收到,b'+(i+2)),
   'G,2025-01-08,1,group,单号 K2 价格 AUD 17,b8'];
 localTablesGuide('rooms');const input=findEl('input');input.files=[file(rows)];await input.onchange();
 await click('有话题待核');assert(has('待核话题 · 运费')&&!has('AUD 17'));
 await click('回看群 1');assert(has('还需核对 · 运费'));
 await click('定位报价后续 · 第 9 行');
 assert(has('同单记录 2 / 2')&&has('定位到 · 同题表述')&&!has('AUD 17'));
 await click('显示这组原句');assert(has('AUD 17'));
 await click('隐藏这组原句');assert(!has('AUD 17')&&has('定位到 · 同题表述'));
 await click('更早的同单记录');assert(has('所选 · 提问'));
 await click('返回群聊线索');assert(has('待核话题 · 运费')&&!has('AUD 17'));
 window.dispatchEvent(new Event('secretarypause'));assert(!tool.open);
}
async function ui(){
 localTablesGuide('rooms');const input=findEl('input');input.files=[file(list),file(people,'群分类')];await input.onchange();
 assert(has('4 个群')&&!has('示例同名')&&!has('AUD'));
 await click('显示本页群名和分类');assert(has('示例同名 · 供货')&&has('示例同名 · 报价')&&!has('重复 · 包装'));
 await click('业务提问');assert(!has('示例同名'));
 await click('回看群 1');assert(has('后有同题说法'));
 await click('核对第 2 行及同单记录');assert(!has('AUD'));
 await click('显示这组原句');assert(has('报价 AUD 16')&&!has('运费 AUD 30')&&!has('运费 AUD 35'));
 await click('隐藏这组原句');assert(!has('AUD'));
 await click('返回群聊线索');await click('顺序待核');await click('回看群 3');
 assert(has('只核对本行')&&!has('同单较早'));
 await click('返回群聊线索');
 const sel=all(content).filter(e=>e.tag==='select').at(-1);
 sel.value='2025-02';sel.onchange();await click('改期或取消');
 assert(has('2 个群'));await click('回看群 2');assert(has('方向待核'));
 await click('返回群聊线索');assert.equal(all(content).filter(e=>e.tag==='select').at(-1).value,'2025-02');
 const many=[list[0],...Array.from({length:9},(_,i)=>'G'+i+',2025-02-01,1,group,求购一批纸箱,p'+i)];
 input.files=[file(many)];await input.onchange();await click('下一页群聊');await click('回看群 9');
 await click('返回群聊线索');assert(has('第 2 / 2 页'));
 input.files=[file([list[0],...Array.from({length:9},(_,i)=>'G,2025-01-0'+(i+1)+',1,group,单号 K5 价格多少？,p'+i)])];await input.onchange();
 await click('回看群 1');await click('下一页线索');await click('核对第 2 行及同单记录');await click('更晚的同单记录');
 assert(has('同单记录 2 / 2'));
 const pending=click('显示这组原句');window.dispatchEvent(new Event('secretarypause'));await pending;
 assert(!tool.open&&!has('单号 K5'));
 location.protocol='https:';location.host='example.invalid';localTablesGuide('rooms');
 assert(!findEl('input'));await click('试用群聊线索');
 assert(has('虚构示例')&&has('3 个群')&&!findEl('input'));
 await click('有话题待核');assert(has('1 个群')&&has('待核话题 · 运费'));
 await click('同单同题');await click('回看群 1');assert(has('还需核对 · 运费'));await click('核对第 2 行及同单记录');
 await click('显示这组原句');
 assert(has('报价 AUD 80')&&!has('运费 AUD 15')&&!has('运费 AUD 9'));
 assert(!findEl('button','起草跟进提醒')&&!findEl('input'));
}
run().then(()=>console.log('PASS group isolation, untrusted directions, cancellation, chronology, label matching, paging, recall and sample')).catch(e=>{console.error(e);process.exitCode=1});
"""
env['run_checks'](adapter,checks)

if '--scale' in sys.argv:
    import subprocess
    scale=r"""
const assert=require('node:assert/strict');
(async()=>{
 const overflow=await csvInspect(Object.assign(new Blob(['group_id,时间,原文\n','A,2025-01-28,求购包装盒\n'.repeat(50001),'A,2025-02-01,求购纸箱\n']),{name:localSheetNames['证据']}));
 await assert.rejects(csvRoomScan(overflow,null,()=>true,()=>{},'2025-02-28'),/超过五万/);
 const feb=await csvRoomScan(overflow,null,()=>true,()=>{},'2025-02-28','2025-02');
 assert.equal(feb.stats.cues,1);
 const corpus=['conv_id,时间,is_me,chat_type,原文\n'];
 const block=new Blob(['A,2026-01-02,1,group,日常消息\n'.repeat(1000)]);
 const privateBlock=new Blob(['B,2026-01-01,0,private,单号 K4 价格多少？\n'.repeat(1000)]);
 corpus.push(...Array(400).fill(privateBlock),...Array(1590).fill(block));
 for(let i=0;i<5000;i++)corpus.push('R'+i+',2026-01-01,0,group,单号 K4 价格多少？\n','R'+i+',2026-01-02,1,group,单号 K4 报价 AUD '+(i+1)+'\n');
 const bytes=new Blob(corpus);
 let scanned=0;
 const t=await csvInspect({name:localSheetNames['证据'],size:bytes.size,slice(a,b){const p=bytes.slice(a,b);scanned+=p.size;return p}});
 scanned=0;const start=performance.now(),yes=()=>true,nop=()=>{};
 const data=await csvRoomScan(t,null,yes,nop,'2026-01-31');
 assert.equal(scanned,bytes.size);assert.equal(data.stats.read,2000000);
 assert.equal(data.stats.cues,10000);assert.equal(data.stats.direct,400000);
 assert.equal(data.rooms.length,5000);
 assert.equal(csvRoomList(data,'','有话题待核').visible.length,0);
 assert.equal(csvRoomList(data,'','同单同题').counts.get('同单同题'),5000);
 console.log('PASS 2M rows in one scan, 1.6M group rows, 5000 same-order rooms in',Math.round(performance.now()-start),'ms');
 const room=data.rooms.at(-1),events=data.threads.get(room.items[0]).list;
 const samples=await csvRoomSources(t,data,room,events,yes,nop);
 assert.deepEqual(samples,['单号 K4 价格多少？','单号 K4 报价 AUD 5000']);
 scanned=0;let live=true;
 const aborted=await csvRoomScan(t,null,()=>live,()=>{live=false},'2026-01-31');
 assert(aborted===null&&scanned<bytes.size);console.log('PASS cancelled after',scanned,'bytes');
})().catch(e=>{console.error(e);process.exitCode=1});
"""
    subprocess.run([env['node'],'--max-old-space-size=128','-'],input=env['panel']+scale,encoding='utf-8',check=True)
