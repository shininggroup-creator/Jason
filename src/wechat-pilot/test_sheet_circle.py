"""Contact follow-up list over invented rows. No credentials or local files."""
from pathlib import Path
import runpy
env=runpy.run_path(str(Path(__file__).with_name('test_sheet_panel.py')))
checks=r"""
const assert=require('node:assert/strict');
const file=(s,name='证据')=>Object.assign(new Blob([s]),{name:localSheetNames[name]});
const people=file(['conv_id,person_id,称呼','A,P1,示例同名','B,P2,示例同名','C,P3,重复档案','C,P3,重复档案二','E,P5,测试联系人','F,P6,验证码','A,P10,其他'].join('\n'),'人物');
const header='conv_id,person_id,时间,is_me,chat_type,原文,msg_id';
const rows=[header,
 'A,P1,2026-05-29,1,private,单号 A1 我查一下,M1',
 'A,P1,2026-05-28,0,private,单号 A1 有库存吗？,M2',
 'A,P10,2026-05-30,1,private,单号 A1 有库存,M3',
 'A0,P1,2026-05-30,1,private,单号 A1 有库存,M4',
 'B,P2,2026-05-20,1,private,单号 S2 什么时候发货？,M5',
 'B,P2,2026-05-21,0,private,单号 S2 我明天发货,M6',
 'B,P2,2026-05-22,0,private,单号 S2 我改到明天发货,M7',
 'C,P3,2026-01-01,0,private,虚构问候,M8',
 'C,P3,2026-01-02,1,private,回复问候,M9',
 'E,P5,2026-04-01,0,private,春天,M10',
 'E,P5,2026-04-02,1,private,秋天,M11',
 'F,P6,2026-03-01,1,private,有库存吗？,M12',
 'D,P4,2026-01-01,1,private,仅一方,M13',
 'G@chatroom,P9,2026-06-01,1,private,排除群聊,M14',
 'G,P9,2026-06-01,0,group,排除群聊,M15',
 'A,,2026-06-01,0,private,缺少编号,M16',
 'H,P7,2027-01-01,1,private,未来日期,M17',
 'H,P7,2025-01-01,1,private,早安,M18',
 'H,P7,2025-01-02,0,private,早上好,M19',
 'I,P8,2025-01-01,1,,类型未知,M20',
 'I,P8,2025-01-02,0,,类型未知,M21',
 'J,P9,2025-04-01,1,private,测试,M22',
 'J,P9,2025-04-01,0,private,测试,M23',
 'J,P9,2025-05,1,private,只有月份,M24',
 'K,P11,2026-06-01,?,private,方向未知,M25',
 'K,P11,2026-06-01,0,private,验证码,M26',
 'L,P12,2026-05-21,1,private,单号 K5 运费多少？,M27',
 'L,P12,2026-05-22,0,private,单号 K5 运费 AUD 8,M28',
 'Z,P20,2026-05-01,0,private,单号 T6 有库存吗？,M29',
 'Z,P20,2026-05-02,1,private,单号 T6 订单取消了,M30'];
const source=file(rows.join('\r\n'));
const yes=()=>true,nop=()=>{};
async function checkPeriods(){
 const rows=[header,
  'D1,U1,2024-02-29,1,private,合成文本,M1',
  'D1,U1,2024-01-31,0,private,合成文本,M2',
  'D2,U2,2024-01-31,1,private,合成文本,M3',
  'D2,U2,2024-03-01,0,private,合成文本,M4',
  'D3,U3,2024-01-30,0,private,合成文本,M5',
  'D3,U3,2024-01-01,1,private,合成文本,M6',
  'D4,U4,2024-02-01,1,private,合成文本,M7',
  'D4,U4,2024-02-01,0,private,合成文本,M8',
  'D5,U5,2024-01-31,1,private,合成文本,M9',
  'D6,U6,2024-01-01,1,private,合成文本,M10',
  'D6,U6,2024-01-02,0,private,合成文本,M11',
  'D6,,2024-02-29,1,private,缺少编号,M12',
  'D7,U7,2024-01-01,1,private,合成文本,M13',
  'D7,U7,2024-01-02,0,private,合成文本,M14',
  'D7,U7,2024-02-01,?,private,未知,M15',
  'D8,U8,2024-01-01,?,private,未知,M16',
  'D9,U9,2024-02-01,0,group,合成文本,M17'
 ];
 const t=await csvInspect(file(rows.join('\n')));
 const data=await csvCircleScan(t,null,yes,nop,'2025-01-01');
 const periods=(filter='全部档案',n=30)=>csvCirclePeriods(data,n,filter);
 assert.equal(data.asOf,'2024-03-01');assert.equal(data.unavailable,1);
 assert.deepEqual([...periods().count.values()],[7,1,1,1,1,1,2]);
 assert.deepEqual(periods().list.map(x=>x.gap),[31,30,30,null,null,null,null]);
 assert.equal(periods('近期仅见我发言').list[0].p.no,1);
 assert.equal(periods('近期仅见对方发言').list[0].p.no,2);
 assert.equal(periods('双方都久未发言',60).list.length,0);
 assert.equal(periods('近期双方有记录',60).list.length,3);
 assert.equal(periods('近期仅见对方发言',60).list[0].gap,60);
 assert.equal(csvCircleList(data,30,'久未往来').list.length,1);
 assert.throws(()=>periods('本次',30),SheetFault);
 assert.throws(()=>periods('全部档案',25),SheetFault);
 assert(!/合成文本|D6|U6|未知/.test(JSON.stringify(periods().list)));
 const table=await csvInspect(file('conv_id,时间,方向,原文,is_group\nC1,2025-01-01,本人,甲,0\nC1,2025-01-02,对方,乙,0\nC1,2025-03-01,本人,丙,\nC2,2025-04-01,本人,丁,0'));
 const data2=await csvCircleScan(table,null,yes,nop,'2025-05-01');
 assert.equal(csvCirclePeriods(data2,30,'资料待核').list.length,1);
 assert.equal(csvCircleList(data2,30,'久未往来').list.length,0);
}
async function run(){
 await checkPeriods();
 const t=await csvInspect(source),p=await csvInspect(people);
 const scan=(tab=t,live=yes,scope=null)=>csvCircleScan(tab,scope,live,nop,'2026-06-01');
 const data=await scan(),{stats,bindings}=data;
 assert.equal(data.asOf,'2026-05-30');assert.equal(data.first,'2025-01-01');
 assert.deepEqual([stats.total,stats.groups,stats.badId,stats.future,stats.unknown,stats.held,stats.undated,stats.untyped],[30,2,1,1,1,1,1,2]);
 const filter=(k='需回看',days=90)=>csvCircleList(data,days,k);
 const {list,count}=filter();
 assert.equal(list.length,4);
 assert.deepEqual([...count.values()],[4,1,1,1,1,1,1]);
 assert.deepEqual(list.map(({p})=>bindings.get(p)[0][1]),['A','B','C','F']);
 assert.equal(list[1].p.earliestDue,'2026-05-23');assert.equal(list[1].p.theirDue,1);
 assert.equal(list[1].p.changed,1);assert.equal(list[1].p.theyPending,1);
 assert.equal(list[0].p.minePending,1);assert.equal(list[0].p.oldest,'2026-05-28');
 assert.equal(list[2].p.gap,148);
 assert.equal(filter('久未往来',30).list.length,2);
 assert.equal(filter('久未往来',60).list.length,1);
 assert.equal(filter('久未往来',180).list.length,0);
 assert.throws(()=>filter('需回看',1),SheetFault);
 assert.throws(()=>filter('任意'),SheetFault);
 assert(!/虚构问候|同名|P1|M1|S2|A1|验证码|库存/.test(JSON.stringify(data)));
 const todo=list[0].p,late=list[1].p;
 const preview=await csvCircleRead(t,data,todo,'需回看',yes,nop);
 assert.equal(preview.label,'我可能要回');
 assert.deepEqual(preview.hits.map(x=>x.line),[3,2]);
 assert.deepEqual(preview.hits.map(x=>x.value),['单号 A1 有库存吗？','单号 A1 我查一下']);
 assert(!JSON.stringify(data).includes('库存'));
 const planned=await csvCircleRead(t,data,late,'约期已到',yes,nop);
 assert.deepEqual(planned.hits.map(x=>x.line),[7,8]);
 assert.equal(planned.refs[1].kind,'改期');
 const change=await csvCircleRead(t,data,late,'有改期或取消',yes,nop);
 assert.deepEqual(change.refs.map(x=>x.kind),['承诺','改期']);
 const pending=await csvCircleRead(t,data,late,'等对方确认',yes,nop);
 assert.deepEqual(pending.hits.map(x=>x.line),[6,7,8]);
 assert.equal(await csvCircleRead(t,data,todo,'需回看',()=>false,nop),null);
 assert.equal(csvCircleFocus(t,data,late,'久未往来'),null);
 await assert.rejects(csvCircleRead(t,data,list[2].p,'需回看',yes,nop),SheetFault);
 const replaced=await csvInspect(source);
 await assert.rejects(csvCircleRead(replaced,data,todo,'需回看',yes,nop),SheetFault);
 const oldFile=t.file;
 t.file=file(rows.join('\r\n').replace('单号 A1 我查一下','单号 A1 稍等一下'));
 await assert.rejects(csvCircleRead(t,data,todo,'需回看',yes,nop),SheetFault);
 t.file=oldFile;
 const many=[header,'M,M1,2026-01-01,0,private,单号 U1 运费多少？,Z0'];
 for(let i=2;i<=8;i++)many.push('M,M1,2026-01-0'+i+',1,private,单号 U1 我查一下,Z'+i);
 const manyTable=await csvInspect(file(many.join('\n')));
 const manyScan=await scan(manyTable);
 const recent=await csvCircleRead(manyTable,manyScan,manyScan.entries[0],'我可能要回',yes,nop);
 assert.equal(recent.more,2);
 assert.deepEqual(recent.hits.map(e=>e.line),[2,5,6,7,8,9]);
 const maps=list.map(e=>bindings.get(e.p));
 const names=await csvCircleNames(t,p,maps,yes,nop);
 assert.deepEqual(names,['示例同名','示例同名','','']);
 assert.equal(await csvCircleNames(t,p,maps,()=>false,nop),null);
 const partial=await csvInspect(file('person_id,称呼\nP1,示例同名','人物'));
 await assert.rejects(csvCircleNames(t,partial,maps,yes,nop),SheetFault);
 await assert.rejects(csvCircleNames(t,p,[[[0,'A']]],yes,nop),SheetFault);
 const bound=await scan(t,yes,[[0,'B'],[1,'P2']]);assert.equal(bound.entries.length,1);
 assert.equal(await scan(t,()=>false),null);
 const direct=await scan(await csvInspect(file('conv_id,时间,方向,原文,is_group\nC1,2025-01-01,本人,甲,0\nC1,2025-02-01,对方,乙,0\nC2,2026-05-30,本人,丙,\nC3,2025-03-03,本人,丁,0')));
 assert.equal(direct.asOf,'2025-03-03');assert.equal(direct.stats.skipped,1);
 assert.equal(csvCircleList(direct,30,'久未往来').list.length,1);
 for(const text of ['时间,方向,原文','conv_id,person_id,peer_id,时间,方向,原文','conv_id,时间,方向,摘要','conv_id,时间,方向,原文\n坏行']){
  const tab=await csvInspect(file(text+'\n'));
  await assert.rejects(scan(tab),SheetFault);
 }
 const huge=[header];for(let i=0;i<=20000;i++)huge.push('C'+i+',P1,2025-01-01,1,private,普通内容,X'+i);
 await assert.rejects(scan(await csvInspect(file(huge.join('\n')))),/档案超过两万组/);
 const mixed=await scan(await csvInspect(file([header,
  'A,P1,2026-05-02,1,private,单号 A1 有库存吗？,EQ',
  'B,P2,2026-05-22,0,private,单号 B1 有库存吗？,EQ'].join('\n'))));
 assert.equal(csvCircleList(mixed,90,'我可能要回').list.length,0);
 assert.equal(csvCircleList(mixed,90,'手动核实').list.length,2);
 assert(!mixed.entries.some(p=>mixed.sources.get(p)?.size));
 const promises=await scan(await csvInspect(file([header,
 'A,P1,2026-01-01,1,private,单号 N1 我明天发货,NA',
 'A,P1,2026-01-02,1,private,单号 N1 我改到后天发货,NB',
 'A,P1,2026-01-03,1,private,单号 N1 我改到后天发货,NC',
 'B,P2,2026-01-01,1,private,单号 N2 我明天发货,ND',
 'B,P2,2026-01-03,1,private,单号 N2 我已发货,NE',
 'B,P2,2026-01-03,1,private,单号 N3 我明天发货,NF',
 'B,P2,2026-01-04,1,private,单号 N3 我取消了发货,NG',
 'C,P3,2026-01-01,1,private,单号 N4 我明天发货,NH',
 'C,P3,2026-01-04,1,private,单号 N4 我后天发货,NI',
 'C,P3,2026-01-05,0,private,虚构记录,NJ'].join('\n'))));
 const due=csvCircleList(promises,90,'约期已到');
 assert.equal(due.list.length,1);assert.equal(due.list[0].p.earliestDue,'2026-01-05');
 assert.equal(due.list[0].p.mineDue,1);assert.equal(due.list[0].p.theirDue,0);
 assert.equal(csvCircleDue({reason:'时间或编号冲突',due:'2025-12-02'},'2026-01-05'),'');
 await ui();
}
"""
adapter=env['adapter'].split('async function setup()')[0]+r"""
async function ui(){
 csvCircleToday=()=>'2026-06-01';
 const has=s=>all(content).some(e=>String(e.textContent).includes(s));
 const threshold=()=>all(content).filter(e=>e.tag==='select').at(-1);
 const pick=()=>all(content).find(e=>e.type==='file'&&e.accept?.includes('image/'));
 const tagged=label=>all(content).find(e=>e['aria-label']===label);
 localTablesGuide('circle');
 const picker=findEl('input');picker.files=[people,source];await picker.onchange();
 assert(!has('示例同名')&&has('最早待核约期 2026-05-23'));
 assert(has('需回看 4 组')&&has('最早待核提问 2026-05-28')&&!has('单号 A1'));
 await click('核对第 3 行及后续');assert(has('单号 A1 我查一下')&&has('单号 A1 有库存吗？'));
 assert(!has('单号 S2')&&!findEl('p','单号 A1 有库存'));
 await click('核对第 7 行及后续');
 assert(has('单号 S2 我改到明天发货')&&!has('单号 A1'));
 await click('收起本条原句');assert(!has('单号 S2'));
 await click('等对方确认');await click('核对第 6 行及后续');
 assert(has('单号 S2 什么时候发货？')&&has('单号 S2 我明天发货'));
 await click('需回看');assert(!has('单号 S2'));
 const lateResult=click('核对第 3 行及后续');
 await click('收起本条原句');await lateResult;assert(!has('单号 A1'));
 await click('显示本页称呼');assert.equal(all(content).filter(x=>x.textContent==='示例同名').length,2);
 assert(has('称呼待核')&&!has('重复档案')&&!has('验证码'));
 await click('隐藏本页称呼');assert(!has('示例同名'));
 pick().files=[{stub:'synthetic-photo'}];await pick().onchange();await click('确认这张头像');
 await click('回顾档案 1');assert(findEl('canvas').photo==='synthetic-photo');
 assert(has('联系前回顾 · 可查 2 行'));await tagged('我可能要回的 · 1').onclick();
 await click('查看第 3 行及后续');assert(has('单号 A1 我查一下')&&!findEl('span','单号 A1 有库存'));
 await click('返回上次查询');await click('返回上次查询');assert(has('需回看 4 组'));
 threshold().value='30';threshold().onchange();await click('久未往来');assert(has('久未往来 · 2 组'));
 assert(has('相隔 58 天'));await click('回顾档案 6');await click('返回上次查询');
 assert.equal(threshold().value,'30');assert(has('久未往来 · 2 组'));
 const pending=click('显示本页称呼');await click('停止并清空');await pending;
 assert(!has('测试联系人')&&!has('相隔 58 天'));
 const pages=[header];for(let i=0;i<9;i++)pages.push('AC'+i+',P1,2026-05-01,1,private,单号 K5 运费多少？,N'+i);
 picker.files=[file(pages.join('\n'))];await picker.onchange();
 await click('下一页档案');assert(has('档案 9')&&!has('档案 1'));
 await click('核对第 8 行及后续');assert(has('单号 K5 运费多少？')&&has('第 2 / 2 页'));
 await click('收起本条原句');assert(has('第 2 / 2 页')&&!has('单号 K5'));
 await click('回顾档案 7');await click('返回上次查询');assert(has('第 2 / 2 页'));
 await click('上一页档案');assert(!has('档案 9'));
 window.dispatchEvent(new Event('secretarypause'));assert(!tool.open&&!has('档案 1'));
 location.protocol='https:';location.host='example.invalid';
 localTablesGuide('circle');assert(!findEl('input'));await click('试用跟进名单');
 assert(has('虚构示例')&&has('需回看 3 组')&&!findEl('input'));
 await click('查看往来间隔');await click('近期仅见我发言');
 assert(has('近期仅见我发言 · 1 组')&&has('距对方最近发言 118 天'));
 await click('显示本页称呼');assert(has('示例小高')&&!has('示例小林'));
 await click('回顾档案 4');await click('返回跟进名单');
 assert(has('近期仅见我发言 · 1 组')&&!has('示例小高'));
 await click('返回跟进事项');assert(has('需回看 3 组'));
 await click('显示本页称呼');assert(has('示例小林')&&has('示例小陈'));
 await click('有改期或取消');assert(!has('示例小林'));
 await click('回顾档案 2');await click('改期或取消 · 1');
 assert(has('当前 1 条'));await click('返回联系前回顾');await click('返回跟进名单');
 assert(has('有改期或取消 · 1 组')&&!findEl('input'));
 await click('回顾档案 2');await tagged('等对方确认的 · 1').onclick();
 await click('返回跟进名单');assert(has('有改期或取消 · 1 组')&&!has('提问候选'));
 window.dispatchEvent(new Event('pagehide'));assert(!tool.open&&!has('相隔'));
}
run().then(()=>console.log('PASS follow-up reasons, tie handling, contact joins, name conflicts, local photos, threshold, recovery and privacy')).catch(e=>{console.error(e);process.exitCode=1});
"""
env['run_checks'](checks,adapter)

