'use strict';
// Same CSV engine as the browser, used only on the PC where the exports live.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const vm = require('node:vm');
const expected = 'ca580bdb5a981ed610333a6d8fc3ae6735c0dd9b2d261cb02114edaeb20eba69';

function engine() {
  const html = fs.readFileSync(path.join(__dirname, '..', 'Secretary.html'), 'utf8').replace(/\r\n/g, '\n');
  const core = html.split('// LOCAL_CSV_CORE\n')[1]?.split('// END_LOCAL_CSV_CORE')[0];
  if (!core || crypto.createHash('sha256').update(core).digest('hex') !== expected)
    throw new Error('version');
  const context = vm.createContext({TextDecoder, TextEncoder}, {codeGeneration: {strings:false, wasm:false}});
  return vm.runInContext(core + '\n({localSheetNames,csvInspect,joinLocalSheets,localSheetReceipt,SheetFault})', context);
}

function stamp(st) {
  return [st.dev,st.ino,st.size,st.mtimeNs,st.ctimeNs].join(':');
}
function openCsv(folder,name) {
  const file = path.join(folder,name);
  const snapshot = () => {
    const st = fs.lstatSync(file,{bigint:true});
    if (!st.isFile() || st.isSymbolicLink() || st.nlink!==1n || st.size>BigInt(Number.MAX_SAFE_INTEGER))
      throw new Error('file');
    return st;
  };
  const before = snapshot();
  const fd = fs.openSync(file,fs.constants.O_RDONLY | (fs.constants.O_NOFOLLOW || 0));
  const verify = () => {
    const disk = snapshot();
    if (stamp(disk)!==stamp(before) || stamp(fs.fstatSync(fd,{bigint:true}))!==stamp(before))
      throw new Error('changed');
  };
  try {verify();} catch (err) {fs.closeSync(fd); throw err;}
  const size = Number(before.size);
  const slice = (from,end) => ({arrayBuffer() {
    const length = Math.min(end,size)-from;
    if (length<0 || from<0 || length>131072) throw new Error('range');
    const arr = new Uint8Array(length);
    for (let pos=0; pos<length;) {
      const count = fs.readSync(fd,arr,pos,length-pos,from+pos);
      if (!count) throw new Error('short read');
      pos+=count;
    }
    return arr.buffer;
  }});
  return {file:{name,size,slice},verify,close:()=>fs.closeSync(fd)};
}
async function verifyFolder(folder,notify=()=>{}) {
  const api=engine(), files=new Map(), opened=[];
  try {
    for (let here=path.resolve(folder);;here=path.dirname(here)) {
      const st=fs.lstatSync(here);
      if (!st.isDirectory() || st.isSymbolicLink()) throw new Error('folder');
      if (here===path.dirname(here)) break;
    }
    for (const [role,name] of Object.entries(api.localSheetNames)) {
      notify(role+'表 · 核对表头');
      const src=openCsv(folder,name);
      opened.push(src);
      files.set(role,await api.csvInspect(src.file));
    }
    let last='';
    const data=await api.joinLocalSheets(files,()=>true,(role,pct)=>{
      const step=role+'表 · '+Math.floor(pct/10)*10+'%';
      if (step!==last) {notify(step);last=step;}
    });
    for (const f of opened) f.verify();
    return api.localSheetReceipt(data);
  } catch (error) {
    if (error instanceof api.SheetFault) throw new Error('CSV · '+error.message);
    throw new Error('无法核对四表。请确认四份文件均在本机、未被替换、没有链接且可读。');
  } finally {
    for (const f of opened) f.close();
  }
}
module.exports={verifyFolder};
if (require.main===module) {
  (async()=>{
    const root=process.env.LOCALAPPDATA||'';
    if(process.argv.length!==3||process.argv[2]!=='--local'||process.platform!=='win32'||
       !/^[a-z]:[\\/]/i.test(root)||!path.isAbsolute(root)) throw new Error('local');
    console.log('V0.327 · Windows 本机四表核对');
    const lines=await verifyFolder(path.join(root,'WeChatSecretary'),msg=>console.log(msg));
    for (const line of lines) console.log(line);
    console.log('四表只读核对结束。请检查未匹配数和待核项，再在秘书页面查询。');
  })().catch(error=>{
    console.error(/^CSV · |^无法核对四表/.test(error.message)?error.message:
      '请在 Windows 本机使用同一版本的完整试用包运行。');
    process.exitCode=1;
  });
}
