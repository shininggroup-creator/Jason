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
async function run(){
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
 await ui();
}
"""
adapter=env['adapter'].split('async function setup()')[0]+r"""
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
run().then(()=>console.log('PASS exact money, repeated evidence, explicit receipts by month, scope and source checks')).catch(e=>{console.error(e);process.exitCode=1});
"""
env['run_checks'](checks,adapter)
