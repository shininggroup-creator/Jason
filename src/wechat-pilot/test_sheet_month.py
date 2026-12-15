"""Monthly overview and follow-through. All observations are synthetic."""
from pathlib import Path
import runpy

env=runpy.run_path(str(Path(__file__).with_name('test_sheet_panel.py')))
checks=r"""
const assert=require('node:assert/strict');
const file=(text,name='证据')=>Object.assign(new Blob([text]),{name:localSheetNames[name]});
const monthly=file('月份,数量,摘要\n2024-01,11,虚构说明\n2024-02,1,测试\n2024-12,17,旧\n2024-12,23,新\n2025-01,27,待核\n2024-04,未知,待核\n2024-05-06,9,按天\n错,12,日期','月度');
const header='conv_id,person_id,时间,is_me,chat_type,原文,msg_id';
const rows=[
 header,
 'C1,P1,2024-01-09,1,private,我在开会,X1',
 'C1,P1,2024-12-28,1,private,我今天在准备合同,X2',
 'C1,P1,2025-01-09,1,private,我今天在开会,X3',
 'C1,P1,2025-01-09,1,private,我最近在跑客户,X4',
 'C2,P2,2025-01-01,1,private,我今天交付了项目,X5',
 'C1,P1,2025-01-25,1,private,我失眠了,X6',
 'C1,P1,2025-01-03,1,private,我最近压力很大,X7',
 'C1,P1,2025-01-03,1,private,我感冒了,X8',
 'C1,P1,2025-01-03,1,private,我想开一家工作室,X9',
 'C1,P1,2025-01-03,1,,我决定不再开一家工作室,X10',
 'C1,P1,2025-01-04,1,private,单号 AB3 我明天发货,X11',
 'C1,P1,2025-01-05,1,private,单号 AB3 我改到后天发货,X12',
 'C1,P1,2025-01-06,1,private,我已收到货款 AUD 85,X13',
 'C2,P2,2025-01-07,1,private,我已付成本 AUD 30,X14',
 'C2,P2,2025-01,1,private,报价 USD 75,X15',
 'C2,P2,2025-01-08,1,private,我正在陪家人,X16',
 'C1,P1,2025-01-09,1,private,我项目延期了,X17',
 'C1,P1,2025-01-09,1,private,我今天在开会,SAME',
 'C1,P1,2024-12-01,1,private,我在开会,SAME',
 'C1,P1,2025-01-03,1,private,验证码,X20',
 'G@chatroom,P2,2025-01-02,1,private,我在开会,X21',
 'G,P2,2025-01-02,1,group,我已收款 AUD 6,X22',
 'C1,P1,2025-01-02,?,private,我在开会,X23',
 'C1,P1,2025-01-02,0,private,我今天在开会,X24',
 'C1,P1,2024-09-01,0,private,我今天在开会,X25',
 'C1,P1,2025-02-29,1,private,我今天在开会,X26',
 'C1,P1,2024-12-20,1,private,我已收款 AUD 2,X27',
 'C1,P1,2025-01-07,1,private,"我想去旅游\n换行",X28',
 'C1,P1,2025-01-27,1,private,我在加班,X29'
];
const source=file(rows.join('\r\n'));
const yes=()=>true,nop=()=>{};
async function run(){
 for(const bad of ['我今天没开会','他说我感冒了','我想问你最近好吗','我很开心吗？','我以前感冒了','如果我在开会','我很开心但是','我没感冒','我不想知道','我差点交付了项目','我计划明天开会吗','我很担心你','我最近睡不着怎么办','我明天去跑步'])
  assert.equal(csvMonthCue(bad,true),null,bad);
 assert.equal(csvMonthCue('我在做报价',false).topic,'工作推进');
 assert.equal(csvMonthCue('我昨晚没睡好',true).kind,'睡眠自述');
 assert.equal(csvMonthCue('我最近一直跑步',true).kind,'运动自述');
 assert.equal(csvMonthCue('我今天在运动',false),null);
 assert.equal(csvMonthCue('我没有在运动',true),null);
 assert.equal(csvMonthOffset('2025-01',-1),'2024-12');
 assert.equal(csvMonthOffset('2024-02',-12),'2023-02');
 const ym='2026-01-01';
 for(const [body,event,anchor] of [
  ['我昨天在加班','2025-12-31','昨天'],['前天我开会了','2025-12-30','前天'],
  ['我昨晚没睡好','2025-12-31','昨晚'],['我今天在开会','2026-01-01','今天'],
  ['我今天在运动','2026-01-01','今天'],['2024年2月29日我完成了项目','2024-02-29','明确日期'],
  ['我2024/02/29完成了方案','2024-02-29','明确日期'],
  ['我昨天在学习编程','2025-12-31','昨天'],['我昨天很开心','2025-12-31','昨天']
 ]){
  const cue=csvDatedCue(body,true,ym);
  assert.equal(cue?.stated,event,body);assert.equal(cue.anchor,anchor);
 }
 for(const body of ['我今天开会','我最近在开会','我明天在开会','我今天准备去开会','我今天计划跑步','我今天加班吗？','我2025年2月29日开会了','我2026-01-02在加班','我昨晚只是说我在加班','我开会了','我今天没加班','我昨天打算在开会','我昨天最近在加班','昨晚他开会了','前天我今天在运动','我希望开会','我昨天我在运动','我昨晚很累但是没睡好','我昨天想开会','我今天要返工','单号 S8 我今天发货']){
  assert(!csvDatedCue(body,true,ym)?.stated,body);
 }
 assert.equal(csvDatedCue('我昨晚没睡好',false,ym),null);
 assert.equal(csvDatedCue('我昨天在施工',false,'2024-03-01').stated,'2024-02-29');
 assert(!csvDatedCue('我昨天在开会',false,'1990-01-01')?.stated);
 const pointData=await csvInspect(file([header+',message_id,证据编号',
  'C1,P1,2026-01-01 00:15:00,1,private,我昨天在加班,A1,A1,S1',
  'C1,P1,2026-01-02,1,private,我前天完成了方案,A2,,S2',
  'C1,P1,2026-01-01,1,private,我昨晚没睡好,A3,,S3',
  'C1,P1,2026-01-01,0,private,我昨天在开会,A4,,S4',
  'C1,P1,2026-01-01,1,group,我昨天在施工,A5,,S5',
  'C1,P1,2026-01-01,1,,我昨天在施工,A6,,S6',
  'C1,P1,2026-01-01,1,private,我昨天在开会,A7,,S7',
  'C1,P1,2026-01-03,1,private,我今天在开会,,A7,S8',
  'C1,P1,2026-01-03,1,private,我昨天在开会,A9,,A1',
  'C1,P1,2026-01-03,1,private,我最近在施工,A10,,S9',
  'C1,P1,2026-01-02,1,private,今天我在开会,A11,,S10',
  'C1,P1,2026-01-01,1,private,我昨天在跑客户吗？,A12,,S11'
 ].join('\n')));
 const reports=await csvMonthReview(pointData,null,null,false,yes,nop);
 assert.equal(reports.months.size,1);assert.equal(reports.stats.duplicates,2);
 assert.equal(csvReviewDays(reports,'2025-12'),null);
 const dec=csvReviewDays(reports,'2025-12','工作相关',true);
 assert.equal(dec.workDays,1);assert.equal(dec.matched,2);assert.equal(dec.mixed,1);
 const trail=dec.days.get('2025-12-31');
 assert.deepEqual(trail.map(i=>i.line),[2,3]);
 const recovered=await csvMonthSources(pointData,null,trail,false,yes,nop);
 assert.deepEqual(recovered.map(i=>i.calendar),['2026-01-01','2026-01-02']);
 assert.deepEqual(recovered.map(i=>i.value),['我昨天在加班','我前天完成了方案']);
 assert.equal(csvReviewDays(reports,'2026-01','工作相关',true).days.get('2026-01-02').length,2);
 assert.equal(csvDayComparison(reports,'2026-01','工作相关',-1,true),'2025-12 自述 1 天');
 assert.equal(csvReviewDays(reports,'2024-01','全部主题',true).available,false);
 assert.throws(()=>csvReviewDays(reports,'2025-12','作息运动',true),SheetFault);
 const opted=await csvMonthReview(pointData,null,null,true,yes,nop);
 assert.equal(csvReviewDays(opted,'2025-12','作息运动',true).matched,1);
 assert(!/加班了|没睡好|跑客户|A11|C1|P1/.test(JSON.stringify([...csvStatedMonths(opted)].map(([mo,m])=>[mo,...m.topics.values()]))));
 assert.equal(csvReviewDays(reports,'2025-12','加班表述',true).matched,1);
 assert.throws(()=>csvReviewDays(reports,'2025-12','睡眠自述',true),SheetFault);
 assert.equal(csvReviewDays(opted,'2025-12','睡眠自述',true).matched,1);
 const mixedRows=await csvInspect(file([header,
  'A,P1,2026-03-02,1,private,我昨天在学习编程,B1',
  'A,P1,2026-03-01,1,private,我今天在读书,B2',
  'A,P1,2026-03-02,1,private,我昨天在陪家人,B3',
  'A,P1,2026-03-02,1,private,我昨天在游泳,B4',
  'A,P1,2026-03-02,1,private,我昨晚没睡好,B5',
  'A,P1,2026-03-02,1,private,我昨天在骑车,B6',
  'A,P1,2026-03-03,1,private,我前天加班了,B7'].join('\n')));
 const habits=await csvMonthReview(mixedRows,null,null,true,yes,nop);
 const full=csvReviewDays(habits,'2026-03','全部主题',true);
 assert.equal(full.matched,7);assert.equal(full.days.size,1);assert.equal(full.mixed,1);
 for(const [choice,total] of [['学习',2],['家庭',1],['运动自述',2],['睡眠自述',1],['加班表述',1]]){
  const sub=csvReviewDays(habits,'2026-03',choice,true);
  assert.equal(sub.matched,total);assert.equal(sub.days.size,1);assert.equal(sub.counts.get(choice),1);
 }
 const t=await csvInspect(source),m=await csvInspect(monthly);
 const scan=(p=false,b=null,alive=yes)=>csvMonthReview(t,m,b,p,alive,nop);
 const data=await scan(),jan=data.months.get('2025-01');
 assert.equal(data.months.size,4);
 assert.equal(jan.total,23);assert.equal(jan.days,10);
 assert.equal(jan.untyped,1);
 assert.deepEqual(jan.topics.get('工作推进').map(e=>e.line),[31,4,5]);
 assert(!jan.topics.has('心情自述')&&!jan.topics.has('作息运动')&&!jan.topics.has('身体感受'));
 assert.deepEqual(jan.topics.get('目标偏好').map(e=>e.kind),['目标','否定或放弃']);
 assert.equal(jan.topics.get('承诺变化').length,2);
 for(const k of ['家庭学习','遇阻返工','交付表述'])assert.equal(jan.topics.get(k).length,1);
 const a=data.stats;
 assert.deepEqual([a.total,a.groups,a.unknown,a.other,a.undated,a.held,a.noDay,a.duplicates],[29,2,1,2,1,1,1,2]);
 assert.deepEqual(data.missing,['2024-02','2024-04','2024-05']);
 assert.equal(data.reference.counts.get('2024-12'),null);
 assert.equal(data.reference.counts.get('2025-01'),27);
 assert.equal(data.reference.counts.get('2024-05'),null);
 assert.equal(data.reference.counts.get('2024-04'),null);
 assert(!/虚构说明|失眠|我在|开会|AB3|工作室|验证码|X15|P2|C1/.test(JSON.stringify([...jan.topics])));
 assert.deepEqual(data.cash.months,(await csvScanCash(t,null,yes,nop)).months);
 assert.equal(data.cash.months.get('2025-01').length,3);
 assert.equal(csvMonthCompare(data,'2025-01','工作推进',-1),'2024-12 有 1 条 · 多 2 条');
 assert.equal(csvMonthCompare(data,'2025-01','工作推进',-12),'2024-01 有 1 条 · 多 2 条');
 assert(csvMonthCompare(data,'2024-09','工作推进',-1).includes('缺资料'));
 assert(csvMonthCompare(data,'2025-01','工作推进',-4).includes('样本不足'));
 const privateData=await scan(true),p=privateData.months.get('2025-01');
 for(const k of ['作息运动','身体感受','心情自述'])assert.equal(p.topics.get(k).length,1);
 const limited=await scan(false,[[0,'C2']]);
 assert.equal(limited.reference.counts.size,0);
 assert.equal(limited.months.get('2025-01').days,3);
 assert.equal(limited.cash.months.get('2025-01').length,2);
 assert.equal(await scan(false,null,()=>false),null);
 const at='2026-01-01';
 for(const [cmd,expected] of [
  ['昨天我在忙什么','2025-12-31'],['今天我做了哪些工作','2026-01-01'],
  ['上个月我在忙什么？','2025-12'],['二〇二四年二月二十九号我忙了什么','2024-02-29'],
  ['2025-1-9我做了哪些工作','2025-01-09'],['2025年1月十号我在忙什么','2025-01-10'],
  ['2025年1月三十一日我在忙什么','2025-01-31'],['2025年12月我在忙什么','2025-12'],
  ['2025年02月29日我在忙什么',''],['2026年1月2日我在忙什么',''],['2025年13月在忙什么',''],
  ['他上个月在忙什么',null],['上个月跟谁联系过',null],['上个月我在忙什么顺便发给他',null]
 ])assert.equal(csvDayCommand(cmd,at),expected,cmd);
 const day=csvReviewDays(data,'2025-01');
 assert.equal(day.workDays,3);assert.equal(day.mixed,1);
 assert.equal(day.counts.get('工作推进'),2);
 assert.equal(day.unknown,1);
 assert.equal(day.days.get('2025-01-09').length,3);
 assert.deepEqual(day.days.get('2025-01-09').map(item=>item.line),[4,5,18]);
 assert(!day.counts.has('身体感受')&&!day.counts.has('心情自述'));
 assert.equal(csvReviewDays(data,'2025-01','工作相关').matched,5);
 assert.equal(csvReviewDays(data,'2025-01','同日多主题').days.size,1);
 assert.equal(csvReviewDays(privateData,'2025-01','同日多主题').days.size,2);
 assert.equal(csvReviewDays(privateData,'2025-01','作息运动').days.size,1);
 assert.equal(csvReviewDays(data,'2024-09').available,false);
 assert.equal(csvReviewDays(data,'2024-08'),null);
 assert.throws(()=>csvReviewDays(data,'2025-01','作息运动'),SheetFault);
 assert.throws(()=>csvReviewDays(data,'2025-01','不存在'),SheetFault);
 assert.equal(csvDayComparison(data,'2025-01','工作推进',-1),'2024-12 提及 1 天');
 assert.equal(csvDayComparison(data,'2025-01','工作推进',-12),'2024-01 提及 1 天');
 assert(csvDayComparison(data,'2025-01','工作推进',-4).includes('无可核本人私聊日期'));
 assert(csvDayComparison(data,'2025-01','工作推进',-3).includes('缺资料'));
 assert.deepEqual([...csvReviewDays(limited,'2025-01','工作相关').days.keys()],['2025-01-01']);
 const altered=await csvInspect(file(rows.map(r=>r.replace('C1,P1','C4,P4').replace('我今天在开会','我今天在施工')).join('\r\n')));
 await assert.rejects(csvMonthSources(altered,null,day.days.get('2025-01-09'),false,yes,nop),SheetFault);
 await assert.rejects(csvCashSource(altered,null,data.cash.months.get('2025-01')[0],yes),SheetFault);
 const leap=await csvMonthReview(await csvInspect(file('时间,方向,原文,会话类型\n2024-02-29,我,我在加班,私聊\n2024-02-29,我,我在开会,私聊\n2024-02-28,我,我在加班,\n2024-02-28,我,我在加班,群聊\n2024-02-28,对方,我在加班,私聊')),null,null,false,yes,nop);
 const feb=csvReviewDays(leap,'2024-02');
 assert.equal(feb.days.size,1);assert.equal(feb.unknown,1);
 assert.equal(feb.mixed,0);assert.equal(feb.workDays,1);assert.equal(feb.matched,2);
 assert.equal(feb.days.get('2024-02-29').length,2);
 const selected=jan.topics.get('工作推进');
 const hits=await csvMonthSources(t,null,selected,false,yes,nop);
 assert.equal(hits[0].line,31);assert.equal(hits[0].value,'我在加班');
 assert.equal(await csvMonthSources(t,null,selected,false,()=>false,nop),null);
 await assert.rejects(csvMonthSources(t,null,p.topics.get('身体感受'),false,yes,nop),SheetFault);
 await assert.rejects(csvMonthSources(t,[[0,'C2']],selected,false,yes,nop),SheetFault);
 await assert.rejects(csvMonthSources(t,null,[{...selected[0],date:'2026-01-27'}],false,yes,nop),SheetFault);
 for(const bad of ['时间,数量\n2025-01,10\nbroken','月份,数量,count\n2025-01,7,8','月份,摘要\n2025-01,54']){
  const ref=await csvMonthReference(await csvInspect(file(bad,'月度')),null,yes,nop);
  assert.equal(ref.counts.size,0);
 }
 for(const f of ['方向,原文\n本人,我在开会','时间,方向,摘要\n2025-01,本人,开会','时间,方向,文本\n2025-01-05,我,我在开会\n坏行','时间,方向,文本\n'+'2025-01-05,我,我在开会\n'.repeat(50001)]){
  const tab=await csvInspect(file(f));
  await assert.rejects(csvMonthReview(tab,null,null,false,yes,nop),SheetFault);
 }
 await ui();
}
"""
adapter=env['adapter'].split('async function setup()')[0]+r"""
async function ui(){
 const has=s=>all(content).some(e=>String(e.textContent).includes(s));
 const select=()=>all(content).filter(e=>e.tag==='select').at(-1);
 const tick=e=>{assert(!e.disabled);e.checked=true;e.onchange()};
 const control=()=>all(content).filter(e=>e.type==='checkbox');
 const lookup=async command=>{
  dispatchDay(command);
  const selectFile=findEl('input');selectFile.files=[source];await selectFile.onchange();
 };
 const cross=file([header,
  'C1,P1,2026-01-01,1,private,我昨天在加班,L1',
  'C2,P2,2026-01-02,1,private,2025年12月31日我完成了方案,L2',
  'C1,P1,2026-01-01,1,private,我昨晚没睡好,L3',
  'C1,P1,2026-01-03,1,private,我今天在开会,L4'].join('\n'));
 dispatchDay('2025年12月31日我在忙什么');
 const crossInput=findEl('input');crossInput.files=[cross];await crossInput.onchange();
 assert(has('没有这个月的记录')&&!has('我昨天在加班'));
 await click('按自述日期查看 2025-12-31');
 assert(has('2025-12 · 按自述日期')&&has('2025-12-31 · 2 条'));
 assert(has('2026-01-01 发言 · 昨天')&&has('2026-01-02 发言 · 明确日期')&&!has('没睡好'));
 await click('查看本页原句');
 assert(has('我昨天在加班')&&has('2025年12月31日我完成了方案')&&!has('没睡好'));
 await click('定位发言日 2026-01-01');assert(has('2026-01-01 · 1 条')&&!has('我昨天在加班')&&has('昨天指向 2025-12-31'));
 await click('定位自述日 2025-12-31');
 assert(has('2025-12-31 · 2 条')&&!has('我昨天在加班'));
 const target=()=>all(content).find(e=>e.tag==='select'&&e['aria-label']==='自述月份');
 target().value='2026-01';target().onchange();
 assert(has('2026-01-03 · 1 条')&&has('2025-12 自述 1 天'));
 await click('返回月报');await click('加入个人自述');await click('按天回看');await click('按自述日期');
 target().value='2025-12';target().onchange();
 assert(has('2025-12-31 · 3 条'));
 select().value='作息运动';select().onchange();
 await click('查看本页原句');assert(has('我昨晚没睡好')&&!has('我昨天在加班'));
 await click('返回月报');await click('关闭个人自述');await click('按天回看');
 await click('按自述日期');assert(!has('没睡好')&&!has('身体感受'));
 window.dispatchEvent(new Event('secretarypause'));
 await lookup('2025年1月9日我在忙什么');
 assert(has('2025-01-09 · 3 条')&&!has('我今天在开会'));
 await click('查看本页原句');assert(has('我项目延期了')&&!has('我感冒了'));
 window.dispatchEvent(new Event('secretarypause'));assert(!tool.open&&!has('我项目延期了'));
 await lookup('2025年1月4日我在忙什么');
 assert(has('这天未找到')&&!findEl('button','查看本页原句'));
 await click('查看该月全部主题');assert(has('2025-01 · 按天回看'));
 window.dispatchEvent(new Event('secretarypause'));
 await lookup('2024年7月我在忙什么');
 assert(has('没有这个月的记录')&&!has('2025-01-27'));
 await click('查看其他月份');assert(has('本月提到什么'));
 window.dispatchEvent(new Event('secretarypause'));
 localTablesGuide('month');
 const picker=findEl('input');picker.files=[monthly,source];await picker.onchange();
 const extra=all(content).find(e=>e.tag==='details'&&e.kids.some(k=>k.textContent==='查看表头或换用其他查询'));
 assert(extra&&!extra.open&&!extra.hidden);
 assert(has('月度表数量 27')&&has('本月所有方向共 23 行'));
 assert(!has('我在加班')&&!has('85.00')&&!findEl('button','作息运动'));
 const calendar=()=>all(content).find(e=>e.className==='reviewCalendar');
 const changeTo=key=>{const control=select();control.value=key;control.onchange()};
 await click('按天回看');
 assert(has('2025-01 · 按天回看')&&!has('我今天在开会')&&calendar());
 assert(!all(content).some(e=>e.tag==='option'&&e.textContent.includes('心情自述')));
 assert(has('本月另有 1 条')&&!has('我感冒了'));
 changeTo('工作推进');assert(has('工作推进 · 2 天 · 3 条说法'));
 assert(has('上月 2024-12 提及 1 天')&&has('去年同月 2024-01 提及 1 天'));
 assert.equal(calendar().kids.filter(e=>e.tag==='button').length,2);
 assert(has('2025-01-27 · 1 条'));
 await click('上一天有记录');assert(has('2025-01-09 · 2 条'));
 assert(findEl('button','上一天有记录').disabled);
 await click('下一天有记录');assert(has('2025-01-27 · 1 条'));
 await click('9');assert(has('2025-01-09 · 2 条')&&!has('我最近在跑客户'));
 await click('查看本页原句');assert(has('我最近在跑客户')&&!has('我项目延期了'));
 const origin=all(content).find(e=>e.tag==='details'&&e.ontoggle);origin.open=true;origin.ontoggle();
 await click('联系前回顾');await click('返回上次查询');
 assert(has('2025-01-09 · 2 条')&&!has('我最近在跑客户')&&select().value==='工作推进');
 changeTo('同日多主题');assert(has('2025-01-09 · 3 条')&&!has('我项目延期了'));
 await click('查看本页原句');assert(has('我项目延期了'));
 await click('收起本页原句');assert(!has('我项目延期了')&&select().value==='同日多主题');
 changeTo('交付表述');assert(has('2025-01-01 · 1 条'));
 await click('返回月报');await click('加入个人自述');await click('按天回看');changeTo('身体感受');
 assert(has('身体感受 · 1 天 · 1 条说法')&&!has('我感冒了'));
 await click('查看本页原句');assert(has('我感冒了'));
 await click('返回月报');assert(!has('我感冒了'));await click('关闭个人自述');
 const month=select();month.value='2024-12';month.onchange();
 assert(has('不合并')&&select().value==='2024-12');
 await click('加入个人自述');assert.equal(select().value,'2024-12');
 select().value='2025-01';select().onchange();assert(findEl('button','身体感受'));
 await click('身体感受');assert(!has('我感冒了'));
 await click('查看本页原句');assert(has('我感冒了'));
 await click('返回月报');await click('关闭个人自述');
 assert(!has('我感冒了')&&!findEl('button','身体感受'));
 await click('工作推进');assert(has('去年同月 2024-01 有 1 条 · 多 2 条'));
 await click('查看本页原句');assert(has('我在加班'));
 const c=all(content).find(e=>e.tag==='details'&&e.ontoggle);c.open=true;c.ontoggle();
 await click('联系前回顾');await click('返回上次查询');
 assert(has('2025-01 · 工作推进')&&!has('我在加班'));
 await click('返回月报');await click('核对本月收支');
 assert.equal(control().length,2);assert(!has('AUD 2.00'));control().forEach(tick);
 assert(has('AUD 已核经营收支差 55.00'));
 await click('返回月报');await click('核对本月收支');assert(has('收入未知')&&!control()[0].checked);
 await click('返回月报');
 const q=all(content).find(e=>e.type==='search');q.value='会议';await click('本机月报');
 assert(has('先清空关键词'));q.value='';
 picker.files=[file('时间,方向,原文\n'+'2025-01-05,我,我在开会\n'.repeat(9))];await picker.onchange();
 await click('工作推进');await click('下一页线索');await click('查看本页原句');
 assert(has('第 2 / 2 页')&&has('第 10 行'));
 picker.files=[file('时间,方向,原文,会话类型\n'+'2024-02-29,我,我在开会,私聊\n'.repeat(9))];await picker.onchange();
 await click('按天回看');assert(has('全部主题 · 1 天 · 9 条说法'));
 assert(calendar().kids.some(e=>e.tag==='button'&&e.textContent==='29'));
 assert(!calendar().kids.some(e=>e.textContent==='30'));
 changeTo('同日多主题');assert(has('当前筛选没有匹配日期')&&!calendar());
 changeTo('全部主题');await click('下一页当日线索');assert(has('当天第 2 / 2 页')&&has('第 10 行'));
 await click('查看本页原句');assert(has('我在开会'));
 await click('上一页当日线索');assert(!has('我在开会'));
 const reading=click('查看本页原句');await click('返回月报');await reading;
 assert(!has('我在开会')&&!calendar());
 const pending=click('本机月报');await click('停止并清空');await pending;assert(extra.open);assert(!has('我在开会')&&!has('发言天数'));
 window.dispatchEvent(new Event('secretarypause'));assert(!tool.open);
 location.protocol='https:';location.host='example.invalid';localTablesGuide('month');assert(!findEl('input'));
 await click('试用月报');assert(has('虚构示例')&&!findEl('input'));
 await click('按天回看');await click('按自述日期');
 assert(has('2026-01-02 · 1 条'));
 target().value='2025-12';target().onchange();
 assert(has('2025-12-31 · 2 条')&&!has('我昨天在加班'));
 await click('查看本页原句');assert(has('我昨天在加班')&&has('2025年12月31日我完成了方案'));
 await click('返回月报');
 await click('加入个人自述');await click('按天回看');await click('按自述日期');
 await click('运动自述 · 1 天');
 assert(has('运动自述 · 1 天 · 2 条说法')&&has('2026-01-04 · 2 条')&&!has('我昨天在游泳'));
 await click('查看本页原句');
 assert(has('我昨天在游泳')&&has('我昨天去跑步了')&&!has('我昨晚没睡好'));
 await click('睡眠自述 · 1 天');assert(!has('我昨天在游泳')&&has('2026-01-04 · 1 条'));
 await click('查看本页原句');assert(has('我昨晚没睡好')&&!has('我昨天在游泳'));
 await click('返回月报');await click('关闭个人自述');assert(!has('睡眠自述'));
 await click('工作推进');await click('查看本页原句');assert(has('我今天在跟进客户'));
 const detail=all(content).find(e=>e.tag==='details'&&e.ontoggle);detail.open=true;detail.ontoggle();
 assert(!findEl('button','起草跟进提醒'));await click('返回月报');
 await click('核对本月收支');assert.equal(control().length,2);control().forEach(tick);
 assert(has('AUD 已核经营收支差 630.00'));
 await click('返回月报');await click('加入个人自述');await click('作息运动');
 const later=click('查看本页原句');window.dispatchEvent(new Event('pagehide'));await later;
 assert(!tool.open&&!has('我昨晚没睡好'));
}
run().then(()=>console.log('PASS distinct statement dates, cross-year and daily calendar, individual days, month overview, evidence, file matching, trends, optional personal signals and manual cash totals')).catch(err=>{console.error(err);process.exitCode=1});
"""
source_html=env['html']
day_start=source_html.index(' const dayReview=csvDayCommand(q);')
day_stop=source_html.index(' const peopleMonth=csvPeopleCommand(q);',day_start)
env['run_checks'](checks,'function dispatchDay(q){'+source_html[day_start:day_stop]+'}'+adapter)

