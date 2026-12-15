"""Two isolated UI adapters using the production JWB/JWR code and WebCrypto. No files or network."""
from pathlib import Path
import shutil
import subprocess

html=Path(__file__).with_name('Secretary.html').read_text(encoding='utf-8')
def block(a,b):
    start=html.index(a)
    return html[start:html.index(b,start)]
def line(prefix):
    return next(l for l in html.splitlines() if l.startswith(prefix))

source='\n'.join([
    line('const deviceVersion='),line('const billDate='),line('const privateDraft='),
    line('const sensitiveExcerpt='),block('function paymentParts(','function linkPaymentContext('),
    block('function localStamp(','function prepareReminder('),
    block('const encoder=new TextEncoder(), magic=', 'function unpack('),
    block('function readMessageBytes(', 'function presentMessageFile('),
    block('function messageTransfer(', 'function bindWechat('),
    block('function pocketTrialRows(', 'function scheduledOn('),
])
assert '测试勾选和排重' in html and 'pocketTrialStart' in source
assert 'fetch(' not in source and 'localStorage' not in source and 'indexedDB' not in source
prefix=r"""
const assert=require('node:assert/strict');
const {webcrypto:crypto,randomBytes}=require('node:crypto');
const {File}=require('node:buffer');
if(!globalThis.crypto)Object.defineProperty(globalThis,'crypto',{value:crypto});
function setup(pocketOnly){
 class Element {
  constructor(tag,text=''){this.tag=tag;this.textContent=text;this.children=[];this.value='';this.files=[];this.hidden=false}
  get isConnected(){return this===content||!!this.parentElement?.isConnected}
  append(x){
   if(typeof x==='string'){this.textContent+=x;return}
   x.remove();x.parentElement=this;this.children.push(x);
  }
  remove(){
   if(!this.parentElement)return;
   const a=this.parentElement.children;
   a.splice(a.indexOf(this),1);this.parentElement=null;
  }
  replaceChildren(){for(const kid of this.children)kid.parentElement=null;this.children=[]}
  setAttribute(k,v){this[k]=v}
  querySelector(q){return all(this).find(e=>q===e.tag||q==='.'+e.className)}
  focus(){}
  scrollIntoView(){}
 }
 const all=p=>[p,...p.children.flatMap(all)];
 const content=new Element('section'),tool={open:true},downloads=[];
 let pauseEpoch=0,paused=false;
 function node(parent,tag,text='',action){
  const x=new Element(tag,text);parent.append(x);if(action)x.onclick=action;return x
 }
 function openTool(title,note){content.replaceChildren();node(content,'h1',title);node(content,'p',note)}
 function action(label,fn){return node(content,'button',label,fn)}
 function downloadText(name,type,blob){downloads.push({name,type,blob})}
 function $(q){throw Error('unexpected private UI read: '+q)}
 const find=label=>all(content).find(e=>e.tag==='button'&&e.textContent===label);
 function click(label){
  const b=find(label);assert(b&&b.isConnected&&!b.disabled,label);
  return b.onclick()
 }
 const checks=()=>all(content).filter(e=>e.type==='checkbox');
 const has=s=>all(content).some(e=>e.textContent.includes(s));
 function toggle(i){
  const e=checks()[i];e.checked=!e.checked;e.onchange({target:e})
 }
 function begin(label,key){
  for(const e of all(find(label).parentElement).filter(e=>e.type==='password'))e.value=key;
  return click(label);
 }
 async function save(label,key){
  const box=find(label).parentElement;
  const secret=all(box).filter(e=>e.type==='password');
  assert.equal(secret.length,2);
  for(const e of secret)e.value=key;
  const n=downloads.length;
  await click(label);assert.equal(downloads.length,n+1);
  assert(secret.every(e=>!e.value));
  const {name,blob}=downloads.at(-1);return new File([blob],name);
 }
 async function load(f,key,receipt=false){
  const label=receipt?'校验核对回执':'解密查看简报';
  if(!receipt)pocketPlan(undefined,f);
  const box=find(label).parentElement;
  const secret=all(box).find(e=>e.type==='password');
  const input=all(box).find(e=>e.type==='file');
  input.files=[f];secret.value=key;
  await click(label);assert.equal(secret.value,'');
 }
"""
end=r"""
 return {start:pocketTrialStart,has,find,save,load,toggle,checks,click,downloads,begin,
  oldBrief:()=>messageTransfer(content,pocketTrialRows('V0.331'),null,false,false,true,null,null,null,null,()=>{}),
  guarded:()=>messageTransfer(content,pocketTrialRows(),null,false,false,true,null,null,null,()=>false),
  reset:()=>{content.replaceChildren();pauseEpoch++},
  version:deviceVersion,
  ordinary:()=>messageTransfer(content,[['2026-01-01T09:00',Date.UTC(2026,0,1,9),'合成工作']],null,false,false,true)};
}
async function test(){
 const pc=setup(false),phone=setup(true),other=setup(false);
 const a=randomBytes(18).toString('hex'),b=randomBytes(18).toString('hex');
 pc.start();
 assert(!pc.find('核对本轮手机回执'));
 const old=await pc.save('下载加密简报',a);
 const start=await pc.save('下载加密简报',a);
 assert.equal(start.name,'Pocket-trial.jwb');
 assert.equal((await start.slice(0,4).text()),'JWB1');assert(!(await start.text()).includes('核对样品颜色'));
 await pc.click('核对本轮手机回执');assert.equal(pc.checks().length,2);
 await phone.load(start,b);assert(phone.has('解密校验失败'));assert(!phone.checks().length);
 await phone.load(start,a);assert(phone.has('手机只勾第一项'));
 phone.toggle(0);assert(phone.has('已核对 1 / 2'));
 const receipt=await phone.save('下载加密回执',b);
 const second=await phone.save('下载加密回执',b);
 assert.equal((await receipt.slice(0,4).text()),'JWR1');
 assert(!(await receipt.text()).includes('核对样品颜色'));
 await other.load(old,a);await other.load(receipt,b,true);
 assert(other.has('无法匹配')&&!other.find('合并并继续核对'));
 const corrupt=new Uint8Array(await receipt.arrayBuffer());
 corrupt[corrupt.length-1]^=1;
 await pc.load(new File([corrupt],'corrupt.jwr'),b,true);assert(pc.has('无法匹配'));
 assert.deepEqual(pc.checks().map(e=>e.checked),[false,false]);
 await pc.load(receipt,b,true);assert(pc.has('可补入 1 项'));
 pc.click('合并并继续核对');assert(pc.has('首次合并已补入'));
 assert.deepEqual(pc.checks().map(e=>e.checked),[true,false]);
 assert(!pc.find('下载勾选核对结果'));
 await pc.load(second,b,true);assert(pc.has('无法验证首次补入'));
 pc.click('保留本页进度');assert(!pc.find('下载勾选核对结果'));
 await pc.load(receipt,b,true);assert(pc.has('可补入 0 项'));
 pc.click('合并并继续核对');assert(pc.has('重复补入 0 项'));
 assert.deepEqual(pc.checks().map(e=>e.checked),[true,false]);
 pc.click('下载勾选核对结果');
 assert.deepEqual(JSON.parse(pc.downloads.at(-1).blob),{
  format:'pocket-trial/1',version:pc.version,synthetic:true,items:2,firstAdded:1,repeatedAdded:0,
  hardwareVerified:false,wechatVerified:false});
 pc.toggle(1);assert(!pc.find('下载勾选核对结果'));
 await other.load(start,a);
 other.toggle(0);
 await other.load(receipt,b,true);other.click('合并并继续核对');
 assert(!other.find('下载勾选核对结果'));
 await other.load(start,a);await other.load(receipt,b,true);other.click('合并并继续核对');
 other.click('撤销本次合并');assert(!other.has('首次合并已补入'));
 phone.toggle(1);
 const both=await phone.save('下载加密回执',b);
 await other.load(both,b,true);assert(other.has('无法验证首次补入'));
 other.click('合并并继续核对');assert(!other.find('下载勾选核对结果'));
 const pending=setup(false);
 pending.start();
 const run=pending.begin('下载加密简报',a);assert(pending.has('正在本机处理'));
 pending.reset();await run;
 const stale=setup(false);stale.guarded();await stale.begin('下载加密简报',a);
 assert.equal(stale.downloads.length,0);assert(stale.has('已变化'));
 assert.equal(pending.downloads.length,0);
 const earlier=setup(false);earlier.oldBrief();
 const prior=await earlier.save('下载加密简报',a);
 await phone.load(prior,a);
 assert(phone.has('测试简报版本不同')&&phone.has('V0.331')&&phone.checks().length===0);
 assert(!phone.find('下载加密回执')&&!phone.find('下载勾选核对结果'));
 const normal=setup(false);normal.ordinary();
 const file=await normal.save('下载加密简报',a);
 assert.equal(file.name,'Pocket.jwb');await phone.load(file,a);
 assert(!phone.has('虚构事项')&&phone.checks().length===1);
 phone.toggle(0);const plain=await phone.save('下载加密回执',b);
 await phone.load(plain,b,true);phone.click('合并并继续核对');
 assert(!phone.find('下载勾选核对结果')&&phone.has('已核对 1 / 1'));
}
test().then(()=>console.log('PASS encrypted brief, receipt matching, replay, duplicate prevention, undo and ordinary brief')).catch(err=>{console.error(err.stack);process.exitCode=1});
"""
# Execute only the decoded receipt boundary here. The separate case below covers WebCrypto.
adapter=r"""
function check(result,reason){if(!result)throw Error(reason)}
let calls=0;
class Element {
 constructor(tag,text=''){
  this.tag=tag;this.textContent=text;this.children=[];this.value='';this.hidden=false;
  this.classList={toggle:()=>{}};
 }
 get isConnected(){return this===content||!!this.parentElement?.isConnected}
 append(x){
  if(typeof x==='string'){this.textContent+=x;return}
  x.remove();x.parentElement=this;this.children.push(x);
 }
 remove(){
  if(!this.parentElement)return;
  const a=this.parentElement.children;
  a.splice(a.indexOf(this),1);this.parentElement=null;
 }
 replaceChildren(){for(const kid of this.children)kid.parentElement=null;this.children=[]}
 setAttribute(k,v){this[k]=v}
 querySelector(q){return all(this).find(e=>q===e.tag||q==='.'+e.className)}
 add(x){this.append(x)}
 closest(){return this.parentElement}
 focus(){}
 scrollIntoView(){}
}
class Option extends Element {constructor(text,value){super('option',text);this.value=value}}
const all=p=>[p,...p.children.flatMap(all)];
const content=new Element('section'),tool={open:true};
let pauseEpoch=0,paused=false,pocketOnly=false,openBrief,openReply;
const source={dataset:{}},deviceVersion='test',contacts=new Set(['甲店','乙店']),workItems=[];
function $(q){if(q!=='#source')throw Error('unexpected lookup');return source}
function profile(){return {group:'工作',photo:null}}
function privateEntry(){return false}
function contactHeld(){return false}
function doneWork(w){return w.stage==='已完成'}

function inspectFace(){}
function face(){}
function localStamp(d){return d.toISOString().slice(0,16)}
function node(parent,tag,text='',action){
 const x=new Element(tag,text);parent.append(x);if(action)x.onclick=action;return x
}
function openTool(title,note){content.replaceChildren();node(content,'h1',title);node(content,'p',note)}
function action(label,fn){return node(content,'button',label,fn)}
function messageTransfer(parent,payload,receive,_a,_b,type){
 calls++;
 const pane=node(parent,'details','');pane.className='singleTransfer';
 if(!receive)return;
 if(type===true)openBrief=receive;
 else if(type==='receipt')openReply=receive;
 else throw Error('unexpected type')
}
const find=label=>all(content).find(e=>e.tag==='button'&&e.textContent===label);
function click(label){
 const b=find(label);check(b&&b.isConnected&&!b.disabled&&!b.hidden,label);return b.onclick()
}
const checks=()=>all(content).filter(e=>e.type==='checkbox');
const has=s=>all(content).some(e=>e.textContent.includes(s));
function toggle(i){
 const e=checks()[i];check(e&&!e.disabled,'toggle '+i);e.checked=!e.checked;e.onchange({target:e})
}
const states=()=>checks().map(e=>Number(e.checked)).join('');
const scope=()=>all(content).find(x=>x.tag==='select');
const when='2026-01-03T09:00',digest='a'.repeat(64),hash='b'.repeat(64);
const row=(name,subject='核对交期')=>[when,Date.parse(when+'Z'),subject,name===null?null:[name,null]];
const regular=[row('甲店'),row('乙店'),row('甲店','核对数量')];
async function begin(rows=regular,faces=true){
 pocketPlan('2026-01-03',{});
 await openBrief(rows,digest,faces,()=>true,faces);
}
const receipt=(bits,stamp=hash)=>openReply([digest,Array.from(bits,ch=>ch==='1')],stamp);
const merge='合并并继续核对',keep='保留本页进度',undo='撤销本次合并',revert='撤销上次核对';
"""
review=r"""
async function testSelection(){
 let runs=0;
 for(let base=0;base<8;base++)for(let other=1;other<8;other++){
  const bits=n=>n.toString(2).padStart(3,'0');
  const available=other&~base;
  for(let subset=0;subset<8;subset++){
   if(subset&~available)continue;
   await begin();
   for(const [i,ch] of [...bits(base)].entries())if(ch==='1')toggle(i);
   receipt(bits(other));
   check(checks().length===bits(available).split('1').length-1,'candidate count');
   let index=0;
   for(let mask=4;mask;mask>>=1){
    if(!(mask&available))continue;
    if(!(mask&subset))toggle(index);
    index++;
   }
   if(!subset&&available){
    check(find(merge).disabled,'empty merge');
    click(keep);check(states()===bits(base),'keep changes');
   }else{
    click(merge);
    check(states()===bits(base|subset),'subset '+[base,other,subset]);
    if(subset){click(undo);check(states()===bits(base),'undo subset')}
   }
   runs++;
  }
 }
 await begin();
 scope().value='1';scope().onchange();toggle(1);click('只看未核对');
 receipt('100');click(keep);
 check(!find(revert).hidden&&scope().value==='1'&&find('显示全部事项'),'keep history');
 receipt('100');check(states()==='0'&&find(merge).disabled&&has('不在当前联系人范围'),'outside only');
 toggle(0);click(merge);
 check(states()==='110'&&find(undo),'first');
 const stale=find(undo);
 receipt('100');click(merge);
 check(states()==='110'&&find(undo),'repeat');
 receipt('100');click(keep);
 check(states()==='110'&&find(undo),'keep undo');
 stale.onclick();check(states()==='110','stale rollback');
 click(undo);check(states()==='010'&&scope().value==='1'&&find('显示全部事项'),'restore scope');
 click(revert);check(states()==='000'&&scope().value==='1'&&find('只看未核对'),'restore manual history');
 await begin();
 toggle(0);toggle(0);
 receipt('101');check(states()==='01'&&has('曾手动取消'),'manual caution');
 click('只看可补入');check(all(content).find(e=>e.textContent.startsWith('未核对 · ')).parentElement.hidden,'filter');
 click('显示整份回执');click('全部暂缓');check(find(merge).disabled,'hold all');
 click('只选无提示项');check(states()==='01','hold cleared');
 click(merge);check(states()==='001','partial');
 receipt('101');check(states()==='0'&&find(merge).disabled,'persist manual caution');
 toggle(0);click(merge);check(states()==='101','confirm cleared');
 click(undo);check(states()==='001','restore partial');
 await begin();toggle(0);click(revert);receipt('100');check(states()==='1','undo clears caution');
 await begin([row('甲店'),row('乙店'),row('甲店')]);
 receipt('111');check(states()==='010'&&has('相同安排'),'duplicates held');
 toggle(2);click(merge);check(states()==='011','original index');
 await begin([row(null),row('乙店'),row(null)]);
 receipt('101');check(states()==='00'&&find(merge).disabled,'duplicate anonymous');
 toggle(1);click(merge);check(states()==='001','explicit duplicate');
 await begin();scope().value='0';scope().onchange();receipt('111');
 check(states()==='101'&&has('其他范围有 1 项'),'scoped offer');
 click('全部暂缓');click('只选无提示项');check(states()==='101','bulk respects scope');
 click(merge);check(states()==='101'&&scope().value==='0','scope preserved');
 click(undo);check(states()==='000'&&scope().value==='0','restore membership');
 await begin([row(null),row('乙店')]);scope().value='0';scope().onchange();receipt('11');
 check(states()==='10'&&has('当前只看“未附代号”'),'anonymous group');
 click(keep);check(states()==='00','cancel scoped');
 await begin();toggle(1);
 for(const payload of [['c'.repeat(64),[true,true,false]],[digest,[true,1,false]],[digest,[false,false,false]],[digest,[true]]]){
  let blocked=false;
  try{openReply(payload,hash)}catch{blocked=true}
  check(blocked&&states()==='010','invalid receipt');
 }
 let task={source:null,scope:'工作',party:'甲店',subject:'核对交期',startAt:when,stage:'待处理'};
 workItems.push(task,{...task,party:'乙店',stage:'已完成'},{...task,subject:'核对数量',startAt:'2026-01-07T09:00'});
 await begin();receipt('111');
 const before=JSON.stringify(workItems);
 click('对照本机工作');
 check(states()==='100'&&has('可能已改期')&&has('已结束'),'work differences');
 toggle(1);click('重新对照本机工作');check(states()==='110','explicit override');
 check(before===JSON.stringify(workItems),'work untouched');
 task.stage='暂停';click(merge);
 check(states()==='010'&&has('未合并')&&has('已暂停'),'changed while reviewing');
 task.stage='待处理';click('重新对照本机工作');
 check(states()==='010','no forced choice');click('只选无提示项');
 check(states()==='100','safe batch');
 const stable=JSON.stringify(workItems);click(merge);check(states()==='100'&&stable===JSON.stringify(workItems),'no writeback');
 await begin();receipt('111');const old=find(merge);click(keep);
 old.onclick();check(states()==='000','stale merge');
 receipt('010');const dismissed=find(merge);
 paused=true;dismissed.onclick();check(!!find(keep),'paused');
 paused=false;pauseEpoch++;dismissed.onclick();check(!!find(keep),'pause epoch');
 await begin();receipt('010');tool.open=false;find(merge).onclick();check(!!find(keep),'closed');tool.open=true;
 pocketOnly=true;await begin();receipt('101');check(!find('对照本机工作'),'no local phone read');
 click(merge);check(states()==='101','phone merge');pocketOnly=false;
 source.dataset.demo='true';await begin();receipt('111');check(!find('对照本机工作'),'no demo read');
 source.dataset.demo='false';
 await begin(pocketTrialRows(),false);receipt('10');check(checks().length===0,'fixed fixture');
 click(merge);check(has('首次合并已补入'),'first proof');
 receipt('10','d'.repeat(64));check(has('无法验证首次补入'),'new file');
 click(keep);receipt('10');click(merge);check(has('重复补入 0 项'),'same proof');
 click(undo);check(states()==='00'&&!find('下载勾选核对结果'),'trial undo');
 await begin(Array.from({length:100},(_,i)=>row('甲店','样品'+i)));
 toggle(0);toggle(0);for(let i=1;i<30;i++)toggle(i);
 receipt('1'.repeat(100));check(checks().length===71&&states().startsWith('0'),'hold beyond undo limit');
 click(merge);check(states()==='0'+'1'.repeat(99),'100 items');
 const prior=JSON.stringify(workItems),transferCount=calls;
 const initialHandler=openReply;
 await pocketPlan(undefined,null,null,null,'',true);
 check(states()==='0010'&&find('查看示例回执'),'demo');
 click('查看示例回执');check(states()==='01'&&!find('对照本机工作'),'demo separation');
 toggle(0);click(merge);check(states()==='1110','demo add');
 click('查看示例回执');check(has('可补入 0 项'),'demo repeat');
 click(merge);click(undo);check(states()==='0010','demo restore');
 toggle(3);click('重新练习');check(states()==='0010','demo restart');
 check(JSON.stringify(workItems)===prior&&initialHandler===openReply&&transferCount===calls,'demo isolation');
 return runs;
}
testSelection().then(n=>{check(n===117,'combination count');console.log('PASS',n,'selection combinations, history, recheck and isolated rehearsal')}).catch(err=>{console.error(err.stack);process.exitCode=1});
"""
checks='\n'.join([line('const billDate='),line('const privateDraft='),line('const sensitiveExcerpt='),
                  block('function paymentParts(','function linkPaymentContext('),
                  block('function comparePocketRows(', 'function scheduledOn(')])
node=shutil.which('node')
if not node:raise RuntimeError('Node.js 18+ required')
subprocess.run([node,'-'],input=adapter+checks+review,encoding='utf-8',check=True)

subprocess.run([node,'-'],input=prefix+source+end,encoding='utf-8',check=True)
