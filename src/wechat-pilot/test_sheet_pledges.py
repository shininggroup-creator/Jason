"""Synthetic evidence only. Test direction, order boundaries, dates, change history and UI."""
from pathlib import Path
import runpy

env=runpy.run_path(str(Path(__file__).with_name('test_sheet_panel.py')))
checks=r"""
const assert=require('node:assert/strict');
const file=s=>Object.assign(new Blob([s]),{name:localSheetNames['证据']});
const header='conv_id,person_id,时间,is_me,chat_type,原文,msg_id';
const records=[
 header,
 'C1,P1,2024-02-28 10:01:00,1,private,订单 A1 我明天发货,M1',
 'C1,P1,2024-03-01,1,private,订单 A1 我已发货,M3',
 'C1,P1,2024-02-28 11:00:00,1,private,单号 A1 我改到后天发货,M2',
 'C1,P1,2024-03-02,0,private,订单 A1 我已发货,M4',
 'C1,P1,2024-03-02,1,private,订单 A1 我已发合同,M5',
 'C1,P2,2024-03-02,1,private,订单 A1 我已发货,M6',
 'C10,P1,2024-03-02,1,private,订单 A1 我已发货,M7',
 'C1,P1,2024-03-02,1,private,订单 A10 我已发货,M8',
 'C1,P1,2024-03-03,0,私聊,订单 A1 我会发合同,M9',
 'C1,P1,2024-03-04,0,私聊,订单 A1 我已取消发合同,M10',
 'C1,P1,2024-03-05,1,private,订单 A1 我会发货,M11',
 'C1,P1,2024-03-06,1,private,订单 A1 我取消了发货,M12',
 'C1,P1,2024-03-06,1,private,订单 A1 我会发货吗？,M13',
 'C1,P1,2024-03-06,1,group,订单 A1 我今天发货,M14',
 'C1,P1,2024-03-06,?,private,订单 A1 我今天发货,M15',
 'C1,P1,2024-03-06,1,private,订单 A1 我会在2024-02-01寄样品,M16',
 'C1,P1,2024-03-06,1,private,订单 A1 我会在2024-02-30寄样品,M17',
 'C1,P1,2024-03,1,private,我会寄样品,M18',
 'C1,P1,2024-03-07,1,private,"别的内容\n两行",M19',
 'C2,P1,2024-12-31,1,,我明天给你寄样品,M20',
 'C3,P1,2024-10-27,0,private,订单 Q1 我会在2024-12-01发报价,M21'
];
const data=file(records.join('\r\n'));
const yes=()=>true,nop=()=>{};
async function run(){
 for(const text of ['如果可以我明天寄样品','他说我明天发货','“我明天发货”','我已经安排发货了','我会寄样品和发合同','我今天不发货',
  '我尽量发货','我明天会计发货','我会发货 验证码','我明天发货\n我明天发货','我会发货？','订单 A1 B2 我明天发货',
  '我今天已发货','我明天收款','我可能明天发货','我发货','我会寄样品\u200b'])assert.equal(csvPledgeParse(text),null,text);
 assert.equal(csvPledgeParse('单号 A1：我明天会给您发报价单！').topic,'报价');
 assert.equal(csvPledgeParse('我会在2025-03-02寄样品').when,'2025-03-02');
 assert.equal(csvPledgeParse('我已经发货了').kind,'已做表述');
 assert.equal(csvPledgeParse('我发货了').kind,'已做表述');
 assert.equal(csvPledgeParse('我会开发票').topic,'发票');
 const t=await csvInspect(data);
 const scan=(table=t,scope=null,live=yes)=>csvScanPledges(table,scope,live,nop);
 const {rows,stats}=await scan();
 const row=n=>rows.find(r=>r.line===n);
 assert.equal(rows.length,5);assert.equal(stats.linked,3);assert.equal(stats.manual,1);
 assert.equal(stats.unknown,1);assert.equal(stats.undated,3);assert.equal(stats.groups,1);
 assert.equal(row(2).due,'2024-02-29');assert.equal(row(2).newer,true);
 assert.deepEqual(row(2).later.map(x=>[x.kind,x.line,x.due]),[['改期',4,'2024-03-01'],['已做表述',3,'']]);
 assert.equal(row(10).side,'其他');assert.equal(row(10).later[0].line,11);
 assert.equal(row(12).later[0].line,13);
 assert.equal(row(22).due,'2025-01-01');assert.equal(row(23).due,'2024-12-01');
 assert.equal(row(23).later,undefined);
 assert(!/C1|A1|P1|我明天|寄样品|M2/.test(JSON.stringify(rows)));
 const known=[row(2),...row(2).later];
 const read=(list=known,live=yes,scope=null)=>csvPledgeSources(t,scope,list,live,nop);
 const hits=await read();
 assert.deepEqual(hits.map(h=>h.line),[2,4,3]);assert.equal(hits[1].value,'单号 A1 我改到后天发货');
 assert.equal(hits[0].side,'本人');assert.equal(hits[0].keys['人物编号'],'P1');
 assert.equal(await read(known,()=>false),null);
 assert.equal(await scan(t,null,()=>false),null);
 await assert.rejects(read(known,yes,[[0,'C2']]),SheetFault);
 await assert.rejects(read([row(2),row(10)]),SheetFault);
 await assert.rejects(read([{...row(2),topic:'发票'}]),SheetFault);
 assert.equal((await scan(t,[[0,'C1']])).rows.length,3);
 const pair=async(stamp,after,id='N2',type='private')=>(await scan(await csvInspect(file([header,
  'A,P,'+stamp+',1,'+type+',单号 B9 我明天发货,N1',
  'A,P,'+after+',1,'+type+',单号 B9 我已发货,'+id].join('\n'))))).rows[0];
 for(const [first,next] of [['2024-03-01','2024-03-01 12:00'],['2024-03-01 12:00','2024-03-01 12:00:35'],
   ['2024-03-01 12:00:03.000','2024-03-01 12:00:03'],['2024-03-01 12:00Z','2024-03-02 13:00+08:00']]){
  const a=await pair(first,next);assert(!a.later&&a.reason);
 }
 const dup=await pair('2024-02-28','2024-02-29','N1');assert(!dup.later&&dup.duplicate);
 const open=await pair('2024-02-28','2024-02-29','N2','');assert(!open.later&&open.reason);
 assert.equal((await pair('2024-02-28','2024-02-29')).later.length,1);
 const noIds=await csvInspect(file('日期,方向,正文\n2024-01-01,我,我明天报价'));
 assert.equal((await scan(noIds)).stats.manual,1);
 for(const bad of ['日期,摘要,方向','时间,正文','时间,原文,正文,方向','发言人,正文']){
  await assert.rejects(scan(await csvInspect(file(bad+'\n'))),SheetFault);
 }
 await ui();
}
"""
adapter=env['adapter'].split('async function setup()')[0]+r"""
async function ui(){
 localTablesGuide();
 const input=findEl('input');input.files=[data];await input.onchange();
 const field=all(content).find(e=>e.type==='search');
 const menus=()=>all(content).filter(e=>e.tag==='select');
 const has=s=>all(content).some(e=>e.textContent.includes(s));
 const filter=(index,val)=>{const el=menus()[index];el.value=val;el.onchange()};
 field.value='资料';await click('承诺复查');assert(has('先清空关键词'));
 field.value='';await click('承诺复查');
 assert(has('候选 5 条')&&has('原约 2024-02-29')&&!has('我明天发货'));
 assert(has('关联档案 · 人物')&&findEl('canvas'));
 filter(2,'其他');assert(has('当前 2 条'));
 filter(3,'改期或取消');assert(has('当前 1 条'));
 filter(2,'本人');assert(has('当前 2 条'));
 const until=all(content).find(e=>e.type==='date');until.value='2024-02-29';until.onchange();
 assert(has('当前 1 条'));
 await click('查看第 2 行及后续');
 assert(has('我明天发货')&&has('我改到后天发货')&&has('我已发货')&&!has('发合同'));
 const first=all(content).find(e=>e.tag==='details'&&e.ontoggle);first.open=true;first.ontoggle();
 await click('回顾这段往来');await click('返回上次查询');
 assert(has('当前 1 条')&&menus()[2].value==='本人'&&menus()[3].value==='改期或取消');
 await click('查看第 2 行及后续');await click('收起原句');assert(!has('我明天发货'));
 const pending=click('查看第 2 行及后续');await click('停止并清空');await pending;
 assert(!has('本人 · 发货')&&!has('我明天发货'));
 input.files=[file('时间,方向,正文\n'+'2024-01-01,本人,我明天报价\n'.repeat(12))];
 await input.onchange();await click('承诺复查');assert(has('第 1 / 2 页'));
 await click('下页承诺');assert(has('第 2 / 2 页'));await click('上页承诺');
 await click('查看第 2 行及后续');
 const item=all(content).find(e=>e.tag==='details'&&e.ontoggle);item.open=true;item.ontoggle();
 await click('起草跟进提醒');assert(!tool.open&&$('#task').value==='核对后续进展'&&!$('#when').value);
 location.protocol='https:';location.host='example.invalid';
 localTablesGuide();
 assert(!findEl('input'));
 await click('试用承诺复查');
 assert(!all(content).some(e=>e.type==='file')&&has('虚构示例')&&has('承诺候选 4 条，附有后续 2 条'));
 assert(!has('发合同')&&!has('我明天给你'));
 await click('查看第 2 行及后续');
 assert(has('我明天给你发报价')&&has('我改到后天发报价')&&has('我已发报价'));
 const demo=all(content).find(e=>e.tag==='details'&&e.ontoggle);demo.open=true;demo.ontoggle();
 assert(!findEl('button','起草跟进提醒')&&!findEl('button','回顾这段往来'));
 await click('重新查看示例');
 assert(!has('我明天给你发报价'));
 const interrupted=click('查看第 2 行及后续');
 window.dispatchEvent(new Event('secretarypause'));await interrupted;
 assert(!tool.open&&!has('我明天给你发报价')&&!findEl('input'));
}
run().then(()=>console.log('PASS CSV promise review, chronology, identity, changes, deadlines, return, clearing and reminder draft')).catch(e=>{console.error(e);process.exitCode=1});
"""
env['run_checks'](checks,adapter)