# Exercise the production shortcut menu as well as the direct example URL.
html=env['html']
def section(first,last):
    a=html.index(first)
    return html[a:html.index(last,a)]
routes=section('const phoneRoutes=new Map([','function spokenSnapshot(')+section('function phoneSetup(){',"$('#phoneSetup')")+r"""
const assert=require('node:assert/strict');
const input={value:''},document={querySelector:()=>null,createElement:t=>new Element(t)};
const history={replaceState:(s,t,url)=>{location.hash='';assert.equal(url,'/')}};
const action=(title,fn)=>node(content,'button',title,fn);
const field=label=>node(content,'input',label);
function closeSuggestions(){}
function phoneBrief(){}
content.prepend=x=>content.kids.unshift(x);
Element.prototype.add=function(o){if(!this.kids.length)this.value=o.value;this.append(o)};
Object.assign(location,{host:'example.invalid',hostname:'example.invalid',origin:'https://example.invalid',protocol:'https:',pathname:'/',search:''});
phoneSetup();
const menu=findEl('select');
assert.equal(menu.kids.length,14);
assert(menu.kids.every(o=>!phoneExamples.has(o.value)&&!o.textContent.includes('示例')));
assert.deepEqual([...phoneExamples].sort(),[...phoneRoutes].filter(([,v])=>v[0].includes('示例')).map(([k])=>k).sort());
menu.value='voice';menu.onchange();assert.equal(findEl('input').value,'https://example.invalid/#jason/voice');
let sheetDesk={};
tool.close();location.hash='#jason/month';phoneFragment();
assert(!tool.open&&!location.hash);
sheetDesk=null;
location.hash='#jason/month?data=hidden';phoneFragment();assert(!tool.open);
location.hash='#jason/month';phoneFragment();
setTimeout(()=>{
 assert(tool.open&&all(content).some(e=>String(e.textContent).includes('虚构演示')));
 assert(findEl('button','核对本月收支')&&!findEl('input'));
 console.log('PASS 14 daily shortcuts, separate example routes, rejected query and served sample');
},60);
"""
env['run_checks'](env['adapter'].split('async function setup()')[0],routes)

