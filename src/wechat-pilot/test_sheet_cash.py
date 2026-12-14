"""Synthetic four-table cash review. No ledger, chat file or external service."""
from pathlib import Path
import runpy

env=runpy.run_path(str(Path(__file__).with_name('test_sheet_panel.py')))
checks=r"""
const assert=require('node:assert/strict');
const file=s=>Object.assign(new Blob([s]),{name:localSheetNames['证据']});
const header='conv_id,时间,is_me,chat_type,原文,摘要,msg_id';
const data=file([
 header,
 'A,2024-02-01,1,private,我已收款 AUD 100.10,报价 USD 400,M1',
 'A,2024-02-01,1,private,我已收到货款 100.1 澳币,,M2',
 'A,2024-02-02,1,private,我已付成本 AUD 12.35,,M3',
 'A,2024-02-02,1,private,我已退款 AUD 1.01,,M4',
 'A,2024-02-03,1,private,我已收到工资 USD 35,,M5',
 'A,2024-02-04,1,private,报价 AUD 6000,,M6',
 'A,2024-02-04,1,private,应收 230人民币,,M7',
 'B,2024-02-04,1,私聊,货款已到账 10人民币,,M8',
 'B,2024-02-04,1,私聊,我已付成本 CNY 12,,M9',
 'A,2024-02-05,0,private,我已收款 AUD 900,,MA',
 'A,2024-02-05,?,private,我已收款 AUD 830,,MB',
 'A,2024-02-05,1,group,我已收款 AUD 920,,MC',
 'A,2024-02-05,1,private,我已收款 $500,,MD',
 'A,2024-02-05,1,private,我已退款 AUD 2,,ME',
 'A,2024-01-01,1,private,我已退款 AUD 8,,ME',
 'A,2024-01-05,1,,我已收到货款 100.10澳元,,MF',
 'A,2024-02-30,1,private,我已收款 AUD 700,,MG',
 'G@chatroom,2024-01-06,1,private,我已收款 USD 772,,MH',
 'A,2024-02-05,1,private,,我已收款 AUD 740,MI',
 'A,2024-02-05,1,private,"我已收款\nAUD 355",,MJ',
 'A,2024-02-05,1,private,我已收款 AUD 437 验证码,,MK',
 'A,2024-01-05,1,direct,我收到货款 ＡＵＤ ０.０１,,ML'
].join('\r\n'));
const yes=()=>true,nop=()=>{};
async function checkCrossMonth(){
 const rows=[
  header,
  'A,2025-12-31,1,private,我已收到货款 AUD 630,,M1',
  'B,2026-01-01,1,private,我已收款 630 澳币,,M2',
  'A,2026-01-12,1,private,我已收款 USD 630,,M3',
  'A,2026-01-13,1,private,我已收到工资 AUD 630,,M4',
  'A,2026-01-13,1,private,报价 AUD 630,,M5',
  'A,2026-01-14,1,private,应收 AUD 630,,M6',
  'A,2026-01-14,1,private,我已付款 AUD 630,,M7',
  'A,2026-01-15,1,private,我已退款 AUD 30,,M8',
  'A,2026-01-17,1,private,我已付成本 AUD 20,,M9',
  'A,2026-03-01,1,private,我已收到货款 AUD 630,,M10',
  'A,2026-02-01,1,private,我已收款 AUD 630,,M11',
  'A,2026-03-01,1,private,我已收款 AUD 5,,M11',
  'A,2026-01-11,1,group,我已收款 AUD 630,,M12',
  'A,2026-01-11,0,private,我已收款 AUD 630,,M13'
 ];
 const t=await csvInspect(file(rows.join('\n')));
 const data=await csvScanCash(t,null,yes,nop),r=csvCashReview(data.months);
 const jan=data.months.get('2026-01'),dec=data.months.get('2025-12')[0];
 const [sale,usd,wage,quote,due,refund,cost]=jan;
 assert.equal(jan.length,7);assert.equal(data.stats.blocked,2);
 assert.equal(r.summary('2026-04'),null);
 assert.deepEqual(csvCashMatches(data.groups,sale).map(x=>x.line),[2,3]);
 assert(!sale.repeated&&sale.neighbor&&dec.neighbor);
 assert(!usd.neighbor&&!wage.neighbor&&!data.months.get('2026-03')[0].neighbor);
 assert.equal(r.summary('2026-01').collisions,1);
 assert.equal(r.summary('2026-02').count['不可计入'],1);
 for(const x of [quote,due,{...usd},data.months.get('2026-02')[0]]){
  assert(!r.change(x,'verify',true));assert(!r.change(x,'exclude',true));assert(!r.change(x,'separate',true));
 }
 assert(!r.canUndo()&&!r.change(sale,'verify',true));
 assert(r.change(sale,'separate',true)&&r.change(sale,'verify',true));
 assert(!r.change(sale,'verify',true)&&!r.change(dec,'verify',true));
 for(const x of [usd,wage,cost,refund])assert(r.change(x,'verify',true));
 let now=r.summary('2026-01');
 assert.deepEqual(now.count,{'待核':0,'已核':5,'本次排除':0,'不可计入':2});
 assert.deepEqual(now.sums.get('AUD'),{count:4,货款:63000,成本:2000,退款:3000,工资:63000});
 assert.equal(now.sums.get('USD').货款,63000);
 assert(r.change(sale,'exclude',true));assert.equal(r.summary('2026-01').sums.get('AUD').货款,0);
 assert.equal(r.state(sale),'本次排除');assert(!r.change(sale,'verify',true));
 assert(r.undo()===sale);assert(r.cleared(sale));assert.equal(r.state(sale),'已核');
 assert(r.change(sale,'separate',false));assert.equal(r.state(sale),'待核');
 assert(!r.allowed(sale)&&r.summary('2026-01').collisions===1);
 assert(!r.summary('2025-12').sums.size);
 assert(r.change(dec,'exclude',true)&&r.change(dec,'exclude',false));
 assert.equal(r.state(dec),'待核');assert(!r.cleared(dec));
 const narrowed=await csvScanCash(t,[[0,'B']],yes,nop);
 assert(!narrowed.months.get('2026-01')[0].neighbor);
 const columns=await csvInspect(file([
  '时间,方向,原文,msg_id,message_id,消息编号,evidence_id',
  '2025-01,本人,我已收款 AUD 12,R1,,,',
  '2025-02,本人,我已付成本 AUD 15,,R1,,',
  '2025-03,本人,我已退款 AUD 60,,,R1,',
  '2025-04,本人,我已收款 AUD 87,OK,OK,OK,R1'
 ].join('\n')));
 const aliases=await csvScanCash(columns,null,yes,nop);
 assert.equal(aliases.stats.blocked,3);
 assert.equal(csvCashEligible(aliases.months.get('2025-04')[0]),true);
 const many=await csvScanCash(await csvInspect(file('时间,方向,原文\n'+'2025-12,本人,我已收款 AUD 7\n'.repeat(230)+'2026-01,本人,我已收到货款 AUD 7\n'.repeat(70))),null,yes,nop);
 const pick=many.months.get('2026-01')[0],history=csvCashReview(many.months);
 assert.equal(csvCashMatches(many.groups,pick).length,300);
 for(let i=0;i<32;i++)assert(history.change(pick,'exclude',i%2===0));
 for(let i=0;i<30;i++)assert(history.undo()===pick);
 assert.equal(history.undo(),null);
}
async function checkContrast(){
 const rows=[
  header,
  'A,2025-01-03,1,private,我已收到货款 AUD 5,,Y1',
  'A,2025-01-03,1,private,我已收到工资 AUD 6,,Y2',
  'A,2025-11-30,1,private,我已付成本 CNY 40,,N1',
  'A,2025-12-31,1,private,我已收款 AUD 6.32,,D1',
  'A,2025-12-31,1,private,我已付成本 AUD 8,,D2',
  'A,2025-12-31,1,private,我已退款 USD 2.01,,D3',
  'A,2025-12-31,1,private,我已退款 USD 2.02,,REP',
  'A,2026-01-02,1,private,我已收到货款 AUD 4.31,,J0',
  'A,2026-01-03,1,private,我已收款 AUD 2.01,,J1',
  'A,2026-01-03,1,private,我已付成本 AUD 7.55,,J2',
  'A,2026-01-03,1,private,我已收到工资 AUD 16,,J3',
  'A,2026-01-03,1,private,我已退款 USD 1.99,,J4',
  'A,2026-01-03,1,private,报价 AUD 909,,J5',
  'A,2026-01-03,1,private,应收 AUD 202,,J6',
  'A,2026-01-03,1,private,我已收款 USD 9,,REP',
  'B,2026-01-03,1,private,我已收款 AUD 499,,B2'
 ];
 const f=await csvInspect(file(rows.join('\n')));
 const {months}=await csvScanCash(f,[[0,'A']],yes,nop);
 const review=csvCashReview(months),key='2026-01';
 const compare=(delta=-1)=>csvCashContrast(months,review,key,delta);
 const item=(kind,n=-1)=>compare(n).lines.find(x=>x.kind===kind&&x.unit==='AUD');
 const jan=months.get(key),sale=jan[0];
 assert.throws(()=>compare(-2),SheetFault);
 assert.throws(()=>csvCashContrast(months,review,'2026-02',-1),SheetFault);
 assert.equal(compare().comparable,0);assert.equal(item('货款').sides[0].first,sale);
 assert.equal(compare().info[1].month,'2025-12');
 assert.deepEqual(compare().info[0],{month:key,exists:true,quotes:1,dues:1});
 assert(!compare().lines.some(x=>x.unit==='CNY'||['报价','应收'].includes(x.kind)));
 for(const list of months.values())for(const x of list)if(csvCashEligible(x)&&x!==sale)assert(review.change(x,'verify',true));
 assert.equal(item('货款').delta,null);assert.equal(item('成本').delta,-45);
 assert.equal(item('工资').delta,null);assert.equal(item('工资',-12).delta,1000);
 const refund=compare().lines.find(x=>x.kind==='退款');
 assert.equal(refund.sides[1].blocked,1);assert.equal(refund.delta,null);
 assert(review.change(sale,'verify',true));assert.equal(compare().comparable,2);
 assert.equal(item('货款').delta,0);assert.equal(item('货款',-12).delta,132);
 assert.equal(item('货款').sides[0].cents,632);assert.equal(item('货款').sides[0].count,2);
 assert(review.change(sale,'exclude',true));assert.equal(item('货款').delta,-431);
 assert.equal(review.undo(),sale);assert.equal(item('货款').delta,0);
 assert.equal(review.undo(),sale);assert.equal(item('货款').delta,null);
 const none=csvCashContrast(months,review,'2025-11',-1);
 assert.equal(none.info[1].month,'2025-10');assert(!none.info[1].exists);assert.equal(none.comparable,0);
}
async function run(){
 await checkCrossMonth();await checkContrast();
 for(const s of ['我已收款 10','我已收款 USD 33 CNY','我已收款 4.567澳元','我已收款 $13',
      '我已收款 AUD 0','我已收款 CNY -1','我已收款 AUD 10000000','我已收款 7.3AUD 7.3AUD',
      '我已收款 1元','预计我已收款 AUD 77','我已收款 AUD 77 吗','应收 AUD 77\n我已到账',
      '我已收款 AUD 2.01\u200b','我已收款 10e6 USD','【转发】报价 USD 100'])assert.equal(csvCashValue(s),null,s);
 assert.deepEqual(csvCashValue('我已收到货款：澳元 0.29！'),{kind:'货款',unit:'AUD',cents:29});
 assert.equal(csvCashFormat(-201),'−2.01');
 const t=await csvInspect(data);
 const scan=(f=t,bound=null,live=yes)=>csvScanCash(f,bound,live,nop);
 const {months,stats}=await scan();
 assert.deepEqual(stats,{blank:1,notSelf:2,groups:2,unclear:3,undated:1,count:13,blocked:2,manual:1});
 const feb=months.get('2024-02'),jan=months.get('2024-01');
 assert.equal(feb.length,10);assert.equal(jan.length,3);
 assert(feb[0].repeated&&feb[1].repeated&&!jan[1].repeated&&jan[1].manual);
 assert(feb[9].duplicate&&jan[0].duplicate);
 assert.equal(jan[2].line,24);assert.equal(jan[2].cents,1);
 assert(!/我已|澳币|M1|chatroom/.test(JSON.stringify([...months])));
 assert.equal((await scan(t,[[0,'B']])).stats.count,2);
 const empty=await csvInspect(file('日期,方向,原文,文本,摘要\n2024年2月,本人,,我已收款 AUD 10,我已收款 AUD 800'));
 assert.equal((await scan(empty)).stats.count,0);
 assert.equal((await scan(empty)).stats.blank,1);
 const pending=await csvInspect(file('日期,方向,正文,会话类型,是否群聊\n2024-01,本人,我已收款 5 澳元,私聊,1'));
 assert.equal((await scan(pending)).stats.groups,1);
 assert.equal(await scan(t,null,()=>false),null);
 assert.equal(await csvCashSource(t,null,jan[2],yes),'我收到货款 ＡＵＤ ０.０１');
 assert.equal(await csvCashSource(t,null,jan[2],()=>false),'');
 await assert.rejects(csvCashSource(t,[[0,'B']],jan[2],yes),SheetFault);
 await assert.rejects(csvCashSource(t,null,{...jan[2],cents:55},yes),SheetFault);
 assert.equal(csvCashTotals(feb,new Set(),new Set()).size,0);
 const all=new Set(feb),first=new Set([feb[0]]);
 const summary=csvCashTotals(feb,all,first);
 assert.deepEqual(summary.get('AUD'),{count:3,货款:10010,工资:0,退款:101,成本:1235});
 assert.equal(summary.get('USD').工资,3500);
 assert.equal(summary.get('CNY').货款,1000);
 assert.equal(summary.get('CNY').成本,1200);
 assert.equal(csvCashTotals(feb,all,all).get('AUD').货款,20020);
 for(const raw of ['日期,方向,摘要\n2024-01,本人,我已收款 USD 3','日期,原文\n2024-01,我已收款 USD 3',
     '方向,原文\n本人,我已收款 USD 3','日期,方向,原文\n2024-01,本人,我已收款 AUD 123\n坏行',
     '日期,方向,原文\n'+'2024-01,本人,我已收款 AUD 1\n'.repeat(50001)]){
  await assert.rejects(scan(await csvInspect(file(raw))),SheetFault);
 }
 const blocked=await scan(await csvInspect(file('时间,方向,文本,is_group\n2024-01,本人,我已收款 AUD 7,1')));
 assert.equal(blocked.stats.groups,1);assert.equal(blocked.months.size,0);
 await ui();await tryCash();
}
"""
adapter=env['adapter'].split('async function setup()')[0]+r"""
async function tryCash(){
 const has=s=>all(content).some(e=>String(e.textContent).includes(s));
 const cards=()=>all(content).filter(e=>e.className==='sheetMoney');
 const ticks=i=>all(cards()[i]).filter(e=>e.type==='checkbox');
 const press=(i,title)=>all(cards()[i]).find(e=>e.textContent===title).onclick();
 const mark=(i,k=0)=>{const el=ticks(i)[k];assert(!el.disabled);el.checked=true;el.onchange()};
 const scope=value=>{const filter=all(content).filter(e=>e.tag==='select').at(-1);filter.value=value;filter.onchange()};
 location.protocol='https:';location.host='example.invalid';
 localTablesGuide('cash');assert(!findEl('input'));
 await click('试用收支核对');
 assert.equal(cards().length,7);assert(!all(content).some(e=>e.type==='file'));
 assert(has('待核 5 笔')&&has('不可计入 2 笔')&&has('相邻月份有同额'));
 assert(ticks(0)[1].disabled);assert(!ticks(3).length&&!ticks(4).length);
 const stale=ticks(0)[0];
 await press(0,'对照同额记录');
 assert(has('同额对照 · AUD 850.00 · 2 条')&&has('2025-12-31')&&!has('我已收到货款'));
 await click('前往第 2 行');assert.equal(cards().length,2);assert(cards()[0].open);
 await click('查看原句');assert(has('我已收到货款 AUD 850'));
 await click('本次排除这笔');assert(!has('我已收到货款')&&!ticks(0).length&&has('本次排除 1 笔'));
 await click('查看各月进度');assert(has('各月核对进度 · 2 个月')&&has('本次排除 1 笔'));
 await click('核对 2026-01');
 stale.checked=true;stale.onchange();assert(ticks(0)[1].disabled);
 mark(0);mark(0,1);mark(1);mark(2);mark(5);mark(6);
 assert(has('AUD 已核经营收支差 630.00')&&has('工资单列 310.00')&&has('USD 已核经营收支差 70.00'));
 await click('对比已核金额');
 assert(has('2026-01 与 2025-12')&&has('AUD 成本 · 暂不计算')&&!has('我已收款'));
 const oldJump=findEl('button','核对 2025-12 AUD 成本');
 await click('比去年同月');
 assert(has('2025-01 没有金额候选，不按零计算。')&&!has('多 220.00'));
 oldJump.onclick();assert(!cards().length);
 await click('比上月');await click('核对 2025-12 AUD 成本');
 assert(cards()[1].open&&!has('我已付成本'));mark(1);
 await click('返回金额对比');assert(has('AUD 成本 · 多 40.00'));
 assert(has('AUD 货款 · 暂不计算')&&has('1 项可以比较')&&has('报价 1 条 · 应收 1 条'));
 await click('返回逐月收支');await click('撤销上次标记');
 assert(cards()[1].open&&!ticks(1)[0].checked);
 await click('查看各月进度');await click('核对 2026-01');
 await click('对比已核金额');assert(!has('多 40.00')&&has('AUD 成本 · 暂不计算'));
 await click('返回逐月收支');
 await click('查看各月进度');assert(has('已核 5 笔')&&has('本次排除 1 笔'));
 await click('返回逐月收支');
 await press(0,'本次排除这笔');assert(!has('差 630.00')&&has('差 70.00'));
 await click('撤销上次标记');assert(has('差 630.00')&&ticks(0)[0].checked&&ticks(0)[1].checked);
 scope('已核');assert.equal(cards().length,5);
 await press(0,'本次排除这笔');assert.equal(cards().length,4);
 scope('本次排除');assert.equal(cards().length,1);await click('恢复为待核');
 assert.equal(cards().length,0);scope('同额待核');assert.equal(cards().length,1);
 assert(ticks(0)[1].disabled&&!ticks(0)[0].checked);
 const pending=click('查看原句');await click('查看各月进度');await pending;
 assert(!has('我已收款')&&!cards().length);
 window.dispatchEvent(new Event('secretarypause'));assert(!tool.open);
 await localTablesGuide('cashDemo');assert(!has('差 630.00')&&has('收入未知'));
 window.dispatchEvent(new Event('pagehide'));assert(!tool.open);
}
async function ui(){
 localTablesGuide();
 const input=findEl('input');input.files=[data];await input.onchange();
 const q=all(content).find(e=>e.type==='search');
 const cards=()=>all(content).filter(e=>e.className==='sheetMoney');
 const ticks=i=>all(cards()[i]).filter(e=>e.type==='checkbox');
 const label=s=>all(content).some(e=>e.textContent.includes(s));
 const tick=(e,enabled=true)=>{assert(!e.disabled);e.checked=enabled;e.onchange()};
 q.value='收入';await click('逐月收支');assert(label('请先清空关键词')&&!cards().length);
 q.value='';await click('逐月收支');assert(label('收入未知')&&cards().length===10);
 assert(!label('我已收款 AUD 100.10'));await click('查看原句');assert(label('我已收款 AUD 100.10'));
 await click('收起原句');assert(!label('我已收款 AUD 100.10'));
 assert(!ticks(5).length&&!ticks(6).length&&!ticks(9).length);
 assert(ticks(0)[1].disabled);tick(ticks(0)[0]);tick(ticks(0)[1]);
 assert(label('货款 100.10')&&label('经营收支差未知'));
 for(const i of [2,3,4,7,8])tick(ticks(i)[0]);
 assert(label('AUD 已核经营收支差 86.74')&&label('CNY 已核经营收支差 −2.00')&&label('工资单列 35.00'));
 const month=all(content).filter(e=>e.tag==='select')[2];month.value='2024-01';month.onchange();
 assert(label('收入未知')&&label('聊天类型未标明'));
 tick(ticks(1)[0]);month.value='2024-02';month.onchange();
 assert(ticks(0)[1].checked&&label('86.74'));tick(ticks(0)[0],false);
 assert(ticks(0)[1].disabled&&!ticks(0)[1].checked&&!label('86.74'));
 await click('停止并清空');assert(!cards().length);await click('逐月收支');
 assert(label('收入未知')&&!ticks(2)[0].checked);
 input.files=[file('日期,方向,原文\n'+'2024-01,本人,我已收款 AUD 4\n'.repeat(14))];
 await input.onchange();await click('逐月收支');assert.equal(cards().length,12);
 await click('下页金额');assert.equal(cards().length,2);
 await click('上页金额');assert.equal(cards().length,12);
 const pending=click('查看原句');
 window.dispatchEvent(new Event('secretarypause'));await pending;
 assert(!tool.open&&!findEl('input')&&!cards().length);
}
run().then(()=>console.log('PASS cross-month collision, exclusion, undo, summaries, exact money, repeated evidence, explicit receipts by month, scope and source checks')).catch(e=>{console.error(e);process.exitCode=1});
"""
env['run_checks'](checks,adapter)

