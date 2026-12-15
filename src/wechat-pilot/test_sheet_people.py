"""Fictional monthly contact cohorts, exact source recall, and archive navigation."""
from pathlib import Path
import runpy
import sys

env=runpy.run_path(str(Path(__file__).with_name('test_sheet_panel.py')))
adapter=env['adapter'].split('async function setup()')[0]
checks=r"""
const assert=require('node:assert/strict');
const file=(rows,name='证据')=>Object.assign(new Blob([rows.join('\r\n')]),{name:localSheetNames[name]});
const rows=[
 'conv_id,person_id,时间,is_me,chat_type,原文',
 'A,P1,2024-01-19,1,private,旧记录',
 'B,P2,2024-12-24,1,private,我在开会',
 'A,P1,2025-01-31,1,private,我在做报价',
 'A,P1,2025-01-31,0,private,请核对',
 'A,P1,2025-01-31,1,private,我在做报价',
 'A,P1,2025-01-01,0,private,"普通\n多行"',
 'B,P2,2025-01-08,0,private,我在加班',
 'C,P3,2025-01-12,0,private,仅一次',
 'D,P4,2024-12-02,0,private,上月可见',
 'D,P4,2025-02-01,1,private,此后表述',
 'A,P9,2025-01-31,0,private,同会话不同人物',
 'G@chatroom,P4,2025-01-05,1,private,群聊内容',
 'E,P5,2025-01-05,1,group,群聊内容',
 'E,P5,2025-01-05,1,,没有类型',
 'F,P6,2025-01-05,1,private,今天开工',
 'F,P6,2024-12-11,0,private,验证码',
 'G,P7,2025-01,0,private,精度不足',
 'G,P7,2024-12-25,1,private,上次记录',
 'H,,2025-01-05,0,private,缺编号',
 'A,P1,2024-02-29,0,private,上次最新记录',
 'B,P2,2024-12-31,1,private,再联系',
 'B,P2,2025-01-07,1,private,我没做报价',
 'J,P8,2025-01-01,?,private,方向不明'
];
const people=file(['conv_id,person_id,称呼','A,P1,示例同名','B,P2,示例同名','A,P9,示例其他','C,P3,重复','C,P3,重复'],'人物');
const yes=()=>true,nop=()=>{};
const source=file(rows);
const scan=async(arr=rows,bound=null,month='2025-01',today='2025-02-28')=>csvMonthPeople(await csvInspect(file(arr)),bound,month,yes,nop,today);
const has=text=>all(content).some(e=>e.textContent.includes(text));
async function run(){
 const now='2026-01-05';
 for(const [q,ym] of [['这个月我跟谁聊得多？','2026-01'],['上个月与谁往来','2025-12'],['二〇二五年十一月，和谁联系过？','2025-11'],
  ['二零二五年 十月我跟谁有往来','2025-10'],['2025年一月跟谁聊过','2025-01'],['２０２４-2 与谁有联系','2024-02'],
  ['下个月和谁联系过',null],['这个月和谁聊过再发消息',null],['2025年一月和示例同名聊过',null]])
  assert.equal(csvPeopleCommand(q,now),ym,q);
 const t=await csvInspect(source),data=await scan();
 assert.equal(data.previous,'2024-12');
 const [a,b]=data.people;
 assert.equal(a.no,2);assert.equal(b.no,1);
 const get=no=>data.people.find(p=>p.no===no);
 const p=get(1);
 assert.equal(csvDayCount(0x7fffffff),31);
 assert.deepEqual(['current','mine','theirs','work','prior'].map(k=>csvDayCount(p[k])),[2,1,2,1,0]);
 assert.equal(csvDayCount(p.mine&p.theirs),1);
 assert(p.tags.includes('隔月再见')&&p.tags.includes('双方发言'));
 assert(a.tags.includes('连续两月')&&a.tags.includes('双方发言')&&!a.tags.includes('我提过工作'));
 assert(!/旧记录|P1|加班|多行|工作室|验证码|做报价/.test(JSON.stringify(data.people)));
 assert.deepEqual(Array.from(data.counts.values()),[5,2,1,1,1,2,1,2,1,2,0]);
 for(const extra of ['C,P3,2025-01-11,?,private,未知方向','C,P3,2025-01,1,private,月份行']){
  const review=await scan([rows[0],'C,P3,2025-01-05,0,private,样本',extra]);
  assert.equal(review.counts.get('仅见对方发言'),0);assert.equal(review.counts.get('日期或方向待核'),1);
 }
 const separate=await scan([rows[0],'C,P3,2025-01-05,0,private,样本','C,P4,2025-01-06,1,private,另一方',
     'C,P3,2025-01-05,1,group,忽略','C,P3,2025-01-05,1,private,[语音消息]']);
 assert.equal(separate.counts.get('仅见对方发言'),1);assert.equal(separate.counts.get('仅见本人发言'),1);
 assert.equal(separate.counts.get('双方发言'),0);
 assert.equal(data.stats.group,2);assert.equal(data.stats.noKey,1);assert.equal(data.stats.uncertain,4);
 const samples=await csvPeopleSources(t,data,p,yes,nop);
 assert.deepEqual(samples.map(h=>h.line),[22,4,5]);
 assert.equal(samples[1].work,true);assert.equal(samples[0].value,'上次最新记录');
 assert.deepEqual((await csvPeopleSources(t,data,a,yes,nop)).map(h=>h.line),[23,24,9]);
 assert.equal(await csvPeopleSources(t,data,p,()=>false,nop),null);
 for(const [from,to] of [['我在做报价','我在跟进客户'],['A,P1','A,P9'],['请核对','验证码'],['上次最新记录','上次其他记录'],['private','group']]){
  const altered=await csvInspect(file(rows.map(x=>x.replace(from,to))));
  await assert.rejects(csvPeopleSources(altered,data,p,yes,nop),SheetFault);
 }
 const extra=rows.map((v,i)=>v+','+(i?'unused':'password'));
 const more=await scan(extra);
 const clean=await csvInspect(file(extra.map(x=>x.replace('unused','ignored'))));
 assert.deepEqual((await csvPeopleSources(clean,more,more.people[1],yes,nop)).map(e=>e.line),[22,4,5]);
 const limited=await scan(rows,[[0,'A'],[1,'P1']]);
 assert.equal(limited.people.length,1);
 assert(!limited.hasPrior&&!limited.people[0].tags.includes('隔月再见'));
 const missed=await scan([rows[0],rows[2]]);
 assert(!missed.hasCurrent&&!missed.counts.get('仅见上月'));
 const missing=await scan([rows[0],rows[2],rows[3]],null,'2025-01','2025-01-01');
 assert(!missing.hasCurrent&&!missing.counts.get('仅见上月'));
 await assert.rejects(scan(rows,null,'2025-03'),SheetFault);
 await assert.rejects(scan(['conv_id,person_id,人物编号,时间,is_me,原文']),SheetFault);
 await assert.rejects(scan(['时间,方向,原文','2025-01-05,我,单行']),SheetFault);
 assert.equal(await csvMonthPeople(t,null,'2025-01',()=>false,nop),null);
 await ui();
}
async function ui(){
 dispatch('2025年13月与谁往来');assert(!tool.open&&statusLine.textContent.includes('有效月份'));
 dispatch('2025年1月跟谁聊过？');const first=findEl('input');first.files=[source,people];await first.onchange();
 assert(has('2025-01 往来')&&!has('示例同名')&&!has('本月提到什么'));
 await click('查看所有月份');assert(has('本月提到什么'));
 window.dispatchEvent(new Event('secretarypause'));
 localTablesGuide('month');
 const pick=findEl('input');pick.files=[source,people];await pick.onchange();
 const select=()=>all(content).filter(e=>e.tag==='select').at(-1);
 const choice=select();choice.value='2025-01';choice.onchange();
 await click('本月与谁往来');
 assert(has('本月 5 组')&&has('双方发言 2 组')&&!has('示例同名')&&!has('请核对'));
 await click('仅见本人发言');assert(has('仅见本人发言 · 1 组')&&!has('仅一次'));
 await click('仅见对方发言');assert(has('仅见对方发言 · 2 组'));
 await click('本月有记录');
 await click('显示本页称呼');
 assert.equal(all(content).filter(e=>e.textContent==='示例同名').length,2);
 assert(has('称呼待核')&&!has('重复'));
 await click('隔月再见');assert(!has('示例同名')&&has('同日都有 1 天'));
 await click('核对档案 1 的日期');assert(!has('请核对')&&!has('旧记录')&&has('查看第 5 行原句'));
 await click('查看第 5 行原句');assert(has('请核对')&&!has('上次最新记录'));
 await click('收起第 5 行原句');assert(!has('请核对'));
 await click('回顾档案 1');assert(has('联系前回顾 · 可查 6 行')&&!has('同会话不同人物'));
 await click('返回上次查询');assert(has('隔月再见 · 1 组')&&!has('查看第 5 行原句'));
 await click('仅见上月');await click('回顾档案 4');
 assert.equal(select().value,'2024');
 await click('返回上次查询');await click('返回月报');assert.equal(select().value,'2025-01');
 pick.files=[file([rows[0],...Array.from({length:9},(_,i)=>'C'+i+',P'+i+',2025-01-30,0,private,同名')])];await pick.onchange();
 await click('本月与谁往来');assert(has('不判断中断或减少'));
 await click('下一页档案');assert(has('第 2 / 2 页'));
 await click('回顾档案 8');await click('返回上次查询');assert(has('第 2 / 2 页'));
 const abort=click('核对档案 8 的日期');window.dispatchEvent(new Event('secretarypause'));await abort;
 assert(!tool.open&&!has('查看第 9 行原句'));
 location.protocol='https:';location.host='example.invalid';
 dispatch('本月与谁往来');assert(!findEl('input'));
 await localTablesGuide('monthDemo');await click('本月与谁往来');
 assert(has('本月 3 组')&&has('双方发言 3 组')&&!findEl('input'));
 await click('显示本页称呼');assert(has('示例小林'));
 await click('我提过工作');assert(!has('示例小林'));
 await click('回顾档案 1');await click('返回本月往来');assert(has('我提过工作 · 1 组'));
 await click('仅见上月');assert(has('档案 4'));
 await click('返回月报');assert(has('本月提到什么')&&!findEl('input')&&!findEl('button','起草跟进提醒'));
}
run().then(()=>console.log('PASS contact days, separate identities, missing dates, same day, source changes, example and selection restoration')).catch(e=>{console.error(e);process.exitCode=1});
"""
html=env['html']
a=html.index(' const peopleMonth=csvPeopleCommand(q);')
b=html.index(" if(q==='本机月报')",a)
env['run_checks'](adapter,'function dispatch(q){'+html[a:b]+'}'+checks)

