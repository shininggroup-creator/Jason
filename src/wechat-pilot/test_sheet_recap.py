"""Run the contact recap over invented rows only, including the in-memory preview."""
from pathlib import Path
import runpy

env = runpy.run_path(str(Path(__file__).with_name('test_sheet_panel.py')))
checks=r"""
const assert=require('node:assert/strict');
const file=(s,k='证据')=>Object.assign(new Blob([s]),{name:localSheetNames[k]});
const header='conv_id,person_id,时间,is_me,chat_type,原文,msg_id';
const people=file(['conv_id,person_id,称呼','C1,P1,合成甲','C10,P1,合成甲','C1,P10,合成甲'].join('\n'),'人物');
const source=file([
 header,
 'C1,P1,2024-02-29 09:00:00,1,private,单号 T1 报价多少？什么时候发货？,M1',
 'C1,P1,2024-02-29 10:00:00,0,private,单号 T1 报价 AUD 20,M2',
 'C1,P1,2024-03-02,0,private,单号 T1 我改到明天发货,M4',
 'C1,P1,2024-03-01,0,private,单号 T1 我明天发货,M3',
 'C1,P1,2025-01-02,0,private,单号 T2 有现货吗？,M5',
 'C1,P1,2025-01-03,1,private,单号 T2 我查一下,M6',
 'C1,P1,2025-02-02,1,private,单号 A1 我会发图纸,M7',
 'C1,P1,2025-02-03,1,private,单号 A1 我已发图纸,M8',
 'C1,P1,2025-02-03,?,private,"其他内容\n跨行",M9',
 'C1,P1,2026-01-01,1,,没有类型,MA',
 'C1,P1,2026-04-20,1,private,验证码,MB',
 'C1,P1,2026-04-21,1,private,,MC',
 'C1,P1,2026-04,1,private,我明天发货,MD',
 'C1,P1,2026-04-24,1,group,单号 T2 有现货,ME',
 'C10,P1,2026-04-25,1,private,单号 T2 有现货,MF',
 'C1,P10,2026-04-25,1,private,单号 T2 有现货,MG',
 'C2,P2,2026-01-03,1,private,单号 T2 订单取消了,MH'
].join('\r\n'));
const yes=()=>true,nop=()=>{};
async function run(){
 const p=await csvInspect(people),t=await csvInspect(source),keys={会话编号:'C1',人物编号:'P1'};
 const bound=csvRecapBinding(p,t,keys);
 assert.deepEqual(bound,[[0,'C1'],[1,'P1']]);
 assert.deepEqual(csvRecapBinding(t,t,keys),bound);
 assert.equal(csvRecapBinding(t,t,{会话编号:'C1'}),null);
 assert.equal(csvRecapBinding(t,t,{...keys,人物编号:'unknown'}),null);
 for(const h of ['conv_id,人名','chat_id,person_id,姓名','conv_id,person_id,peer_id,称呼','person_id,联系人']){
  const other=await csvInspect(file(h+'\n','人物'));
  assert.equal(csvRecapBinding(other,t,keys),null);
 }
 const scan=(scope=bound,live=yes)=>csvContactScan(t,scope,live,nop);
 for(const scope of [null,[],[[0,'C1']],[[0,'C1'],[1,'unknown']],[[1,'P1'],[0,'C1']]])
  await assert.rejects(scan(scope),SheetFault);
 assert.equal(await scan(bound,()=>false),null);
 const data=await scan();
 assert.deepEqual(data.stats,{total:14,usable:10,groups:1,untyped:1,skipped:0,blank:1,held:1,undated:1,本人:5,其他:4,未知:1});
 assert.equal(data.first,'2024-02-29');assert.equal(data.last,'2026-01-01');assert.equal(data.days,8);
 assert.equal(data.months.length,5);
 assert.deepEqual(data.months.at(-1),{month:'2024-02',days:1,count:2,本人:1,其他:1,未知:0});
 assert.deepEqual(data.focus,{mine:1,theirs:1,minePromised:1,theyPromised:1,changed:1});
 assert(!/合成甲|C1|P1|T1|M1|验证码|原文|AUD|跨行/.test(JSON.stringify(data)));
 const {history}=data;
 assert.deepEqual(data.orders.map(g=>[g.asks,g.pledges,g.total,g.changed,g.pending]),[
  [0,1,2,false,0],[1,0,2,false,1],[1,1,4,true,1]]);
 const same=data.orders.at(-1);
 const proof=(group=same,scope=bound,page=0,live=yes)=>csvContactOrderRows(t,scope,group,page,live);
 const checked=await proof();
 assert.deepEqual(checked.map(x=>x.line),[4,5,3,2]);
 assert.equal(checked[1].kind,'承诺');
 assert.equal(checked[2].value,'单号 T1 报价 AUD 20');
 assert.equal(csvOrderReview(t,bound,same,data.asks).rows[0],data.asks.rows[1]);
 assert.equal(csvOrderReview(t,bound,same,data.pledges).rows[0],data.pledges.rows[1]);
 assert.equal(await proof(same,bound,0,()=>false),null);
 for(const page of [-1,1,0.5,NaN])await assert.rejects(proof(same,bound,page),SheetFault);
 await assert.rejects(proof({...same}),SheetFault);
 await assert.rejects(proof(same,[[0,'C10'],[1,'P1']]),SheetFault);
 await assert.rejects(proof(same,[[0,'C1'],[1,'P10']]),SheetFault);
 const racing=proof();t.file=file('changed');await assert.rejects(racing,SheetFault);t.file=source;
 const bundle=[header,
 'C1,P1,2025-01-01,1,private,单号 W7 报价多少？,S1',
 'C1,P1,2025-01-02,0,private,单号 w7 我会发报价,S2',
 'C1,P1,2025-01-03,0,private,单号 W7 报价 AUD 40,S3',
 'C1,P1,2025-01-04,0,private,单号 W7 订单取消了,S4',
 'C1,P1,2025-01-05,0,private,单号 W7 我会发图纸,S5',
 'C1,P1,2025-01-06,1,private,单号 W7 有现货吗？,S6',
 'C1,P1,2025-01-07,0,private,单号 W7 有现货,S7',
 'C1,P1,2025-01-07,0,private,单号 W7 报价 AUD 50,S8',
 'C1,P1,2025-01-08,1,,单号 W7 有现货吗？,S9',
 'C1,P1,2025-01-09,1,group,单号 W7 有现货吗？,S10',
 'C1,P1,2025-01-10,1,private,单号 Z9 有现货,S11',
 'C1,P1,2025-01-11,1,private,有现货吗？,S12'].join('\r\n');
 let current=new Blob([bundle]);
 const backed=await csvInspect({name:localSheetNames.证据,size:current.size,slice:(a,b)=>current.slice(a,b)});
 const many=await csvContactScan(backed,bound,yes,nop);
 assert.equal(many.orders.length,2);
 assert(many.orders.every(g=>g.variant&&g.manual));
 assert(!/W7|w7|AUD/.test(JSON.stringify(many.orders)));
 const [big,small]=many.orders;
 assert.equal(big.total,7);assert(big.changed&&big.conflict);
 const view=(g,n)=>csvContactOrderRows(backed,bound,g,n,yes);
 assert.deepEqual((await view(small,0)).map(x=>x.line),[3]);
 assert.equal((await view(big,0)).length,6);
 assert.deepEqual((await view(big,1)).map(x=>x.line),[2]);
 for(const [before,after] of [['AUD 40','AUD 42'],['S3','SX'],['W7 报价 AUD','w7 报价 AUD'],['01-03,0','01-03,1']]){
  current=new Blob([bundle.replace(before,after)]);
  await assert.rejects(view(big,0),SheetFault);
 }
 current=new Blob([bundle]);
 deskLinks.set(backed,{person:()=>2});
 await assert.rejects(view(big,0),SheetFault);
 assert.equal((await csvContactScan(backed,bound,yes,nop)).orders.length,0);
 deskLinks.delete(backed);
 const scopeTimeline=(await csvContactScan(t,bound,yes,nop,'2026-12-01')).timeline;
 assert.deepEqual(scopeTimeline.map(m=>[m.month,m.status,m.mine,m.theirs,m.unclear]),[
  ['2026-04','日期或方向待核',0,0,1],['2025-02','日期或方向待核',2,0,1],
  ['2025-01','双方发言',1,1,0],['2024-03','仅见对方发言',0,2,0],['2024-02','双方发言',1,1,0]]);
 const peek=(item,label,scope=bound,live=yes)=>csvContactSample(t,scope,item,label,live);
 const feb=scopeTimeline.at(-1);
 assert.equal((await peek(feb,'mine')).line,2);
 assert.equal((await peek(feb,'theirs')).line,3);
 assert.equal((await peek(scopeTimeline.at(-2),'theirs')).line,4);
 assert.equal(await peek(feb,'theirs',bound,()=>false),null);
 await assert.rejects(peek({...feb},'theirs'),SheetFault);
 await assert.rejects(peek(feb,'mine',[[0,'C10'],[1,'P1']]),SheetFault);
 await assert.rejects(peek(feb,'mine',[[0,'C1'],[1,'P10']]),SheetFault);
 await assert.rejects(peek(feb,'unclear'),SheetFault);
 await assert.rejects(peek(scopeTimeline.at(-2),'mine'),SheetFault);
 const other=await csvInspect(source);
 await assert.rejects(csvContactSample(other,bound,feb,'mine',yes,nop),SheetFault);
 const inProgress=peek(feb,'theirs');
 t.file=file('changed');
 await assert.rejects(inProgress,SheetFault);
 t.file=source;
 // Round trip both a split logical line and a final row without newline.
 const wideText=header+',文本\r\nC1,P1,2025-01-02,1,private,"跨行\n内容",S1,\r\nC1,P1,2025-01-03,0,private,,S2,通用样本';
 function wide(little){
  const str='\ufeff'+wideText,arr=new Uint8Array(str.length*2),view=new DataView(arr.buffer);
  for(let i=0;i<str.length;i++)view.setUint16(i*2,str.charCodeAt(i),little);
  return arr;
 }
 for(const bytes of [new TextEncoder().encode(wideText),wide(true),wide(false)]){
  const tab=await csvInspect(file(bytes)),log=await csvContactScan(tab,bound,yes,nop);
  const coded=typeof bytes[2]==='number'&&bytes[0]===255?true:bytes[0]===254?false:null;
  if(coded!==null){
   const input='\ufeff'+bundle,ar=new Uint8Array(input.length*2),v=new DataView(ar.buffer);
   for(let i=0;i<input.length;i++)v.setUint16(i*2,input.charCodeAt(i),coded);
   const utf=await csvInspect(file(ar)),set=await csvContactScan(utf,bound,yes,nop);
   assert.equal((await csvContactOrderRows(utf,bound,set.orders[0],1,yes))[0].line,2);
  }
  const first=await csvContactSample(tab,bound,log.timeline[0],'mine',yes,nop);
  const second=await csvContactSample(tab,bound,log.timeline[0],'theirs',yes,nop);
  assert.equal(first.line,2);assert.equal(first.value,'跨行\n内容');
  assert.equal(second.line,4);assert.equal(second.value,'通用样本');assert.equal(second.column,'文本');
 }
 const text=header+'\nC1,P1,2024-02-29,1,private,原句样本,S1';
 let version=new Blob([text]);
 const swap={name:localSheetNames.证据,size:version.size,slice:(a,b)=>version.slice(a,b)};
 const archive=await csvInspect(swap),check=await csvContactScan(archive,bound,yes,nop);
 for(const [from,to] of [['C1','C2'],['原句样本','另一表述'],['S1','S2'],[',1,private',',0,private'],['2024-02-29','2024-02-28']]){
  version=new Blob([text.replace(from,to)]);
  await assert.rejects(csvContactSample(archive,bound,check.timeline[0],'mine',yes,nop),SheetFault);
 }
 assert(!JSON.stringify(check.timeline).includes('原句样本'));
 assert.deepEqual(history.years,[
  {year:'2025',days:4,months:2,mine:3,theirs:1,both:0,first:'2025-01-02',last:'2025-02-03'},
  {year:'2024',days:3,months:2,mine:1,theirs:3,both:1,first:'2024-02-29',last:'2024-03-02'}
 ]);
 assert.equal(history.gaps.length,1);
 const gap=history.gaps[0];
 assert.equal(gap.empty,305);assert.equal(gap.waiting,1);assert.equal(gap.promises,0);
 const pair=await csvGapSources(t,bound,history,gap,yes,nop);
 assert.deepEqual(pair.map(x=>x.line),[4,6]);
 assert.equal(await csvGapSources(t,bound,history,gap,()=>false,nop),null);
 await assert.rejects(csvGapSources(t,[[0,'C1']],history,gap,yes,nop),SheetFault);
 await assert.rejects(csvGapSources(t,[[0,'C1'],[1,'P10']],history,gap,yes,nop),SheetFault);
 await assert.rejects(csvGapSources(t,bound,history,{...gap},yes,nop),SheetFault);
 const raw=await source.text();
 for(const changed of [raw.replace('我改到明天发货','我改到下周发货'),
   raw.replace('有现货吗','有发票吗'),raw.replace(',M4',',M4x'),
   raw.replace('03-02,0,private','03-02,0,group'),
   raw+'\r\nC1,P1,2024-05-14,0,private,追加记录,MM']){
  const swapped=await csvInspect(file(changed));
  await assert.rejects(csvGapSources(swapped,bound,history,gap,yes,nop),SheetFault);
 }
 const boundary=await csvInspect(file([header,
  'C1,P1,2024-03-02,0,private,后一次,ZZ',
  'C1,P1,2024-01-31,1,private,单号 A3 我会发图纸,AB1',
  'C1,P1,2024-01-31,1,private,同日第二行,AB2',
  'C1,P1,2024-01-31,0,private,单号 F2 报价多少？,BA1',
  'C1,P1,2024-03-02,1,private,单号 F2 报价 AUD 32,BA2',
  'C1,P1,2024-04-01,0,private,只隔二十九天,CA',
  'C1,P1,2024-02-10,?,private,不明发言方,CB',
  'C1,P1,2024-02-22,0,,未确认类型,CD',
  'C1,P1,2024-02-23,0,group,非私聊,CE',
  'C1,P1,2024-02-24,1,private,验证码,CF',
  'C1,P1,2024-02-30,1,private,无效日期,CG',
  'C1,P10,2024-02-28,0,private,同名人物,CH'].join('\n')));
 const span=(await csvContactScan(boundary,bound,yes,nop)).history;
 assert.equal(span.years[0].days,3);assert.equal(span.years[0].both,2);
 assert.equal(span.gaps.length,1);assert.equal(span.gaps[0].empty,30);
 assert.equal(span.gaps[0].waiting,0);assert.equal(span.gaps[0].promises,1);
 const samples=await csvGapSources(boundary,bound,span,span.gaps[0],yes,nop);
 assert.deepEqual(samples.map(p=>p.line),[3,5,2,6]);
 assert(!JSON.stringify(span).includes('同日'));
 assert(!csvQuietPledge({reason:'重复编号'})&&!csvQuietPledge({newer:true})&&!csvQuietPledge({later:[{}]}));
 assert(csvQuietPledge({later:[]}));
 const few=await csvInspect(file(header+'\nC1,P1,2024-02-24,1,,未确认类型,CF'));
 const scant=(await csvContactScan(few,bound,yes,nop)).history;
 assert.equal(scant.years.length,0);assert.equal(scant.gaps.length,0);
 const q=data.asks.rows.find(r=>r.line===2);
 assert.deepEqual(q.later.map(r=>r.line),[3,5,4]);
 assert.equal(q.later[2].due,'2024-03-03');
 assert.deepEqual(csvUnmatched(q),['交期']);
 const hits=await csvReviewSources(t,bound,[q,...q.later],yes,nop,true);
 assert.equal(hits[3].value,'单号 T1 我改到明天发货');
 const alone=await csvInspect(file('conv_id,方向,时间,原文,is_group\nA,本人,2025-02-01,我会报价,0\nA,本人,2025-02-02,我会发货,\nA,本人,2025-02-03,我会发货,1'));
 assert.equal(csvRecapBinding(p,alone,keys),null);
 const only=await csvContactScan(alone,[[0,'A']],yes,nop);
 assert.equal(only.stats.usable,1);assert.equal(only.stats.skipped,1);assert.equal(only.stats.groups,1);
 const free=await csvInspect(file(header+'\nC1,P1,2026-02-20,1,private,单号 Q1 样品寄出了吗？,A\nC1,P1,2026-02-21,0,private,单号 Q1 我今天寄样品,B'));
 const trail=(await csvContactScan(free,bound,yes,nop)).asks.rows[0];
 assert.equal(csvReplyState(trail),'有承诺线索');assert(csvStillOpen(trail));assert.equal(trail.later[0].kind,'承诺线索');
 await ui();
}
"""
adapter=env['adapter'].split('async function setup()')[0]+r"""
async function ui(){
 const has=s=>all(content).some(e=>e.textContent.includes(s));
 const tagged=label=>all(content).find(e=>e.tag==='button'&&e['aria-label']===label);
 const first=()=>all(content).find(e=>e.tag==='details'&&e.ontoggle);
 const show=()=>{const card=first();card.open=true;card.ontoggle()};
 localTablesGuide('recap');
 const picker=findEl('input');picker.files=[people,source];await picker.onchange();
 const field=all(content).find(e=>e.type==='search');field.value='合成甲';await click('搜索');
 assert.equal(all(content).filter(e=>e.tag==='details'&&e.ontoggle).length,3);
 show();
 const photo=all(content).find(e=>e.type==='file'&&e.accept?.includes('image/'));
 photo.files=[{stub:'synthetic-photo'}];await photo.onchange();await click('确认这张头像');
 await click('联系前回顾');
 assert(has('联系前回顾 · 可查 10 行')&&findEl('canvas').photo==='synthetic-photo');
 assert(!has('合成甲')&&!has('我改到明天发货'));
 assert(has('有记录 8 天')&&has('改期或取消 · 1'));
 await click('按订单核对 · 3 组');
 assert(!has('T1')&&!has('我改到明天发货'));
 await click('改期或取消 · 1 组');
 const loading=click('查看同单原句');
 await click('所有订单 · 3 组');await loading;
 assert(!has('单号 T1 报价 AUD 20'));
 const lookup=all(content).find(e=>e['aria-label']==='在此人记录中查单号');
 lookup.value='T';lookup.oninput();assert(has('没有完全相同的单号'));
 lookup.value='t1';lookup.oninput();assert(has('没有完全相同的单号'));
 lookup.value='Ｔ１';lookup.oninput();
 await click('查看同单原句');
 assert(has('单号 T1 报价 AUD 20')&&has('单号 T1 我改到明天发货')&&!has('我查一下'));
 await click('收起同单原句');assert(!has('我改到明天发货'));
 await click('改期或取消 · 1 组');await click('提问 · 1');
 assert(has('只看所选单号')&&has('还需核实 · 交期')&&!has('还需核实 · 库存'));
 await click('返回上次查询');
 assert.equal(findEl('button','改期或取消 · 1 组')['aria-pressed'],'true');
 await click('承诺 · 1');assert(has('只看所选单号')&&has('当前 1 条'));
 await click('返回上次查询');await click('收起订单核对');
 await click('跨年核对发言方向');
 await click('双方发言 · 2 个月');
 const reveal=title=>tagged(title).onclick();
 assert(!has('单号 T1 报价 AUD 20'));
 await reveal('2024-02 对方样本');assert(has('单号 T1 报价 AUD 20')&&has('证据表第 3 行'));
 await reveal('2024-02 本人样本');assert(!has('单号 T1 报价 AUD 20')&&has('单号 T1 报价多少'));
 await click('收起月份样本');assert(!has('单号 T1 报价多少'));
 const flight=reveal('2024-02 对方样本');
 await click('仅见对方发言 · 1 个月');await flight;
 assert(!has('单号 T1 报价 AUD 20')&&has('2024-03 · 仅见对方发言'));
 await click('收起跨年核对');
 await click('看历年变化');
 assert(has('2024 年 · 3 天')&&has('同日双方 1 天')&&has('比上年可查日期多 1 天'));
 assert(has('中间有 305 天')&&!has('单号 T1 我改到明天发货'));
 await click('回看 2025-01-02 前后原句');
 assert(has('单号 T1 我改到明天发货')&&has('单号 T2 有现货吗？')&&!has('跨行'));
 await click('至少 180 天');assert(!has('单号 T2 有现货吗？'));
 await click('查看 2024-03-02 及之前的待核提问 · 1');
 assert(has('当前 1 条')&&has('还需核实 · 交期')&&!has('还需核实 · 库存'));
 await click('返回上次查询');
 assert.equal(findEl('button','至少 180 天')['aria-pressed'],'true');
 assert(!has('我改到明天发货'));
 const late=click('回看 2025-01-02 前后原句');
 await click('收起历年变化');await late;
 assert(!has('我改到明天发货')&&!has('中间有 305 天'));
 await click('看历年变化');await click('回看 2025-01-02 前后原句');
 const year=all(content).filter(e=>e.tag==='select').at(-1);year.value='2024';year.onchange();assert(!has('我改到明天发货'));
 assert(has('2024 年 · 有记录 2 个月 · 3 天'));
 await tagged('等对方确认的 · 1').onclick();
 assert(has('还需核实 · 交期'));await click('查看第 2 行及后续');
 assert(has('改期线索 · 交期 · 2024-03-03')&&has('单号 T1 我改到明天发货'));
 show();await click('回顾这段往来');await click('返回上次查询');
 assert(has('还需核实 · 交期'));
 await click('返回上次查询');assert(has('2024 年 · 有记录 2 个月 · 3 天'));
 await click('改期或取消 · 1');assert(has('当前 1 条')&&!has('我查一下'));
 await click('返回上次查询');await click('返回上次查询');
 assert(findEl('span','合成甲')&&field.value==='合成甲');
 show();const pending=click('联系前回顾');await click('停止并清空');await pending;
 assert(!has('有记录 8 天')&&!findEl('canvas'));
 window.dispatchEvent(new Event('secretarypause'));
 localTablesGuide('recap');
 const pages=findEl('input');
 pages.files=[people,file([header,...Array.from({length:10},(_,i)=>
   'C1,P1,2024-'+String(i+1).padStart(2,'0')+'-03,0,private,月份样例'+i+',D'+i)].join('\n'))];
 await pages.onchange();
 all(content).find(e=>e.type==='search').value='合成甲';
 await click('搜索');show();await click('联系前回顾');
 await click('跨年核对发言方向');await click('仅见对方发言 · 10 个月');
 assert(has('第 1 / 2 页')&&!has('月份样例'));
 await click('更早月份');assert(has('第 2 / 2 页'));
 await reveal('2024-02 对方样本');assert(has('月份样例1'));
 await click('较近月份');assert(!has('月份样例1'));
 const abortSample=reveal('2024-10 对方样本');
 window.dispatchEvent(new Event('secretarypause'));await abortSample;
 assert(!has('月份样例9'));
 const series=file([header,
  'C1,P1,2016-01-01,1,private,单号 A3 我会发图纸,Z1',
  'C1,P1,2018-02-02,0,private,收到,Z2',
  'C1,P1,2019-02-02,0,private,去年未提,Z3',
  'C1,P1,2020-03-02,0,private,有现货,Z4',
  'C1,P1,2021-04-02,0,private,可以,Z5',
  'C1,P1,2022-05-02,0,private,今年,Z6',
  'C1,P1,2023-05-02,0,private,最近,Z7'
 ].join('\n'));
 localTablesGuide('recap');
 const next=findEl('input');next.files=[people,series];await next.onchange();
 const search=all(content).find(e=>e.type==='search');search.value='合成甲';await click('搜索');
 show();await click('联系前回顾');await click('看历年变化');
 assert(has('共 6 段')&&!has('2016 年 · 1 天'));
 await click('更早年份');
 assert(has('上年缺可查日期')&&has('2016 年 · 1 天'));
 await click('更早间隔');
 await click('回看 2018-02-02 前后原句');assert(has('单号 A3 我会发图纸'));
 await click('核对 2016-01-01 及之前没有匹配后续的承诺 · 1');
 assert(has('限 2016-01-01')&&has('当前 1 条')&&!has('单号 A3 我会发图纸'));
 await click('查看第 2 行及后续');assert(has('单号 A3 我会发图纸'));
 await click('返回上次查询');
 assert(has('2016 年 · 1 天')&&findEl('button','较近间隔')&&!has('单号 A3 我会发图纸'));
 await click('较近年份');await click('较近间隔');
 assert(!has('2016 年 · 1 天')&&!findEl('button','回看 2018-02-02 前后原句'));
 const pendingRead=click('回看 2023-05-02 前后原句');
 window.dispatchEvent(new Event('secretarypause'));await pendingRead;
 assert(!has('今年')&&!findEl('button','收起前后原句')&&!tool.open);
 location.protocol='https:';location.host='example.invalid';
 localTablesGuide('recap');assert(!findEl('input'));
 await click('试用人物回顾');
 assert(has('虚构示例')&&has('联系前回顾 · 可查 8 行')&&!findEl('input'));
 assert(tagged('我可能要回的 · 1')&&tagged('等对方确认的 · 1'));
 await click('看历年变化');
 assert(has('中间有 397 天')&&has('中间有 37 天')&&!has('S8 我已发图纸'));
 await click('回看 2025-12-30 前后原句');
 assert(has('单号 S8 我已发图纸')&&has('单号 X1 报价多少？'));
 await click('回看 2026-02-10 前后原句');
 assert(!has('S8 我已发图纸')&&has('单号 X1 我改到后天发货')&&has('单号 X2 我查一下'));
 await click('收起前后原句');assert(!has('X2 我查一下'));
 await click('至少 90 天');
 assert(has('中间有 397 天')&&!has('中间有 37 天'));
 await click('至少 30 天');await click('查看 2026-01-03 及之前的待核提问 · 2');
 assert(has('当前 2 条')&&has('还需核实 · 交期')&&has('还需核实 · 库存'));
 await click('返回联系前回顾');
 assert(has('中间有 397 天')&&!has('X2 我查一下'));
 await click('收起历年变化');
 await tagged('我答应过的 · 1').onclick();await click('查看第 2 行及后续');
 assert(has('单号 S8 我已发图纸'));show();
 assert(!findEl('button','起草跟进提醒')&&!all(content).some(e=>e.type==='file'));
 await click('返回联系前回顾');assert(!has('我已发图纸'));
 await tagged('我可能要回的 · 1').onclick();
 assert(has('还需核实 · 库存'));await click('返回联系前回顾');
 window.dispatchEvent(new Event('secretarypause'));assert(!tool.open&&!has('可查 8 行'));
}
run().then(()=>console.log('PASS single-scan contact recap, exact orders, source slices, years, gap provenance, cutoffs, attribution, timeline, scope, avatar, privacy and return navigation')).catch(e=>{console.error(e);process.exitCode=1});
"""
env['run_checks'](checks,adapter)


