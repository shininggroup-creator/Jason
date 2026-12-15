"""Synthetic same-name, local portrait, ambiguous-key and same-order checks."""
import csv
import io
import json
from dataclasses import replace
from pathlib import Path
import runpy
import tempfile
import threading

env=runpy.run_path(str(Path(__file__).with_name('test_sheet_panel.py')))
api=env['api']
examples={
    '订单号：AB-17 原定寄样':'AB-17', '订单 ＡＢ－１７ 改期':'AB-17',
    'Order #ab-17 changed':'AB-17','单号 Ab-17 已签收':'AB-17',
    '#AB-17 取消':'AB-17', 'Order No. X10':'X10', '订单 AB-170 改期':'AB-170',
    '订单 AB-17 / CD-17':'', '订单号AB-17、CD-12':'', '订单 AB-17 和 CD-20':'',
    '订单AB-17 #AB-18 变了':'','订单AB-17,AB-18':'','没有编号':'',
    '订单 AB-17 CD-10':'', '订单 ＡＢ－１７ 验证码':'', '订单 A':'', '订单 1234':'',
    'https://example.invalid/#AB-17':'','参看 www.example.invalid/#AB-17':'',
    'example.invalid/path#AB-17':'','链接＃AB-17':'', '查单 #AB-17':'AB-17',
    '订单ABCDEFGHIJKLMNOPQRSTUV1234':'', '型号AB-17':'','订单 AB-17.1':'',
}
for value,expected in examples.items():
    assert api['sheet_order'](value)==expected,value

def raw(rows):
    buf=io.StringIO()
    csv.writer(buf).writerows(rows)
    return buf.getvalue()

evidence=raw([
    ['conv_id','person_id','日期','原文','摘要'],
    ['C1','P1','2024-01-02','订单号：AB-17 原定寄样',''],
    ['C1','P1','2024-01-03','订单 AB-170 取消',''],
    ['C1','P2','2024-01-04','订单 AB-17 同群他人',''],
    ['C2','P1','2024-01-05','订单 AB-17 另一会话',''],
    ['C1','P1','2024-01-06','订单 AB-17 / CD-17 取消',''],
    ['C1','P1','2024-01-07','未写单号','订单 AB-17 摘要'],
    ['C1','P1','2024-01-08','订单 ＡＢ－１７ 改期',''],
    ['C1','P1','2024-01-08','请确认时间',''],
    ['C1','P1','2024-02-02','Order #ab-17 changed',''],
    ['C1','P1','2024-02-03','订单 AB-17 验证码',''],
])
people=raw([['conv_id','person_id','姓名'],['C1','P1','同名'],['C1','P2','同名']])
conflicts=['conv_id,姓名','person_id,姓名','conv_id,peer_id,姓名','conv_id,peer_id,person_id,姓名','chat_id,person_id,姓名']
with tempfile.TemporaryDirectory() as tmp:
    folder=Path(tmp)
    def table(name,text):
        (folder/api['FILES'][name]).write_bytes(text.encode())
        return api['inspect'](folder,name)
    t=table('证据',evidence)
    contact=table('人物',people)
    aliases={}
    keys={'会话编号':'C1','人物编号':'P1'}
    first=api['card_identity'](t,keys,aliases)
    assert first==api['card_identity'](contact,keys,aliases)
    assert first!=api['card_identity'](contact,dict(keys,人物编号='P2'),aliases)
    assert 'C1' not in first and 'P1' not in first
    for h in conflicts:
        other=table('人物',h+'\n')
        assert not tuple(api['shared_ids'](t,other))
        try:api['association'](t,other,keys)
        except ValueError:pass
        else:raise AssertionError('ambiguous IDs must block broader joins')
    order=api['order_scope'](t,keys,3,'订单号：AB-17 原定寄样')
    stats=api['track_stats'](order,'2024-01-02',threading.Event())
    assert stats['total']==3 and stats['after']=='2024-01-08'
    assert stats['months']=={'2024-01':[0,0,2],'2024-02':[0,0,1]}
    chosen=replace(order,period=stats['after'])
    hits=[]
    api['search'](t,3,'',threading.Event(),lambda hit:hits.append(hit) or True,scope=chosen)
    assert len(hits)==1 and '改期' in hits[0][1]
    for bad in (lambda:api['order_scope'](t,keys,4,'订单 AB-17 摘要'),
                lambda:api['search'](t,4,'',threading.Event(),lambda hit:True,scope=chosen)):
        try:bad()
        except ValueError:pass
        else:raise AssertionError('failed to lock the original column')