# Optional real-browser exercise for an installation with Playwright and Chromium.
if __name__ == '__main__':
    import sys
    if '--browser' in sys.argv:
        import shutil
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=shutil.which('chromium'))
            page = browser.new_page(viewport={'width': 375, 'height': 812})
            unexpected = []
            page.set_default_timeout(7000)
            page.on('pageerror', lambda _: unexpected.append('script'))
            base = 'https://pilot.test/'
            page.route('**/*', lambda r: r.fulfill(path=env['root']/'Secretary.html',content_type='text/html')
                       if r.request.url == base else r.abort())
            page.on('request', lambda r: unexpected.append('request') if r.url != base else None)
            page.goto(base+'#jason/pledges')
            host = page.locator('.localSheet')
            host.get_by_text('虚构示例', exact=False).first.wait_for()
            assert not host.locator('input[type=file]').count()
            assert host.locator('.sheetPledge').count() == 4
            host.get_by_label('谁说的').select_option('本人')
            host.get_by_label('后续情况').select_option('改期或取消')
            assert host.locator('.sheetPledge').count() == 1
            host.get_by_role('button',name='查看第 2 行及后续').click()
            host.locator('summary').filter(has_text='我改到后天发报价').click()
            assert not host.get_by_role('button',name='起草跟进提醒').count()
            assert page.evaluate('tool.scrollWidth<=tool.clientWidth')
            host.get_by_role('button',name='收起原句').click()
            assert '我改到后天发报价' not in host.inner_text()
            assert not unexpected
            browser.close()
            print('PASS browser synthetic preview')
