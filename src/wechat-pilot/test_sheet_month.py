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
 localTablesGuide('month');
 const picker=findEl('input');picker.files=[monthly,source];await picker.onchange();
 const extra=all(content).find(e=>e.tag==='details'&&e.kids.some(k=>k.textContent==='查看表头或换用其他查询'));
 assert(extra&&!extra.open&&!extra.hidden);
 assert(has('月度表数量 27')&&has('本月所有方向共 23 行'));
 assert(!has('我在加班')&&!has('85.00')&&!findEl('button','作息运动'));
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
 const pending=click('本机月报');await click('停止并清空');await pending;assert(extra.open);assert(!has('我在开会')&&!has('发言天数'));
 window.dispatchEvent(new Event('secretarypause'));assert(!tool.open);
 location.protocol='https:';location.host='example.invalid';localTablesGuide('month');assert(!findEl('input'));
 await click('试用月报');assert(has('虚构示例')&&!findEl('input'));
 await click('工作推进');await click('查看本页原句');assert(has('我今天在跟进客户'));
 const detail=all(content).find(e=>e.tag==='details'&&e.ontoggle);detail.open=true;detail.ontoggle();
 assert(!findEl('button','起草跟进提醒'));await click('返回月报');
 await click('核对本月收支');assert.equal(control().length,2);control().forEach(tick);
 assert(has('AUD 已核经营收支差 630.00'));
 await click('返回月报');await click('加入个人自述');await click('作息运动');
 const later=click('查看本页原句');window.dispatchEvent(new Event('pagehide'));await later;
 assert(!tool.open&&!has('我昨晚没睡好'));
}
run().then(()=>console.log('PASS month overview, evidence, file matching, trends, optional personal signals and manual cash totals')).catch(err=>{console.error(err);process.exitCode=1});
"""
env['run_checks'](checks,adapter)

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
tool.close();location.hash='#jason/month?data=hidden';phoneFragment();assert(!tool.open);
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
 const blocks=['时间,is_me,chat_type,原文\n'];
 const filler=new Blob(['2024-12-01,0,private,我今天在开会\n'.repeat(498),
                        '2025-01-08,1,private,普通内容\n'.repeat(496)]);
 const special=['2024-12-29,1,private,我在开会','2025-01-09,1,private,我今天在跟进客户',
   '2025-01-12,1,private,我最近没睡好','2025-01-12,1,private,报价 AUD 1000',
   '2025-01-12,1,private,我已付成本 AUD 7','2025-01-15,1,private,我最近在加班'].join('\n')+'\n';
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
 assert(data.cash.months.get('2025-01').every(x=>x.repeated));
 console.log('PASS month overview, single scan',read,'bytes',Math.round(performance.now()-t0),'ms');
 const hits=await csvMonthSources(t,null,tasks.slice(1994,2000),true,yes,nop);
 assert.equal(hits.at(-1).line,2000001);assert.equal(hits.at(-1).value,'我最近在加班');
 console.log('PASS final source',hits.at(-1).line,'total',Math.round(performance.now()-t0),'ms');
 let live=true;read=0;
 assert.equal(await csvMonthReview(t,null,null,true,()=>live,()=>{live=false}),null);
 assert(read<blob.size);console.log('PASS cancel after',read,'bytes');
})().catch(e=>{console.error(e);process.exitCode=1})
"""
        subprocess.run([env['node'],'--max-old-space-size=128','-'],
                       input=env['panel']+scale,encoding='utf-8',check=True)