if __name__=='__main__':
    import sys
    if '--scale' in sys.argv:
        import subprocess
        scale=r"""
const assert=require('node:assert/strict');
(async()=>{
 const blocks=['conv_id,时间,is_me,chat_type,原文\n'];
 const filler=new Blob(['X1,2024-12-01,0,private,我今天在开会\n'.repeat(498),
                        'X1,2025-01-08,1,private,普通内容\n'.repeat(496)]);
 const special=['X1,2024-12-29,1,private,我在开会','X1,2025-01-09,1,private,2024年12月31日我在跟进客户',
   'X1,2025-01-12,1,private,我昨晚没睡好','X1,2025-01-12,1,private,报价 AUD 1000',
   'X1,2025-01-12,1,private,我已付成本 AUD 7','X1,2025-01-15,1,private,我最近在加班'].join('\n')+'\n';
 for(let i=0;i<2000;i++)blocks.push(filler,special);
 const blob=new Blob(blocks);
 let read=0;
 const t=await csvInspect({name:localSheetNames['证据'],size:blob.size,slice(a,b){const p=blob.slice(a,b);read+=p.size;return p}});
 read=0;
 const t0=performance.now(),yes=()=>true,nop=()=>{};
 const data=await csvMonthReview(t,null,null,true,yes,nop);
 assert.equal(read,blob.size);assert.equal(data.stats.total,2000000);
 assert.equal(data.stats.candidates,8000);
 const jan=data.months.get('2025-01'),tasks=jan.topics.get('工作推进');
 assert.equal(jan.days,4);assert.equal(tasks.length,4000);
 assert.equal(jan.topics.get('作息运动').length,2000);
 assert.equal(data.cash.months.get('2025-01').length,4000);
 assert.equal(csvMonthCompare(data,'2025-01','工作推进',-1),'2024-12 有 2000 条 · 多 2000 条');
 const money=data.cash.months.get('2025-01');
 assert.equal(money.filter(x=>x.kind==='成本'&&x.repeated&&csvCashEligible(x)).length,2000);
 assert.equal(money.filter(x=>x.kind==='报价'&&!csvCashOverlap(x)&&!csvCashEligible(x)).length,2000);
 console.log('PASS month overview, single scan',read,'bytes',Math.round(performance.now()-t0),'ms');
 const days=csvReviewDays(data,'2025-01');
 assert.equal(days.workDays,2);assert.equal(days.days.size,3);
 assert.equal(days.matched,6000);assert.equal(days.mixed,0);
 assert.equal(read,blob.size);
 const before=csvReviewDays(data,'2024-12','工作相关',true);
 assert.equal(before.workDays,1);assert.equal(before.matched,2000);
 assert.equal(before.days.get('2024-12-31').at(-1).line,1999997);
 const rest=csvReviewDays(data,'2025-01','睡眠自述',true);
 assert.equal(rest.days.size,1);assert.equal(rest.days.get('2025-01-11').length,2000);
 assert.equal(csvReviewDays(data,'2025-01','加班表述',true).days.size,0);
 assert.equal(read,blob.size);
 console.log('PASS dated views without re-reading',before.matched,rest.matched);
 const hits=await csvMonthSources(t,null,tasks.slice(1994,2000),true,yes,nop);
 assert.equal(hits.at(-1).line,2000001);assert.equal(hits.at(-1).value,'我最近在加班');
 console.log('PASS final source',hits.at(-1).line,'total',Math.round(performance.now()-t0),'ms');
 read=0;
 const audit=await csvQualityScan(t,null,yes,nop);
 assert.equal(read,blob.size);
 assert.deepEqual(audit.report.all.counts,[2000000,0,0,0,0,0,0,0,0]);
 assert.deepEqual(audit.report.records.map(m=>[m.month,m.total]),[['2025-01',1002000],['2024-12',998000]]);
 console.log('PASS quality in one evidence scan',audit.report.all.total,read,'bytes');
 read=0;
 const contacts=await csvInspect(Object.assign(new Blob(['conv_id,称呼\nX1,合成甲\nX2,合成甲']),{name:localSheetNames['人物']}));
 const check=await csvProfileCheck(t,contacts,yes,nop);
 assert.equal(read,blob.size);
 assert.equal(check.evidence.matched,2000000);
 assert.equal(check.people.linked,1);assert.equal(check.people.unused,1);
 console.log('PASS same names, exact conversations',check.evidence.matched,read,'bytes');
 read=0;
 const extra=new Map([['证据',t],['人物',contacts]]);
 for(const [key,body] of [['月度','月份,数量\n2025-01,1002000'],['群分类','conv_id,分类\nG1,演示']])
  extra.set(key,await csvInspect(Object.assign(new Blob([body]),{name:localSheetNames[key]})));
 const checkAll=await csvReadThrough(extra,yes,nop);
 assert.equal(checkAll.read,4);assert.equal(read,blob.size);
 assert.deepEqual(checkAll.lines.map(r=>r.records),[1,2,1,2000000]);
 console.log('PASS read-through of four tables',read,'evidence bytes');
 let live=true;read=0;
 assert.equal(await csvMonthReview(t,null,null,true,()=>live,()=>{live=false}),null);
 assert(read<blob.size);console.log('PASS cancel after',read,'bytes');
})().catch(e=>{console.error(e);process.exitCode=1})
"""
        subprocess.run([env['node'],'--max-old-space-size=128','-'],
                       input=env['panel']+scale,encoding='utf-8',check=True)