if __name__=='__main__':
    import sys
    if '--scale' in sys.argv:
        import subprocess
        scale=r"""
const assert=require('node:assert/strict');
(async()=>{
 const records=['conv_id,person_id,时间,is_me,chat_type,原文\n'];
 const filler=new Blob(['G@chatroom,P0,2025-01-03,0,group,群聊\n'.repeat(800),
                         'A0,P0,2026-05-01,1,private,普通内容\n'.repeat(193)]);
 const names=['conv_id,person_id,称呼\n'];
 let n=0;
 for(let i=0;i<2000;i++){
  const k=i%1000;
  const a='A'+i+',P'+i+',2026-05-',b='B'+i+',Q'+i+',2026-05-',c='C'+k+',R'+k+',2025-01-';
  records.push(filler,a+'24,0,private,单号 A1 有库存吗？\n',a+'25,1,private,单号 A1 我查一下\n',
   b+'26,1,private,单号 A1 什么时候发货？\n',b+'27,0,private,单号 A1 我明天发货\n',b+'29,0,private,单号 A1 我改到明天发货\n',
   c+'01,1,private,问候\n',c+'02,0,private,回复\n');
  names.push('A'+i+',P'+i+',示例同名\n','B'+i+',Q'+i+',示例同名\n');
  if(i<1000)names.push('C'+k+',R'+k+',示例'+k+'\n');
 }
 const blob=new Blob(records);
 const t=await csvInspect({name:localSheetNames['证据'],size:blob.size,slice(a,b){const p=blob.slice(a,b);n+=p.size;return p}});
 const p=await csvInspect(Object.assign(new Blob(names),{name:localSheetNames['人物']}));
 const start=performance.now(),yes=()=>true,nop=()=>{};
 n=0;
 const data=await csvCircleScan(t,null,yes,nop,'2026-06-01');
 assert.equal(n,blob.size);assert.equal(data.stats.total,2000000);
 assert.equal(data.entries.length,5000);assert.equal(data.stats.groups,1600000);
 const {list,count}=csvCircleList(data,90,'需回看');
 assert.deepEqual([...count.values()],[5000,2000,0,2000,2000,1000,0]);
 const periods=csvCirclePeriods(data,90,'全部档案');
 assert.deepEqual([...periods.count.values()],[5000,1000,0,0,4000,0,0]);
 assert.equal(n,blob.size);
 const items=list.slice(1997,2003).map(e=>data.bindings.get(e.p));
 const found=await csvCircleNames(t,p,items,yes,nop);
 assert.equal(found.length,6);assert(found.every(v=>v==='示例同名'));
 assert.equal(new Set(items.map(x=>JSON.stringify(x))).size,6);
 console.log('PASS single scan',n,'bytes, 5000 profiles',Math.round(performance.now()-start),'ms');
 let live=true;n=0;
 assert.equal(await csvCircleScan(t,null,()=>live,()=>{live=false},'2026-06-01'),null);
 assert(n<blob.size);console.log('PASS cancel after',n,'bytes');
})().catch(e=>{console.error(e);process.exitCode=1})
"""
        subprocess.run([env['node'],'--max-old-space-size=128','-'],
                       input=env['panel']+scale,encoding='utf-8',check=True)
