"""Build a local-only, file-picker WX1 audit with the app's structural checks."""
from pathlib import Path
import re

def build():
    src = (Path(__file__).resolve().parents[1] / 'Secretary.html').read_text(encoding='utf8')
    version = re.search(r"const deviceVersion='(V0[.]\d+)'", src)[1]
    def take(start, end):
        i = src.index(start)
        return src[i:src.index(end, i)]
    checks = take('function wxLedger()', 'function helpLabels(') + take('function wxNumberCheck(', 'function wxHandoff(') + take('function wxSequenceGaps(', 'function wxReceipt(')
    parser = take('function readWxBatch(', '  if(structureOnly)continue;')
    parser += """
  tally[kind]++;
  if(tz==='unknown')tally.unknownZone++;
  if(d==='unknown')tally.unknownSender++;
 }
 return n;
}
"""
    return PAGE.replace('@VERSION@',version).replace('@VALIDATION@',checks+parser)

PAGE = r'''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'none'; base-uri 'none'; form-action 'none'">
<title>微信秘书 · 本机核对</title>
<style>
body{margin:0 auto;max-width:680px;padding:6vh 5vw;background:#f5f5f7;color:#19191b;font:16px/1.65 system-ui}
main{background:white;border-radius:24px;padding:clamp(18px,5vw,36px);box-shadow:0 8px 30px #00000008}
h1{font-size:29px;margin:.25em 0}small,p{color:#505057}small{display:block}strong{color:#065cb6}
input,button{font:inherit;box-sizing:border-box;border:1px solid #c5cad2;border-radius:12px;padding:10px;max-width:100%;background:white}
input{width:100%;margin:6px 0 16px}button{cursor:pointer;padding:10px 17px;margin:8px 4px 8px 0}
#run{background:#0065c9;color:white;border-color:transparent}button:disabled{opacity:.55}
pre{font:inherit;white-space:pre-wrap;overflow-wrap:anywhere}summary{cursor:pointer}label{font-weight:600}
</style>
<main><strong>微信秘书　/　@VERSION@</strong><h1>本机核对微信记录</h1>
<p>只选 exchange 文件夹里的 wx1-0001.jsonl 等编号文件。不要选原件、密钥或对照表。请先确保文件已下载到本机。</p>
<label>预计文件份数<input id="expected" type="number" min="1" max="100" value="21"></label>
<label>导出消息总数（选填）<input id="total" inputmode="numeric" placeholder="按导出摘要填写" autocomplete="off"></label>
<details id="compare"><summary>对照会话和七类消息（选填）</summary>
<label>私聊数、群聊数、文字、图片、语音、文件、其他、系统、视频<input id="parts" placeholder="依次填 9 个数字，用空格分隔" autocomplete="off" maxlength="120"></label>
<small>仅统计有记录的会话。差额按文件中的数量减去预期值计算。</small></details>
<label>选择全部批次<input type="file" id="files" accept=".jsonl" multiple></label>
<small>仅在本机解析格式和计数，不展示正文、不保存或上传。上限 50 万条，每份最多 2 万条、32 MB。</small>
<button id="run">开始核对</button><button id="clear">停止并清空选择</button>
<pre id="summary" role="status"></pre><details id="detail" hidden><summary>查看序号间隔位置</summary><pre id="places"></pre></details>
<small>仅核对已选文件。数量相符无法证明原件完整、身份一致或已导入数据库。结束后关闭此页。</small></main>
<script>
'use strict';
@VALIDATION@
const el=id=>document.getElementById(id),files=el('files'),run=el('run'),summary=el('summary');
let ticket=0;
function reset(){
 ticket++;run.disabled=false;summary.textContent='';el('places').textContent='';el('detail').hidden=true;el('detail').open=false;
}
for(const id of ['files','total','expected','parts'])el(id).oninput=reset;
el('clear').onclick=()=>{reset();files.value='';el('parts').value='';el('total').value=''};
window.addEventListener('pagehide',()=>el('clear').click());
run.onclick=async()=>{
 reset();
 const active=ticket,selected=Array.from(files.files),expected=el('expected').value,raw=el('total').value.trim();
 const fail=msg=>{if(active===ticket)summary.textContent='未完成核对。'+msg};
 if(!expected)return fail('请填写预计份数。');
 if(raw&&!/^(?:\d{1,12}|\d{1,3}(?:,\d{3}){1,3})$/.test(raw))return fail('请核实导出总数。');
 const parts=el('parts').value.trim();
 const numbers=parts?parts.split(/\s+/):[];
 if(parts&&(numbers.length!==9||numbers.some(v=>!/^\d{1,7}$/.test(v))))return fail('请按说明填写 9 个非负整数。');
 const target=numbers.map(Number),sum=target.slice(2).reduce((a,b)=>a+b,0);
 if(parts&&raw&&sum!==Number(raw.replaceAll(',','')))return fail('七类消息合计与导出总数不符，请先核对预期值。');
 const check=wxNumberCheck(selected,expected);
 if(!check.ok)return fail(check.note);
 if(selected.some(f=>!f.size||f.size>32000000)||selected.reduce((n,f)=>n+f.size,0)>640000000)return fail('存在空文件或大小超限。');
 const ledger=wxLedger(),kinds=['text','image','voice','file','other','system','video'];
 const tally={unknownZone:0,unknownSender:0};for(const key of kinds)tally[key]=0;
 let rows=0,batch=0;run.disabled=true;
 try{
  for(const file of selected){
   summary.textContent='正在核对第 '+(++batch)+' / '+expected+' 份…';
   const data=await file.arrayBuffer();
   if(active!==ticket)return;
   rows+=readWxBatch(new Uint8Array(data),ledger,tally,false,batch,true);
   if(rows>500000)return fail('记录超过 50 万条。');
  }
  const {gaps,locations}=wxSequenceGaps(ledger.positions,selected);
  const groups=Array.from(ledger.types.values()).filter(t=>t==='group').length;
  const diff=raw?rows-Number(raw.replaceAll(',','')):null;
  const labels=['文字','图片','语音','文件','其他','系统','视频'];
  const counts=[ledger.types.size-groups,groups,...kinds.map(k=>tally[k])];
  const names=['私聊','群聊',...labels];
  const deviations=target.flatMap((n,i)=>n===counts[i]?[]:[names[i]+' '+(counts[i]>n?'+':'')+(counts[i]-n)]);
  summary.textContent=['WX1 @VERSION@ · '+(gaps||diff||deviations.length?'需复核':'所选文件结构通过'),
   batch+' 份 · '+rows+' 条 · 私聊 '+(ledger.types.size-groups)+' 个 · 群聊 '+groups+' 个',
   diff===null?'未填写导出总数':'与导出总数差额 '+diff,
   !parts?'未对照会话和分类':deviations.length?'差额 '+deviations.join('、'):'会话与七类数量相符',
   '重复编号 0 · 序号间隔 '+gaps+' 处',
   kinds.map((k,i)=>labels[i]+' '+tally[k]).join(' · '),
   '时区未知 '+tally.unknownZone+' · 发言方未知 '+tally.unknownSender].join('\n');
  el('places').textContent=locations.join('\n');el('detail').hidden=!gaps;
 }catch(error){fail(wxProblem(error,selected,batch))}
 finally{if(active===ticket)run.disabled=false}
};
if(location.protocol!=='file:'){el('clear').disabled=run.disabled=files.disabled=true;el('parts').disabled=el('expected').disabled=el('total').disabled=true;summary.textContent='请先下载到电脑，再用浏览器打开本地 HTML 文件。'}
</script></html>'''

if __name__ == '__main__':
    Path('WX1-Check.html').write_text(build(),encoding='utf8')
