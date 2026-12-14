"""Review first-person statements across years using only synthetic Blob data."""
from pathlib import Path
import runpy

env=runpy.run_path(str(Path(__file__).with_name('test_sheet_panel.py')))
checks=r"""
const assert=require('node:assert/strict');
const file=s=>Object.assign(new Blob([s]),{name:localSheetNames['证据']});
const header='conv_id,person_id,时间,is_me,chat_type,原文,msg_id';
const rows=[
 header,
 'C1,P1,2026-02-04,1,private,我不想开一家工作室了,M1',
 'C1,P1,2023-04-15,1,private,我想开一家工作室,M2',
 'C2,P2,2025-05-01,1,private,我的目标是开一家工作室。,M3',
 'C2,P2,2025-05-01,1,private,我计划开一家工作室,M4',
 'C2,P2,2025-05-01,1,private,我决定不再开一家工作室,M5',
 'C1,P1,2022-05-02,1,,我更喜欢周末陪家人,M6',
 'C1,P1,2023-04-01,1,private,我以前想周末陪家人,M7',
 'C1,P1,2024-01-01,1,private,我实现了周末陪家人的愿望,M8',
 'C1,P1,2025-01-01,0,private,我希望周末陪家人,M9',
 'C1,P1,2026-01-21,?,private,我喜欢周末陪家人,M10',
 'C1,P1,2026-01-21,1,group,我喜欢周末陪家人,M11',
 'G@chatroom,P2,2026-01-21,1,private,我喜欢周末陪家人,M12',
 'C2,P2,2025-05,1,private,我希望开一家工作室,M13',
 'C1,P1,2026-01-01,1,private,我想学习钢琴,M14',
 'C1,P1,2026-01-02,1,private,我想开店,M14',
 'C1,P1,2026-01-02,1,private,我想学习密码,M16',
 'C1,P1,2026-01-02,1,private,"我想学习\n读书",M17',
 'C1,P1,2026-02-29,1,private,我想学习绘画,M18',
 'C1,P1,2026-01-03,1,private,我想开一家工作室吗,M19'
];
const source=file(rows.join('\r\n'));
const yes=()=>true,nop=()=>{};
async function run(){
 for(const raw of ['我想他会喜欢工作','她想开店','我想创业吗？','我想创业吗','我想开店，可惜没钱','我想开店但是算了','我希望不要搬家',
  '我想如果能创业','我想知道价格','我想问下时间','我想起我的家人','我希望你去创业','我想创业或者退休','我想创业\n','我想看“开店”','我想学习验证码','我想去'+('玩'.repeat(60))])
  assert.equal(csvIdeaParse(raw),null,raw);
 assert.equal(csvIdeaParse('我不再喜欢早起了').key,'早起');
 assert.equal(csvIdeaParse('我的计划是学日语').kind,'目标');
 assert.equal(csvIdeaParse('我以前喜欢早起').kind,'回忆');
 assert.equal(csvIdeaParse('我想要开店').key,'开店');
 assert.equal(csvIdeaParse('我决定不再开店').kind,'否定或放弃');
 const t=await csvInspect(source);
 const scan=(scope=null,q='',live=yes)=>csvIdeas(t,scope,q,live,nop);
 const data=await scan(),{groups,stats}=data;
 assert.equal(groups.length,2);assert.equal(stats.total,19);
 assert.deepEqual([stats.其他,stats.未知,stats.held,stats.groups,stats.undated,stats.blocked,stats.untyped],[1,1,1,2,2,2,1]);
 const [work,family]=groups;
 assert.equal(work.topic,'创业经营');assert.equal(family.topic,'家庭时间');
 assert(work.sameDay&&work.turn&&!family.sameDay&&!family.turn);
 assert.deepEqual([work.days,work.years,work.first,work.last],[2,2,'2023-04-15','2026-02-04']);
 assert.deepEqual(work.items.map(e=>e.line),[3,4,5,6,2]);
 assert.deepEqual(family.kinds,['偏好','回忆','自述实现']);
 assert.deepEqual([family.days,family.years],[1,1]);
 assert(!/周末|家人|工作室|原文|M14|P1|C1|密码/.test(JSON.stringify(data)));
 assert.equal((await scan([[0,'C1']],'开 工作')).groups[0].years,1);
 assert.equal((await scan(null,'喜欢')).groups.length,0);
 assert.equal((await scan(null,'周末')).groups[0].days,1);
 assert.equal(await scan(null,'',()=>false),null);
 await assert.rejects(scan(null,'验证码'),SheetFault);
 for(const h of ['时间,方向,摘要','时间,原文','方向,原文','时间,方向,is_me,原文']){
  const bad=await csvInspect(file(h+'\n'));
  await assert.rejects(csvIdeas(bad,null,'',yes,nop),SheetFault);
 }
 const read=(items,live=yes,scope=null)=>csvIdeaSources(t,scope,items,live,nop);
 const hits=await read(work.items);
 assert.equal(hits[0].value,'我想开一家工作室');assert.equal(hits.at(-1).value,'我不想开一家工作室了');
 assert.equal(hits[1].keys.人物编号,'P2');
 assert.equal(await read(work.items,()=>false),null);
 await assert.rejects(read(work.items,yes,[[0,'C1']]),SheetFault);
 await assert.rejects(read([work.items[0],family.items[0]]),SheetFault);
 await assert.rejects(read([{...work.items[0],date:'2026-01-01'}]),SheetFault);
 await assert.rejects(read([{...work.items[0],line:99}]),SheetFault);
 await assert.rejects(read([...work.items,...family.items]),SheetFault);
 const many=await csvInspect(file('时间,is_me,原文\n'+'2025-01-01,1,我想开店\n'.repeat(50001)));
 await assert.rejects(csvIdeas(many,null,'',yes,nop),/超过五万/);
 await ui();
}
"""
adapter=env['adapter'].split('async function setup()')[0]+r"""
async function ui(){
 const has=s=>all(content).some(e=>String(e.textContent).includes(s));
 const select=()=>all(content).filter(e=>e.tag==='select').at(-1);
 const show=()=>{const c=all(content).find(e=>e.tag==='details'&&e.ontoggle);c.open=true;c.ontoggle()};
 localTablesGuide('ideas');
 const picker=findEl('input');picker.files=[source];await picker.onchange();
 assert(has('长期想法 · 2 组')&&!has('工作室')&&!has('周末'));
 await click('显示本页短语');assert(has('开一家工作室')&&has('周末陪家人')&&!has('我想开一家工作室'));
 await click('隐藏本页短语');assert(!has('工作室')&&!has('周末'));
 await click('正反说法');assert(has('正反说法 · 1 组')&&has('同日多种说法'));
 select().value='2025';select().onchange();
 await click('核对想法 1 的原句');assert(has('我不想开一家工作室了')&&has('2023-04-15 · 目标'));
 show();await click('联系前回顾');await click('返回上次查询');
 assert(has('我不想开一家工作室了'));
 await click('返回想法列表');assert.equal(select().value,'2025');assert(has('正反说法 · 1 组'));
 const q=all(content).find(e=>e.type==='search');q.value='家人';q.oninput();await click('长期想法');
 assert(has('长期想法 · 1 组')&&has('家庭时间')&&!has('周末'));
 const pending=click('核对想法 1 的原句');await click('停止并清空');await pending;
 assert(!has('周末')&&!has('家庭时间'));
 const pages=['时间,is_me,原文'];
 for(let i=0;i<8;i++)pages.push('2020-01-01,1,我想学习手艺'+i);
 for(let i=1;i<8;i++)pages.push('2024-04-0'+i+',1,我想学习手艺0');
 picker.files=[file(pages.join('\n'))];await picker.onchange();
 await click('下一页记录');assert(has('想法 8'));await click('上一页记录');
 await click('核对想法 1 的原句');assert(has('本页 6 条'));
 await click('下一页记录');assert(has('本页 2 条')&&has('2024-04-07 · 目标'));
 await click('返回想法列表');assert(!has('手艺'));
 window.dispatchEvent(new Event('secretarypause'));assert(!tool.open);
 location.protocol='https:';location.host='example.invalid';
 localTablesGuide('ideas');assert(!findEl('input'));await click('试用长期想法');
 assert(has('虚构示例')&&has('长期想法 · 3 组')&&!findEl('input'));
 await click('跨年提过');assert(has('跨年提过 · 1 组'));
 await click('核对想法 1 的原句');assert(has('我决定不再开一家工作室'));
 show();assert(!findEl('button','起草跟进提醒'));
 await click('返回想法列表');await click('自述实现');assert(has('自述实现 · 1 组'));
 await click('核对想法 2 的原句');assert(has('学会游泳')&&!has('工作室'));
 window.dispatchEvent(new Event('pagehide'));assert(!tool.open&&!has('游泳'));
}
run().then(()=>console.log('PASS ideas, dates, contrary statements, duplicate exclusion, local-only evidence, navigation and cancellation')).catch(e=>{console.error(e);process.exitCode=1});
"""
env['run_checks'](checks,adapter)

