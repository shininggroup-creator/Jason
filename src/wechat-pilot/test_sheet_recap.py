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
 const year=all(content).filter(e=>e.tag==='select').at(-1);year.value='2024';year.onchange();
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
 location.protocol='https:';location.host='example.invalid';
 localTablesGuide('recap');assert(!findEl('input'));
 await click('试用人物回顾');
 assert(has('虚构示例')&&has('联系前回顾 · 可查 8 行')&&!findEl('input'));
 assert(tagged('我可能要回的 · 1')&&tagged('等对方确认的 · 1'));
 await tagged('我答应过的 · 1').onclick();await click('查看第 2 行及后续');
 assert(has('单号 S8 我已发图纸'));show();
 assert(!findEl('button','起草跟进提醒')&&!all(content).some(e=>e.type==='file'));
 await click('返回联系前回顾');assert(!has('我已发图纸'));
 await tagged('我可能要回的 · 1').onclick();
 assert(has('还需核实 · 库存'));await click('返回联系前回顾');
 window.dispatchEvent(new Event('secretarypause'));assert(!tool.open&&!has('可查 8 行'));
}
run().then(()=>console.log('PASS single-scan contact recap, attribution, timeline, scope, avatar, privacy and return navigation')).catch(e=>{console.error(e);process.exitCode=1});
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
  blocks.push(other,line('2025-12-31',1,'报价多少？什么时候发货？'),line('2026-01-02',0,'报价 AUD 30'),
   line('2026-01-03',0,'我明天发货'),line('2026-01-04',0,'我改到明天发货'),line('2026-01-04',1,'我今晚发图纸'));
 }
 const blob=new Blob(blocks);
 let read=0;
 const file={name:localSheetNames['证据'],size:blob.size,slice(a,b){const part=blob.slice(a,b);read+=part.size;return part}};
 const t=await csvInspect(file),t0=performance.now(),scope=[[0,'C1'],[1,'P1']];
 read=0;
 const recap=await csvContactScan(t,scope,()=>true,()=>{});
 assert.equal(read,blob.size);
 assert.equal(recap.stats.total,10000);assert.equal(recap.days,4);assert.equal(recap.months.length,2);
 assert.deepEqual(recap.focus,{mine:0,theirs:2000,minePromised:2000,theyPromised:2000,changed:2000});
 const last=recap.asks.rows.at(-1);
 assert.equal(last.line,1999997);assert.equal(last.later.at(-1).line,2000000);
 assert(recap.asks.rows.every(r=>r.later.length===3&&csvReplyState(r)==='部分有同题表述'&&csvUnmatched(r)[0]==='交期'));
 console.log('PASS recap',read,'bytes in one pass',Math.round(performance.now()-t0),'ms');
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
