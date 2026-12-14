"""Check multiple linked reminders and a privacy-safe local practice receipt."""
from pathlib import Path
import runpy
import sys

root=Path(__file__).resolve().parent
env=runpy.run_path(str(root/'test_sheet_panel.py'))
html=env['html']
assert 'if(csvReminderRef(r.link)?.practice)practiceAtBoot.add(r)' in html
assert "if(q==='批量核对提醒')return localTablesGuide('batch')" in html
assert "if(q==='提醒自检')return practiceDiagnostic()" in html
adapter=env['adapter'].split('async function setup()')[0]
checks=r"""
const assert=require('node:assert/strict');
if(!globalThis.crypto)globalThis.crypto=require('node:crypto').webcrypto;
const deviceVersion='V0.310',agendaLines=new WeakMap(),live=()=>true,noop=()=>{};
const head='conv_id,person_id,时间,is_me,chat_type,原文,msg_id';
const record=(i,text='有库存吗？')=>'C'+i+',P'+i+',2025-02-01,0,private,单号 K'+i+' '+text+',M'+i;
const cells=[head,...Array.from({length:12},(_,i)=>record(i+1))];
const file=rows=>Object.assign(new Blob([rows.join('\r\n')]),{name:localSheetNames['证据']});
const data=file(cells);
let reminders=[],disk=[],report='',reads=0,fail=false;
function downloadText(name,kind,value){assert.equal(name,'Reminder-check-'+deviceVersion+'.txt');report=value}
const has=txt=>all(content).some(n=>n.textContent.includes(txt));
const getTrial=async()=>{
 const t=await csvInspect(csvPracticeFile());t.practice=true;
 const row={line:4,side:'其他',column:'原文',calendar:'2025-03-02',value:'单号 X1 有库存吗？',keys:{人物编号:'EXAMPLE-P1',会话编号:'EXAMPLE-C1'}};
 const {link}=await csvReminderSource(t,null,row,live,noop);
 return {id:'trial-object',task:'演练标题',link,time:9000,done:false};
};
const dbMock={transaction(key,mode){
 assert.equal(key,'local');assert.equal(mode,'readonly');
 const tx={objectStore(name){
  assert.equal(name,'local');
  return {get(k){assert.equal(k,'agenda');reads++;return {result:structuredClone(disk)}}};
 }};
 queueMicrotask(()=>fail?tx.onabort():tx.oncomplete());return tx;
}};
async function checkPractice(){
 db=dbMock;await practiceDiagnostic();assert(has('开始练习')&&!reads);
 const trial=await getTrial();reminders.push(trial);disk=structuredClone(reminders);
 const before=JSON.stringify(disk);
 await practiceDiagnostic();assert(has('重新打开 · 待重开')&&has('本机保存 · 已核对'));
 await click('下载练习结果');assert(report.includes('待重开'));
 assert(!/trial1|EXAMPLE|演练标题|练习内容|库存|trial-object|9000|\.csv|\/workspace|2025-/.test(report));
 reminders=structuredClone(disk);practiceAtBoot.add(reminders.at(-1));
 await practiceDiagnostic();assert(has('重新打开 · 已核对'));
 await click('下载练习结果');assert(report.includes('重新打开 · 已核对'));
 await click('核对练习原句');assert(has('已核对第 4 行')&&!has('库存'));
 window.dispatchEvent(new Event('secretarypause'));
 assert.equal(JSON.stringify(disk),before);
 for(const change of [{id:'other'},{time:3000},{done:true},{task:'其他内容'},{link:'bad'}]){
  disk=JSON.parse(before);Object.assign(disk.at(-1),change);
  await practiceDiagnostic();assert(has('已保存记录不一致')&&!has('下载练习结果'));
 }
 disk=JSON.parse(before);fail=true;await practiceDiagnostic();assert(has('读取失败'));fail=false;
 const pending=practiceDiagnostic();pauseEpoch++;await pending;assert(!has('下载练习结果'));
 const start=reads;db=null;await practiceDiagnostic();assert(has('存储不可用')&&reads===start);
 db=dbMock;location.protocol='https:';await practiceDiagnostic();assert(reads===start&&!has('下载练习结果'));
 localTablesGuide('batch');assert(!findEl('input'));
 location.protocol='file:';
}
async function run(){
 localTablesGuide('batch');assert(!findEl('input')&&has('没有未完成'));
 const table=await csvInspect(data);
 for(let i=1;i<=12;i++){
  const hit={line:i+1,side:'其他',column:'原文',calendar:'2025-02-01',value:'单号 K'+i+' 有库存吗？',keys:{会话编号:'C'+i,人物编号:'P'+i}};
  const {link}=await csvReminderSource(table,null,hit,live,noop);
  reminders.push({id:String(i),time:i*1000,task:'测试标题 '+i,link,done:false});
 }
 reminders.push({...reminders[0],done:true},{...reminders[1],paused:true},{task:'普通'});
 const trial=await getTrial(),items=[...reminders,trial];
 assert.equal(csvOpenOrigins(items).length,12);
 const checked=await csvBatchVerify(table,items,live,noop);
 assert.equal(checked.length,12);assert(checked.every(r=>r.hit&&r.hit.line===r.line));
 assert.equal(await csvBatchVerify(table,items,()=>false,noop),null);
 const half=file([head,record(1,'何时发货？'),record(2),record(3).replace(',private,',',group,'),record(4).replace(',P4,',',P5,'),record(5,'验证码')]);
 const partial=await csvBatchVerify(await csvInspect(half),items,live,noop);
 assert.deepEqual(partial.filter(r=>r.hit).map(r=>r.line),[3]);
 assert(!JSON.stringify(partial).includes('何时发货'));
 await assert.rejects(csvBatchVerify(table,Array(1001).fill(items[0]),live,noop),SheetFault);
 await assert.rejects(csvBatchVerify(await csvInspect(file([head,'bad'])),items,live,noop),SheetFault);
 localTablesGuide('batch');const input=findEl('input');assert(!input.multiple);
 input.files=[half,data];await input.onchange();assert(has('请只选择原批次'));
 input.files=[data];await input.onchange();assert(has('已核对 12 项')&&!has('有库存吗')&&!has('测试标题'));
 await click('下一页提醒');assert(has('第 2 / 2 页'));
 await click('显示第 12 行原句');assert(has('测试标题 11')&&has('单号 K11 有库存吗？'));
 await click('收起第 12 行原句');assert(!has('测试标题'));
 await click('复查第 12 行往来');assert(has('联系前回顾 · 可查 1 行'));
 await click('返回上次查询');assert(has('第 2 / 2 页')&&!has('有库存吗'));
 await click('上一页提醒');assert(has('第 1 / 2 页'));
 input.files=[half];await input.onchange();assert(has('已核对 1 项 · 未匹配 11 项')&&!has('何时发货'));
 await click('未匹配');assert(!has('显示第')&&!has('复查第'));
 await click('已核对');assert(has('显示第 3 行')&&!has('显示第 2 行'));
 await click('显示第 3 行原句');assert(has('单号 K2 有库存吗？'));
 await click('定位这条提醒');assert(!tool.open&&$('#planner').open);
 localTablesGuide('batch');const other=findEl('input');other.files=[data];
 const pending=other.onchange();window.dispatchEvent(new Event('secretarypause'));await pending;
 assert(!tool.open&&!has('已核对 12 项'));await checkPractice();
}
run().then(()=>console.log('PASS batch proof, one table, stale links, masks, paging, practice reload, receipt and read-only transaction')).catch(e=>{console.error(e);process.exitCode=1});
"""
env['run_checks'](adapter,checks)

