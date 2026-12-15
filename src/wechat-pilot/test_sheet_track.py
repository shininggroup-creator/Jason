"""A contact's rescheduled delivery, across months, without retaining any conversation."""
import runpy
import csv
import contextlib
import sys
from unittest.mock import patch
import io
import json
import tempfile
import threading
from pathlib import Path

panel=runpy.run_path(str(Path(__file__).with_name('test_sheet_panel.py')))
api=panel['api']
rows=[['conv_id','person_id','时间','is_me','原文','摘要'],
      ['A','P','2024年1月29日','1','准备样品',''],
      ['A','P','2024-01-30T02:15:00+10:00','0','颜色需核实',''],
      ['A','P','2024-01-30','0','已调整',''],
      ['A','P','2024/2/1','0','改期',''],
      ['A','P','2024/2/2','1','','已确认'],
      ['A','P','2024年2月','?','仅月份',''],
      ['A','P','2024/02/30','1','无效日期',''],
      ['A','P','2024/01/31','1','已过滤验证码',''],
      ['A','P','2024/01/31','0','',' '],
      ['A','P2','2024/01/31','1','同名',''],
      ['A2','P','2024/01/31','1','另一会话','']]
stream=io.StringIO()
csv.writer(stream).writerows(rows)
with tempfile.TemporaryDirectory() as td:
    root=Path(td)
    (root/api['FILES']['证据']).write_bytes(stream.getvalue().encode('utf-8'))
    table=api['inspect'](root,'证据')
    meta={'会话编号':'A','人物编号':'P'}
    route=api['track_scope'](table,meta)
    stats=api['track_stats'](route,'2024-01-30',threading.Event())
    assert stats==dict(total=7,media=0,unknown=1,held=1,same=2,before='2024-01-29',after='2024-02-01',
                       months={'2024-01':[1,2,0],'2024-02':[1,1,1]})
    for period,n in [('2024-01',3),('2024-01-30',2),('2024-02-01',1),('unknown',1)]:
        scope=api['Scope'](table,table,route.keys,period=period)
        hits=[]
        api['search'](table,api['preferred'](table),'',threading.Event(),lambda r:hits.append(r) or True,scope=scope)
        assert len(hits)==n
    audit=api['evidence_audit'](table,threading.Event())
    assert audit==dict(total=11,visible=9,full=8,text=0,summary=1,blank=1,held=1,linked=9,month=8,day=7,media=dict(voice=0,image=0,video=0,file=0))
    def cli():
        output=io.StringIO()
        with patch.dict(api['main'].__globals__,root_folder=lambda:root),patch.object(sys,'argv',['local_tables.py','--audit']),contextlib.redirect_stdout(output):
            code=api['main']()
        return code,output.getvalue()
    code,summary=cli()
    assert code==0 and '共 11 行' in summary and '精确到日 7' in summary
    assert all(s not in summary for s in ['准备样品','同名','P2','conv_id','2024',td])
    stop=threading.Event();stop.set()
    try:api['evidence_audit'](table,stop)
    except ValueError:pass
    else:raise AssertionError('cancelled audit reported as complete')
    assert api['track_stats'](route,'',stop) is None
    for person in ('','unknown','self','0'):
        try:api['track_scope'](table,dict(meta,人物编号=person))
        except ValueError:pass
        else:raise AssertionError('uncertain speaker')
    extra=['[语音消息]','［图片］','【视频消息】','[文件]','[图片] 后面有文字','说明里提到[语音消息]']
    more=stream.getvalue()+''.join('A,P,2024/3/1,1,'+word+',\n' for word in extra)
    (root/api['FILES']['证据']).write_bytes(more.encode('utf-8'))
    marked=api['inspect'](root,'证据')
    with_media=api['evidence_audit'](marked,threading.Event())
    assert with_media['media']==dict(voice=1,image=1,video=1,file=1)
    assert with_media['visible']==11 and with_media['total']==17
    handling=api['track_stats'](api['track_scope'](marked,meta),'2024-01-30',threading.Event())
    assert handling['total']==9 and handling['media']==4
    code,summary=cli()
    assert code==0 and '媒体占位单列，语音 1，图片 1，视频 1，文件 1' in summary
    assert '后面有文字' not in summary
    (root/api['FILES']['证据']).write_bytes((stream.getvalue()+'bad,row').encode())
    code,failure=cli()
    assert code!=0 and 'bad' not in failure and '共 11' not in failure