if __name__=='__main__':
    import sys
    if '--scale' in sys.argv:
        import subprocess
        scale=r"""
const assert=require('node:assert/strict');
(async()=>{
 const parts=['时间,is_me,chat_type,原文\n'];
 const group=new Blob(['2026-01-11,0,group,我已收款 AUD 850\n'.repeat(975)]);
 const candidates=new Blob(['2025-12-31,1,private,我已收到货款 AUD 850\n'.repeat(12),
                             '2026-01-01,1,private,我已收款 AUD 850\n'.repeat(12),
                             '2026-01-01,1,private,报价 AUD 850\n']);
 for(let i=0;i<2000;i++)parts.push(group,candidates);
 const raw=new Blob(parts);
 let read=0;
 const t=await csvInspect({name:localSheetNames['证据'],size:raw.size,slice(a,b){const v=raw.slice(a,b);read+=v.size;return v}});
 const active=()=>true,nop=()=>{};
 read=0;
 const data=await csvScanCash(t,null,active,nop);
 assert.equal(read,raw.size);assert.equal(data.stats.notSelf,1950000);
 assert.equal(data.stats.count,50000);assert.equal(data.groups.size,2);
 const review=csvCashReview(data.months);
 const jan=data.months.get('2026-01'),dec=data.months.get('2025-12');
 assert.equal(review.summary('2026-01').collisions,24000);
 assert.equal(review.summary('2026-01').count['不可计入'],2000);
 assert.equal(review.summary('2025-12').collisions,24000);
 assert(!review.change(jan[0],'verify',true));
 assert(review.change(jan[0],'separate',true)&&review.change(jan[0],'verify',true));
 assert.equal(review.summary('2026-01').sums.get('AUD').货款,85000);
 assert.equal(review.summary('2025-12').sums.size,0);
 const list=csvCashMatches(data.groups,dec[0]);
 assert.equal(list.length,48000);assert.equal(list.at(-1).line,2000000);
 assert.equal(read,raw.size);
 console.log('PASS 2M records, 50k candidates, 48k matching, one scan',read);
 assert.equal(await csvCashSource(t,null,list.at(-1),active),'我已收款 AUD 850');
 let live=true;read=0;
 assert.equal(await csvScanCash(t,null,()=>live,()=>{live=false}),null);
 assert(read<raw.size);console.log('PASS last receipt and cancellation after',read);
})().catch(error=>{console.error(error);process.exitCode=1})
"""
        subprocess.run([env['node'],'--max-old-space-size=192','-'],
                       input=env['panel']+scale,encoding='utf-8',check=True)
