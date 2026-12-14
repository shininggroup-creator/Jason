"""Only synthetic CSV. Verify month counts, sender filters and the path back to matching cells."""
from pathlib import Path
import runpy

env=runpy.run_path(str(Path(__file__).with_name('test_sheet_panel.py')))
checks=r"""
const assert=require('node:assert/strict');
const file=(s)=>Object.assign(new Blob([s]),{name:localSheetNames['证据']});
const data=file([
 'conv_id,时间,is_me,原文,摘要',
 'C1,2023年12月,1,交付 旧版,交付 旧版',
 'C1,2024-02-29T23:20:00-08:00,1,"交付\n新稿",交付 新稿',
 'C1,2024-02-01,0,,交付 来信',
 'C1,2024-02-05,1,交付 验证码,交付 已过滤',
 'C1,2024-02-30,0,交付 日期异常,',
 'C1,2024-02-09,?,交付 方向不明,',
 'C1,2024-03-01,1,新稿,交付',
 'C10,2024-02-08,1,交付 别人,',
 'C10,,1,交付 无日期,',
 'C10,2024-02-01,1,休息,'
].join('\r\n'));
const yes=()=>true,nop=()=>{};
async function run(){
 const t=await csvInspect(data),scope=[[0,'C1']];
 const review=(term='交付',bound=null,live=yes,col='texts')=>csvTopicStats(t,col,term,bound,live,nop);
 const stats=await review();
 assert.deepEqual(stats,{total:8,held:1,summary:2,undated:{month:'unknown',全部:2,本人:1,其他:1,未知:0,summary:0},
  months:[
   {month:'2024-03',全部:1,本人:1,其他:0,未知:0,summary:1,gap:0},
   {month:'2024-02',全部:4,本人:2,其他:1,未知:1,summary:1,gap:0},
   {month:'2023-12',全部:1,本人:1,其他:0,未知:0,summary:0,gap:1}]});
 assert(!/交付|旧版|新稿|C1/.test(JSON.stringify(stats)));
 assert.equal((await review('交付 新稿')).total,1);
 assert.equal((await review('交付',null,yes,'3')).total,6);
 assert.equal((await review('不存在')).total,0);
 assert.equal(await review('交付',null,()=>false),null);
 const scoped=await review('交付',scope);
 assert.equal(scoped.total,6);assert.equal(scoped.months[1]['本人'],1);
 async function open(period,side,bound=null,word='交付',col='texts'){
  const items=[];
  for await(const p of csvPages(t,col,word,bound,yes,nop,4,period,null,null,side))items.push(...p.batch);
  return items;
 }
 for(const [summary,bound] of [[stats,null],[scoped,scope]]){
  for(const item of [...summary.months,summary.undated])for(const side of csvSides){
   const hits=await open(item.month,side,bound);
   assert.equal(hits.length,item[side]);
   assert(hits.every(h=>(side==='全部'||h.side===side)&&(!bound||h.keys['会话编号']==='C1')));
  }
 }
 assert.equal((await open('2024-02','其他'))[0].value,'交付 来信');
 assert.equal((await open('2024-02','未知'))[0].line,8);
 for(const bad of [review(' '),review('验证码'),review('交付',null,yes,'0'),
     open('2024-13','全部'),open('2024-12-01','全部'),open('','全部'),open('2024-02','不明'),
     open('2024-02','全部',scope,''),open('unknown','全部',scope,'交付','1'),
     open('2024-02',''),csvTopicStats(await csvInspect(file('原文,摘要\na,b')),'texts','a',null,yes,nop),
     csvTopicStats(await csvInspect(file('日期,原文\n2024-02,a\n2024-03')),'1','a',null,yes,nop)]){
  await assert.rejects(bad,SheetFault);
 }
 const noSender=await csvInspect(file('时间,原文\n2024年2月,测试'));
 assert.equal((await csvTopicStats(noSender,'1','测试',null,yes,nop)).months[0]['未知'],1);
 await ui();
}
"""
adapter=env['adapter'].split('async function setup()')[0]+r"""
async function ui(){
 localTablesGuide();
 const input=findEl('input');input.files=[data];await input.onchange();
 const field=all(content).find(e=>e.type==='search');
 const menus=()=>all(content).filter(e=>e.tag==='select');
 const label=s=>all(content).some(e=>e.textContent.includes(s));
 field.value='交付';await click('逐月查词');
 assert(label('命中 8 行')&&label('中间 1 个月')&&!label('来信'));
 let side=menus()[2];side.value='其他';side.onchange();
 assert(findEl('button','2024-03').disabled);
 await click('2024-02');
 assert(field.readOnly&&menus()[1].disabled&&findEl('button','逐月查词').hidden);
 assert(findEl('span','交付 来信')&&!label('新稿'));
 await click('返回上次查询');assert.equal(menus()[2].value,'其他');assert(!field.readOnly);
 await click('日期待核对');assert(findEl('span','交付 日期异常')&&!label('无日期'));
 await click('返回上次查询');await click('停止并清空');
 assert(!field.value&&!findEl('meter')&&!menus()[1].disabled);
 field.value='交付';await click('逐月查词');
 side=menus()[2];side.value='本人';side.onchange();await click('2024-02');
 const row=all(content).find(e=>e.tag==='details'&&e.ontoggle);row.open=true;row.ontoggle();
 await click('回顾这段往来');await click('返回上次查询');
 assert(label('新稿')&&!label('来信')&&field.readOnly);
 await click('返回上次查询');assert.equal(menus()[2].value,'本人');
 input.files=[file('时间,原文\n'+Array.from({length:14},(_,i)=>(2010+i)+'-02,进展').join('\n'))];
 await input.onchange();
 const search=all(content).find(e=>e.type==='search');search.value='进展';
 await click('逐月查词');assert(findEl('button','2023-02')&&!findEl('button','2010-02'));
 await click('更早月份');await click('2010-02');await click('返回上次查询');
 assert(findEl('button','较近月份')&&findEl('button','2010-02'));
 const interrupted=click('逐月查词');await click('停止并清空');await interrupted;
 assert(!findEl('meter')&&!search.value);
 window.dispatchEvent(new Event('secretarypause'));assert(!tool.open&&!findEl('input'));
}
run().then(()=>console.log('PASS monthly topic counts, scope, sender, invalid dates, cross-year gaps and navigation')).catch(e=>{console.error(e);process.exitCode=1});
"""
env['run_checks'](checks,adapter)