checks=r"""
const assert=require('node:assert/strict');
const table=s=>Object.assign(new Blob([s]),{name:localSheetNames['证据']});
const src=table([
 'conv_id,person_id,证据编号,时间,direction,原文',
 'C1,P1,A,2025-04-19,other,最终签收',
 'C1,P1,B,2024-02-29T23:20:00-08:00,self,约定寄样',
 'C10,P1,C,2024-03-01,self,另一笔',
 'C1,P9,D,2024-03-01,self,同群他人',
 'C1,P1,E,2024-02-29 23:59:59,unknown,"再确认\n颜色"',
 'C1,P1,F,2024-03-04,other,先暂停',
 'C1,P1,G,2023/12/24,self,询问样品',
 'C1,P1,H,2024年3月,other,只有月份',
 'C1,P1,I,2025-02-29,other,无效日期',
 'C1,P1,J,2024-03-01,self,验证码已过期',
 'C1,P1,K,2019-12-31,other,最早一次',
 'C1,P1,L,2024年2月28日,other,前一天',
 'C1,P1,M,,other,没有时间',
 'C1,unknown,N,2024-02-29,self,人物未确认'
].join('\r\n'));
const yes=()=>true,nop=()=>{};
async function list(t,word,scope=null,period=''){
 const rows=[];
 for await(const page of csvPages(t,csvDefault(t),word,scope,yes,nop,4,period))rows.push(...page.batch);
 return rows;
}
async function run(){
 const shared=await csvInspect(table(__ROWS__));
 const audit=await csvAudit(shared,yes,nop);
 assert.deepEqual(audit,__AUDIT__);
 assert.equal(await csvAudit(shared,()=>false,nop),null);
 await assert.rejects(csvAudit(await csvInspect(table('时间,未知列\n1,x')),yes,nop),SheetFault);
 await assert.rejects(csvAudit(await csvInspect(table('时间,原文\n1,正常\n2')),yes,nop),SheetFault);
 const hit=(await list(shared,'颜色需核实'))[0];
 const same=await csvTrack(shared,hit,yes,nop);
 const {months,scope,anchor,...shape}=same;
 shape.months=Object.fromEntries(months.map(m=>[m.month,[m['本人'],m['其他'],m['未知']]]));
 assert.deepEqual(shape,__STATS__);
 const marked=await csvInspect(table(__MARKERS__));
 assert.deepEqual(await csvAudit(marked,yes,nop),__MARKERAUDIT__);
 const trail=await csvTrack(marked,(await list(marked,'颜色需核实'))[0],yes,nop);
 assert.equal(trail.media,4);assert.equal(trail.total,9);
 const t=await csvInspect(src);
 const origin=(await list(t,'约定寄样'))[0];
 assert.equal(origin.calendar,'2024-02-29');
 const stats=await csvTrack(t,origin,yes,nop);
 assert.deepEqual(stats.scope,[[0,'C1'],[1,'P1']]);
 assert.equal(stats.total,10);
 assert.equal(stats.held,1);
 assert.equal(stats.unknown,2);
 assert.equal(stats.before,'2024-02-28');
 assert.equal(stats.after,'2024-03-04');
 assert.equal(stats.same,2);
 assert.deepEqual(stats.months.map(x=>x.month),['2025-04','2024-03','2024-02','2023-12','2019-12']);
 assert.deepEqual(stats.months[2],{month:'2024-02','本人':1,'其他':1,'未知':1});
 assert(!JSON.stringify(stats).includes('寄样'));
 assert.deepEqual((await list(t,'',stats.scope,stats.after)).map(x=>x.value),['先暂停']);
 assert.deepEqual((await list(t,'',stats.scope,'unknown')).map(x=>x.value),['无效日期','没有时间']);
 assert.equal((await list(t,'',stats.scope,'2024-02')).length,3);
 assert.equal((await list(t,'签收',stats.scope,'2024-02')).length,0);
 assert.equal((await list(t,'',stats.scope,'2024-03')).length,2);
 await assert.rejects(list(t,'',stats.scope,'2024-03-99'),SheetFault);
 const uncertain=await csvTrack(t,(await list(t,'只有月份'))[0],yes,nop);
 assert(!uncertain.anchor&&!uncertain.before&&!uncertain.after);
 for(const bad of ['2024-2/01','2024/00/01','1/2/24','2025-02-29','0000-12','2024年12月9','2024-01-03 25:00','2025-01-01T00:00+27:00'])assert.equal(csvCalendar(bad),'');
 const item=(await list(t,'人物未确认'))[0];
 assert.equal(csvTrackKeys(t,item),null);
 await assert.rejects(csvTrack(t,item,yes,nop),SheetFault);
 for(const headers of ['conv_id,时间,原文,person_id,peer_id','person_id,时间,原文','conv_id,原文','conv_id,时间,原文,chat_id']){
  const other=await csvInspect(table(headers+'\n'));
  assert.equal(csvTrackKeys(other,origin),null);
 }
 const group=await csvInspect(table('conv_id,日期,is_me,正文\nG,2025-02-01,0,提问\nG,2025-02-03,1,答复\nG,2025-02-05,2,消息'));
 const groupStats=await csvTrack(group,(await list(group,'答复'))[0],yes,nop);
 assert.deepEqual(groupStats.months,[{month:'2025-02','本人':1,'其他':1,'未知':1}]);
 const large=await csvInspect(table('conv_id,时间,原文\n'+'C1,2024-02-01,记录\n'.repeat(12000)));
 let live=true;
 const interrupted=await csvTrack(large,origin,()=>live,()=>{live=false});
 assert.equal(interrupted,null);
 await ui();
}
"""
# Reuse the browser control adapter to exercise the actual event handlers.
adapter=panel['adapter'].split('async function setup()')[0]+r"""
async function ui(){
 localTablesGuide();
 const input=findEl('input');input.files=[src];await input.onchange();
 await click('只查证据表数量');
 assert(!JSON.stringify(all(content).map(x=>x.textContent)).includes('约定寄样'));
 assert(all(content).some(x=>x.textContent.includes('共 14 行')));
 const search=all(content).find(e=>e.type==='search');
 search.value='约定寄样';await click('搜索');
 function expand(){
  const item=all(content).find(e=>e.tag==='details'&&e.ontoggle);item.open=true;item.ontoggle();
 }
 expand();await click('回顾这段往来');
 assert(!findEl('span','约定寄样'));
 assert(findEl('button','上次 2024-02-28'));assert(!findEl('button','下次 2024-03-01'));
 await click('下次 2024-03-04');
 assert(findEl('span','先暂停'));assert(!findEl('span','同群他人'));
 await click('返回上次查询');await click('2024-02');
 assert(findEl('span','约定寄样'));assert(!findEl('span','人物未确认'));
 await click('返回上次查询');await click('查看日期未确认的记录');
 assert(findEl('span','无效日期'));assert(findEl('span','没有时间'));
 await click('返回上次查询');await click('返回上次查询');
 assert.equal(search.value,'约定寄样');
 expand();await click('回顾这段往来');
 window.dispatchEvent(new Event('secretarypause'));
 assert(!tool.open);assert(!findEl('button','2024-02'));
}
run().then(()=>console.log('PASS chronology, strict keys, calendar drill-down, no copied message text, cancellation and return')).catch(e=>{console.error(e);process.exitCode=1});
"""
panel['run_checks'](checks.replace('__ROWS__',json.dumps(stream.getvalue())).replace('__STATS__',json.dumps(stats)).replace('__AUDIT__',json.dumps(audit)).replace('__MARKERS__',json.dumps(more)).replace('__MARKERAUDIT__',json.dumps(with_media)),adapter)
