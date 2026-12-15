'use strict';
// Same CSV engine as the browser, used only on the PC where the exports live.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const vm = require('node:vm');
const expected = '68d0c81a31a4c782c0e02927751f64e17a9af4b29278c3df2c13f603281de45a';

function engine() {
  const html = fs.readFileSync(path.join(__dirname, '..', 'Secretary.html'), 'utf8').replace(/\r\n/g, '\n');
  const core = html.split('// LOCAL_CSV_CORE\n')[1]?.split('// END_LOCAL_CSV_CORE')[0];
  if (!core || crypto.createHash('sha256').update(core).digest('hex') !== expected)
    throw new Error('version');
  const context = vm.createContext({TextDecoder, TextEncoder}, {codeGeneration: {strings:false, wasm:false}});
  return vm.runInContext(core + '\n({localSheetNames,csvBatchHeaders,joinLocalSheets,localSheetReceipt,csvCheckFlow,csvFlowReceipt,csvCheckDetails,SheetFault,CsvBatchFault})', context);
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
class LocalCheckError extends Error {}
function fileIssue(err) {
  if (err?.code==='ENOENT') return '未找到文件';
  if (['EPERM','EACCES','EBUSY'].includes(err?.code)) return '无法只读打开，请检查文件权限或占用';
  if (err?.message==='file') return '不是可核对的独立普通文件，请排查链接';
  if (err?.message==='changed'||err?.message==='short read') return '读取期间发生变化，请重新核对';
  return '读取失败，请确认文件在本机可读';
}
async function inspectFolder(folder,notify=()=>{},checkFlow=false) {
  let api;
  try {api=engine();} catch {throw new LocalCheckError('程序版本校验未通过，请使用同一版完整文件。');}
  const opened=[],problems=[];
  try {
    for (let here=path.resolve(folder);;here=path.dirname(here)) {
      let st;
      try {st=fs.lstatSync(here);}
      catch (error) {
        throw new LocalCheckError(error.code==='ENOENT'?'未找到约定的本机整理目录。':'本机整理目录不可读。');
      }
      if (!st.isDirectory() || st.isSymbolicLink()) throw new LocalCheckError('请使用本机普通目录，不通过链接。');
      if (here===path.dirname(here)) break;
    }
    for (const [role,name] of Object.entries(api.localSheetNames)) {
      try {
        const src=openCsv(folder,name);
        opened.push({role,src});
        if (!src.file.size) problems.push(role+'表为空文件');
      } catch (error) {problems.push(role+'表 · '+fileIssue(error));}
    }
    if (problems.length) throw new LocalCheckError(problems.join('。')+'。未读取表格内容。');
    const files=await api.csvBatchHeaders(opened.map(x=>x.src.file),()=>true,role=>notify(role+'表 · 核对表头'));
    function stable() {
      for (const {role,src} of opened) {
        try {src.verify();} catch (err) {throw new LocalCheckError(role+'表 · '+fileIssue(err)+'。未输出部分结果。');}
      }
    }
    let last='';
    const mark=(label,pct)=>{
      const step=label+' · '+Math.floor(pct/10)*10+'%';
      if (step!==last) {notify(step);last=step;}
    };
    const data=await api.joinLocalSheets(files,()=>true,(role,pct)=>mark(role+'表',pct));
    stable();
    const lines=api.localSheetReceipt(data);
    if (!checkFlow) return {lines,passed:null};
    const flow=await api.csvCheckFlow(files,data,()=>true,(label,pct)=>mark('查询抽查 · '+label,pct));
    stable();
    const details=api.csvCheckDetails(data,flow,'命令行');
    return {lines:[...lines,...api.csvFlowReceipt(flow)],passed:flow.passed,summary:details.text,receipt:details.receipt};
  } catch (error) {
    if (error instanceof LocalCheckError) throw error;
    if (error instanceof api.CsvBatchFault) {
      const blocked=new LocalCheckError(error.message);
      blocked.summary=error.summary;
      throw blocked;
    }
    if (error instanceof api.SheetFault) {
      const text=error.message;
      const role=/^(月度表|人物表|群分类表|证据表|月报|跟进|找人|来源回查|群分类)/.exec(text)?.[1];
      if (role) throw new LocalCheckError(role+'核对失败，请检查格式、数据行和文件状态。未输出部分结果。');
      throw new LocalCheckError('四表格式、范围或总数核对失败。未输出部分结果。');
    }
    throw new LocalCheckError('无法核对四表。请确认四份文件可读且未被替换。');
  } finally {
    for (const {src} of opened) src.close();
  }
}
async function verifyFolder(folder,notify=()=>{}) {
  return (await inspectFolder(folder,notify)).lines;
}
// --summary uses the same file guards and query path, with no progress log.
async function reportFolder(folder,mode,emit) {
  if (!['--summary','--verify-flow','--receipt',''].includes(mode)) throw new Error('mode');
  const compact=mode==='--summary'||mode==='--receipt';
  if (!compact) emit('V0.360 · Windows 本机四表核对');
  let result;
  try {result=await inspectFolder(folder,msg=>{if (!compact) emit(msg);},!!mode);}
  catch (error) {
    if (mode==='--receipt') {
      emit(JSON.stringify({schema:'WX-LOCAL-001/1',version:'0.360',exitCode:1,state:'核对中断',next:'请在本机运行 --summary 查看原因'}));
      return 1;
    }
    if (compact&&error instanceof LocalCheckError&&error.summary)
      throw new LocalCheckError(error.summary);
    throw error;
  }
  if (!compact) {
    for (const line of result.lines) emit(line);
    emit('四表只读核对结束。请检查未匹配数和待核项，再在秘书页面查询。');
  }
  const exitCode=mode&&result.passed!==5?3:0;
  if (mode==='--receipt') emit(JSON.stringify({...result.receipt,exitCode}));
  else if (mode) emit(result.summary);
  return exitCode;
}
module.exports={verifyFolder,inspectFolder,reportFolder};
if (require.main===module) {
  (async()=>{
    const root=process.env.LOCALAPPDATA||'';
    const mode=process.argv[3]??'';
    if (process.argv.length!==(mode?4:3)||process.argv[2]!=='--local'||process.platform!=='win32'||
        !/^[a-z]:[\\/]/i.test(root)||!path.isAbsolute(root)) throw new Error('local');
    process.exitCode=await reportFolder(path.join(root,'WeChatSecretary'),mode,msg=>console.log(msg));
  })().catch(error=>{
    console.error(error instanceof LocalCheckError?error.message:'请在 Windows 本机使用同一版本的完整试用包运行。');
    process.exitCode=1;
  });
}