# Optional two-million-row exercise. Builds a synthetic Blob, never opens a CSV.
if __name__ == '__main__':
    import sys
    if '--scale' in sys.argv:
        import subprocess
        scale = r"""
const assert=require('node:assert/strict');
(async()=>{
 const other=new Blob(['C10,P1,2026-01-07 08:00:00,1,private,我想了解产品\n'.repeat(500),
    'C1,P10,2026-01-07 08:00:00,1,private,我想了解产品\n'.repeat(495)]);
 const blocks=['conv_id,person_id,时间,is_me,chat_type,原文\n'];
 for(let n=0;n<2000;n++){
  const line=(day,side,text)=>'C1,P1,'+day+','+side+',private,单号 T'+n+' '+text+'\n';
  blocks.push(other,line(n===1999?'2025-10-01':'2025-12-31',1,'报价多少？什么时候发货？'),line('2026-01-02',0,'报价 AUD 30'),
   line('2026-01-03',0,'我明天发货'),line('2026-01-04',0,'我改到明天发货'),line('2026-01-04',1,'我今晚发图纸'));
 }
 const blob=new Blob(blocks);
 let read=0;
 const file={name:localSheetNames['证据'],size:blob.size,slice(a,b){const part=blob.slice(a,b);read+=part.size;return part}};
 const t=await csvInspect(file),t0=performance.now(),scope=[[0,'C1'],[1,'P1']];
 read=0;
 const recap=await csvContactScan(t,scope,()=>true,()=>{});
 assert.equal(read,blob.size);
 assert.equal(recap.stats.total,10000);assert.equal(recap.days,5);assert.equal(recap.months.length,3);
 assert.deepEqual(recap.focus,{mine:0,theirs:2000,minePromised:2000,theyPromised:2000,changed:2000});
 const last=recap.asks.rows.at(-1);
 assert.equal(last.line,1999997);assert.equal(last.later.at(-1).line,2000000);
 assert(recap.asks.rows.every(r=>r.later.length===3&&csvReplyState(r)==='部分有同题表述'&&csvUnmatched(r)[0]==='交期'));
 console.log('PASS recap',read,'bytes in one pass',Math.round(performance.now()-t0),'ms');
 read=0;
 assert.equal(recap.orders.length,2000);
 const order=await csvContactOrderRows(t,scope,recap.orders.at(-1),0,()=>true);
 assert.deepEqual(order.map(x=>x.line).sort((a,b)=>a-b),[1999997,1999998,1999999,2000000,2000001]);
 assert(read>0&&read<500);
 console.log('PASS 2000 orders, 5 distinct source rows',read,'bytes');
 read=0;
 const slice=await csvContactSample(t,scope,recap.timeline.find(x=>x.month==='2025-10'),'mine',()=>true,()=>{});
 assert.equal(slice.line,1999997);assert(read>0&&read<160);
 console.log('PASS direct monthly source lookup against 2M rows',read,'bytes');
 assert.equal(recap.history.years.length,2);
 assert.deepEqual(recap.history.years.map(y=>[y.days,y.both]),[[3,1],[2,0]]);
 const gap=recap.history.gaps[0];assert.equal(gap.empty,90);
 assert.equal(gap.waiting,1);assert.equal(gap.promises,0);
 read=0;
 const ends=await csvGapSources(t,scope,recap.history,gap,()=>true,()=>{});
 assert.equal(read,blob.size);
 assert.deepEqual(ends.map(e=>e.line),[1999997,997]);
 console.log('PASS yearly view and two endpoints',read,'bytes in one recheck');
 const hits=await csvReviewSources(t,scope,[last,...last.later],()=>true,()=>{},true);
 assert.equal(hits[3].value,'单号 T1999 我改到明天发货');
 console.log('PASS last group',hits.map(x=>x.line),'total',Math.round(performance.now()-t0),'ms');
 let live=true;read=0;
 const stopped=await csvContactScan(t,scope,()=>live,()=>{live=false});
 assert(stopped===null&&read<blob.size);
 console.log('PASS stopped after',read,'bytes');
})().catch(err=>{console.error(err);process.exitCode=1})
"""
        subprocess.run([env['node'], '--max-old-space-size=128', '-'],
                       input=env['panel']+scale, encoding='utf-8', check=True)