if __name__=='__main__':
    import sys
    if '--scale' in sys.argv:
        import subprocess
        scale=r"""
const assert=require('node:assert/strict');
(async()=>{
 const blocks=['时间,is_me,原文\n'];
 const filler=new Blob(['2022-02-01,0,我想创业\n'.repeat(499),'2023-03-02,1,我发了报价\n'.repeat(498)]);
 for(let n=0;n<2000;n++)blocks.push(filler,'2021-08-04,1,我想学习手艺'+n+'\n',
  '2024-06-06,1,我一直想学习手艺'+n+'\n','2026-06-02,1,我不想学习手艺'+n+'了\n');
 const blob=new Blob(blocks);
 let read=0;
 const t=await csvInspect({name:localSheetNames['证据'],size:blob.size,slice(a,b){const p=blob.slice(a,b);read+=p.size;return p}});
 read=0;
 const start=performance.now(),yes=()=>true,nop=()=>{};
 const data=await csvIdeas(t,null,'',yes,nop);
 assert.equal(read,blob.size);assert.equal(data.stats.total,2000000);
 assert.equal(data.groups.length,2000);assert(data.groups.every(g=>g.days===2&&g.years===2&&g.turn));
 console.log('PASS single pass',read,'bytes',Math.round(performance.now()-start),'ms');
 const hits=await csvIdeaSources(t,null,data.groups.at(-1).items,yes,nop);
 assert.equal(hits[2].line,2000001);assert.equal(hits[2].value,'我不想学习手艺1999了');
 console.log('PASS last row',hits[2].line,'total',Math.round(performance.now()-start),'ms');
 let live=true;read=0;
 assert.equal(await csvIdeas(t,null,'',()=>live,()=>{live=false}),null);
 assert(read<blob.size);console.log('PASS cancel after',read,'bytes');
})().catch(e=>{console.error(e);process.exitCode=1})
"""
        subprocess.run([env['node'],'--max-old-space-size=128','-'],
                       input=env['panel']+scale,encoding='utf-8',check=True)