if '--scale' in sys.argv:
    import subprocess
    scale=r"""
const assert=require('node:assert/strict');
if(!globalThis.crypto)globalThis.crypto=require('node:crypto').webcrypto;
(async()=>{
 const lines=['conv_id,person_id,时间,is_me,chat_type,原文,msg_id\n'];
 const items=[],block=new Blob(['C0,P0,2025-03-01,0,private,普通内容,M0\n'.repeat(9999)]);
 for(let i=1;i<=200;i++){
  lines.push(block);
  const row='C'+i+',P'+i+',2025-03-01,0,private,单号 K'+i+' 有库存吗？,M'+i;
  const one=await csvInspect(Object.assign(new Blob([lines[0],row]),{name:localSheetNames['证据']}));
  const match=csvOriginCandidate(one,csvReviewFields(one,false),row.split(','),i*10000+1);
  const link=await csvSealCandidate(match);
  items.push({time:i,link,done:false});
  lines.push((i%11?row:row.replace('库存','现货'))+'\n');
 }
 let bytes=0;
 const file=new Blob(lines);
 const t=await csvInspect({name:localSheetNames['证据'],size:file.size,slice(a,b){const p=file.slice(a,b);bytes+=p.size;return p}});
 bytes=0;
 const start=performance.now();
 const result=await csvBatchVerify(t,items,()=>true,()=>{});
 assert.equal(bytes,file.size);
 assert.equal(result.filter(r=>r.hit).length,182);
 assert.equal(result.at(-1).hit.line,2000001);
 assert(!JSON.stringify(result).includes('现货'));
 console.log('PASS one scan of 2M rows, 200 reminders, 182 verified, 18 withheld in',Math.round(performance.now()-start),'ms');
 bytes=0;let live=true;
 const aborted=await csvBatchVerify(t,items,()=>live,()=>{live=false});
 assert(aborted===null&&bytes<file.size);console.log('PASS cancellation after',bytes,'bytes');
})().catch(e=>{console.error(e);process.exitCode=1});
"""
    subprocess.run([env['node'],'--max-old-space-size=128','-'],
                   input=env['panel']+scale,encoding='utf-8',check=True)