if '--scale' in sys.argv:
    import subprocess
    scale=r"""
const assert=require('node:assert/strict');
(async()=>{
 const block=new Blob(['G@chatroom,P1,2025-01-01,0,group,群聊\n'.repeat(1000)]);
 const direct=Array.from({length:5000},(_,i)=>'C'+i+',P'+i+',');
 const make=(date,side,value)=>new Blob([direct.map(s=>s+date+','+side+',private,'+value+'\n').join('')]);
 const tx=make('2025-01-31',1,'我在做报价'),rx=make('2025-01-31',0,'我已确认'),prior=make('2024-12-31',1,'再聊');
 const raw=new Blob(['conv_id,person_id,时间,is_me,chat_type,原文\n',...Array(1600).fill(block),...Array(40).fill(tx),...Array(39).fill(rx),prior]);
 let bytes=0;
 const t=await csvInspect({name:localSheetNames['证据'],size:raw.size,slice(a,b){const p=raw.slice(a,b);bytes+=p.size;return p}});
 const start=performance.now();bytes=0;
 const data=await csvMonthPeople(t,null,'2025-01',()=>true,()=>{},'2025-02-01');
 assert.equal(bytes,raw.size);
 assert.equal(data.stats.read,2000000);assert.equal(data.stats.group,1600000);
 assert.equal(data.people.length,5000);
 assert.equal(data.counts.get('双方发言'),5000);assert.equal(data.counts.get('连续两月'),5000);
 assert(data.people.every(x=>csvDayCount(x.work)===1&&csvDayCount(x.current)===1));
 console.log('PASS monthly contact counts: one pass, 2M rows, 1.6M group rows excluded, 5000 profiles,',Math.round(performance.now()-start),'ms');
 let live=true;bytes=0;
 const stopped=await csvMonthPeople(t,null,'2025-01',()=>live,()=>{live=false},'2025-02-01');
 assert(stopped===null&&bytes<raw.size);console.log('PASS cancelled after',bytes,'bytes');
})().catch(e=>{console.error(e);process.exitCode=1});
"""
    subprocess.run([env['node'],'--max-old-space-size=128','-'],input=env['panel']+scale,encoding='utf-8',check=True)
