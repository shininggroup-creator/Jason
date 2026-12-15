// The preview has no chooser. Only the four embedded fixture objects can
// reach a table query. An example flag on its own is not proof of origin.
const previewSessions=new WeakMap();
function fromPreview(session){
 const files=previewSessions.get(session);
 return session===sheetDesk&&session?.example===true&&files?.length===4&&
  session.files.size===4&&files.every(([role,entry,original])=>
   session.files.get(role)===entry&&entry.file===original);
}
function showPreview(instant=false){
 const root=entryShell();
 const page=$('#deskWelcome');
 page.querySelector('.entryFoot').remove();
 page.querySelector('h1').textContent='微信秘书体验';
 page.querySelector('.entryArt p').textContent='核对约定，准备回复。';
 node(root,'h2','试着处理一条询价');
 node(root,'p','进入简报，点「逐条看称呼和原句」，再点「拟回复」。');
 const button=node(root,'button','用虚构示例体验',launch);
 button.className='deskFolder';
 button.style.cssText='width:100%;margin:16px 0 12px;font-size:17px';
 const info=node(root,'small','仅使用内置示例，不用登录微信，不选文件，不发送。');
 info.setAttribute('role','status');
 const help=node(root,'a','试用手机回执');help.href='/mobile/';
 help.style.cssText='display:block;padding:16px 0 6px;text-decoration:none;color:#075bc2;text-align:center';
 async function launch(){
  if(button.disabled||!button.isConnected||paused)return;
  const epoch=++deskEpoch;
  const live=()=>epoch===deskEpoch&&!paused&&!sheetDesk&&button.isConnected;
  button.disabled=true;info.textContent='正在准备虚构简报…';
  try{
   const fixtures=deskExamples();
   const files=await csvBatchHeaders(fixtures,live,undefined,true);
   if(!live())return;
   if(files?.size!==4||![...files.values()].every(t=>t.exampleVersion&&fixtures.includes(t.file)))throw Error();
   const originals=Array.from(files,([role,t])=>[role,t,t.file]);
   let scan=null;
   const data=await joinLocalSheets(files,live,()=>{},true,s=>{scan=s});
   if(!live())return;
   if(!data||!scan)throw Error();
   const session={files,data,example:true,note:'仅供体验，所有人物和往来均为虚构。',autoCheck:false,
    aliases:new Map(),photos:new Map()};
   previewSessions.set(session,originals);
   sheetDesk=session;
   bindDeskCircle(session);
   keepDeskCircle(session,scan);
   page.hidden=true;
   renderSheetDesk(0);
   page.replaceChildren();
   if(instant)$('#localDesk h1')?.blur();
   window.scrollTo(0,0);
  }catch{
   if(!button.isConnected||epoch!==deskEpoch)return;
   stopSheetDesk();page.hidden=false;button.disabled=false;
   info.textContent='未能打开示例，请重新点按或刷新。';
  }
 }
 if(instant)launch();
}