if '--browser' in sys.argv:
    import shutil
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=shutil.which('chromium'))
        page=browser.new_page(viewport={'width':390,'height':850})
        page.set_default_timeout(6000)
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('request',lambda r:errors.append('nonlocal request') if not r.url.startswith('file:') else None)
        page.goto((root/'Secretary.html').as_uri())
        page.wait_for_selector('#status:not(:empty)')
        def command(text):
            page.fill('section input[role=combobox]',text)
            page.press('section input[role=combobox]','Enter')
        def click(name):
            page.get_by_role('button',name=name,exact=True).click()
        def plan():
            click('查看第 4 行及后续')
            click('关联原句起草提醒')
            page.fill('#when','2030-04-05T10:00')
            click('添加提醒')
            page.wait_for_selector('#status:has-text("已安排本机提醒")')
        command('提醒自检')
        click('开始练习')
        plan()
        command('提醒自检')
        page.get_by_text('重新打开 · 待重开',exact=True).wait_for()
        page.reload()
        page.wait_for_selector('#status:not(:empty)')
        command('提醒自检')
        page.get_by_text('重新打开 · 已核对',exact=True).wait_for()
        click('核对练习原句')
        click('显示核对过的原句')
        assert '单号 X1 有库存吗？' in page.inner_text('.localSheet')
        click('回到提醒列表')
        command('本机等谁回复')
        evidence=dict(name=env['api']['FILES']['证据'],mimeType='text/csv',buffer=(
            'conv_id,person_id,时间,is_me,chat_type,原文,msg_id\n'
            'C5,P5,2025-03-01,0,private,"虚构\n记录",M0\n'
            'C5,P5,2025-03-02,0,private,单号 K8 有库存吗？,M1\n').encode())
        page.set_input_files('.localSheet input[type=file]',evidence)
        plan()
        click('批量核对提醒')
        page.set_input_files('.localSheet input[type=file]',evidence)
        page.get_by_text('已核对 1 项 · 未匹配 0 项',exact=True).wait_for()
        assert '单号 K8' not in page.inner_text('.localSheet')
        click('显示第 4 行原句')
        assert '单号 K8 有库存吗？' in page.inner_text('.localSheet')
        for width in [320,390,768,1200]:
            page.set_viewport_size({'width':width,'height':850})
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth && tool.scrollWidth<=tool.clientWidth')
        assert not errors,errors
        browser.close()
        print('PASS local Chromium, practice, storage across reload, bulk recheck, four viewport widths')