checks=r"""
const assert=require('node:assert/strict');
const file=(role,text)=>Object.assign(new Blob([text]),{name:localSheetNames[role]});
const evidence=file('证据',__EVIDENCE__),people=file('人物',__PEOPLE__);
async function run(){
 for(const [s,code] of Object.entries(__EXAMPLES__))assert.equal(csvOrder(s),code,s);
 const e=await csvInspect(evidence),p=await csvInspect(people);
 const keys={'会话编号':'C1','人物编号':'P1'},aliases=new Map();
 const a=csvCardIdentity(p,keys,aliases);
 assert.deepEqual(a,csvCardIdentity(e,keys,aliases));
 assert.notEqual(a.photoKey,csvCardIdentity(p,{...keys,'人物编号':'P2'},aliases).photoKey);
 assert(!a.label.includes('P1')&&!a.label.includes('C1'));
 assert.equal(csvCardIdentity(e,{...keys,'人物编号':'unknown'},aliases).photoKey,'');
 for(const h of __CONFLICTS__){
  const t=await csvInspect(file('人物',h+'\n'));
  assert.equal(csvBind(t,e,keys),null);assert.equal(csvBind(e,t,keys),null);
 }
 const hit={value:'订单号：AB-17 原定寄样',keys,column:'原文',calendar:'2024-01-02'};
 const order={code:'AB-17',index:3};
 const stats=await csvTrack(e,hit,()=>true,()=>{},order);
 assert.equal(stats.total,3);assert.equal(stats.after,'2024-01-08');
 assert.deepEqual(stats.months.map(m=>m['未知']),[1,2]);
 await assert.rejects(csvTrack(e,hit,()=>true,()=>{},{code:'AB-170',index:3}),SheetFault);
 await ui();
}
"""
adapter=env['adapter'].split('async function setup()')[0]+r"""
async function ui(){
 localTablesGuide();
 const input=findEl('input');input.files=[people,evidence];await input.onchange();
 const field=all(content).find(e=>e.type==='search'),selector=findEl('select');
 function expand(n=0){
  const item=all(content).filter(e=>e.tag==='details'&&e.ontoggle)[n];item.open=true;item.ontoggle();return item;
 }
 selector.value='人物';selector.onchange();field.value='同名';await click('搜索');
 const card=expand(),photo=all(card).find(e=>e.type==='file');
 photo.files=[{stub:'synthetic-photo'}];await photo.onchange();
 const faces=()=>all(content).filter(e=>e.tag==='canvas'&&e.kids.length===0);
 assert.equal(faces()[0].photo,null);
 await click('确认这张头像');assert.equal(faces()[0].photo,'synthetic-photo');assert.equal(faces()[1].photo,null);
 await click('取消本次匹配');assert(faces().every(el=>el.photo===null));
 assert(findEl('button','取消本次匹配').hidden);
 photo.files=[{stub:'bad-input'}];await photo.onchange();
 assert(findEl('button','确认这张头像').disabled);
 photo.files=[{stub:'synthetic-photo'}];await photo.onchange();
 await click('确认这张头像');
 await click('查证据');
 assert(faces().length>1&&faces().every(el=>el.photo==='synthetic-photo'));
 expand();await click('核对同单记录');
 assert(!findEl('button','下次 2024-01-03'));
 await click('下次 2024-01-08');
 assert(findEl('span','订单 ＡＢ－１７ 改期'));assert(!findEl('span','请确认时间'));
 assert.equal(all(content).filter(e=>e.tag==='select')[1].disabled,true);
 await click('返回上次查询');await click('返回上次查询');
 assert.equal(all(content).filter(e=>e.tag==='select')[1].disabled,false);
 await click('返回上次查询');assert.equal(faces()[0].photo,'synthetic-photo');
 await click('停止并清空');field.value='同名';await click('搜索');assert(faces().every(el=>el.photo===null));
 const replacement=expand();const next=all(replacement).find(e=>e.type==='file');
 next.files=[{stub:'synthetic-photo'}];await next.onchange();await click('确认这张头像');
 await input.onchange();
 const fresh=all(content).find(e=>e.type==='search'),freshSelector=findEl('select');
 freshSelector.value='人物';freshSelector.onchange();fresh.value='同名';await click('搜索');
 assert(faces().length===2&&faces().every(el=>el.photo===null));
 const pick=all(expand()).find(e=>e.type==='file');
 pick.files=[{stub:'synthetic-photo'}];
 const pending=pick.onchange();
 window.dispatchEvent(new Event('secretarypause'));await pending;
 assert(!tool.open&&!findEl('canvas')&&!findEl('button','确认这张头像'));
}
run().then(()=>console.log('PASS synthetic name collisions, explicit photo confirmation, scope reset and exact order history')).catch(e=>{console.error(e);process.exitCode=1});
"""
for k,v in [('EVIDENCE',evidence),('PEOPLE',people),('EXAMPLES',examples),('CONFLICTS',conflicts)]:
    checks=checks.replace('__'+k+'__',json.dumps(v))
env['run_checks'](checks,adapter)
