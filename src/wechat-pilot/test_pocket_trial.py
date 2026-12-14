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
node=shutil.which('node')
if not node:raise RuntimeError('Node.js 18+ required')
subprocess.run([node,'-'],input=prefix+source+end,encoding='utf-8',check=True)
