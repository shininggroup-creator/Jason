"""Offline monthly evidence index for WX1 and Louyue TXT exports. No network or transcript output."""
import csv, re, os, sys, unicodedata, hashlib, json, runpy
from collections import Counter,defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path

STAMP=re.compile(r'(.{1,256}?)\s+(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\s*$')
COUNT=re.compile(r'消息条数[】\s:：]*([0-9,，]+)')
RULES={
 '工作推进':'项目|开工|施工|交付|客户|合同|签约|验收|上班|排班',
 '遇阻返工':'卡住|延期|延误|返工|投诉|没做完|拖欠',
 '交付完成':'已交付|完工了|签好了|验收通过|已完成',
 '承诺候选':'我会|我保证|我明天|我答应|我负责|我来处理|我帮你',
 '商机候选':'想采购|求报价|需要报价|想订|有货吗|多少钱|可否合作|谈合作',
 '长期方向':'我的理想|我希望以后|我的目标|我一直想|未来[一二三五十0-9]年|我打算长期',
 '偏好与边界':'我喜欢|我不喜欢|我更愿意|我习惯|我不接受|我的底线',
 '健康自述':'我失眠|我头疼|我生病|我感冒|我腰疼|我最近睡|我去看医生|我身体',
 '睡眠休息':'睡不着|熬夜|没睡好|我休息|我睡了|我好困',
 '运动习惯':'我去健身|我跑步|我在运动|我去游泳|我去打球',
 '压力表达':'我压力|我担心|我焦虑|我害怕|我难过|我好累',
 '积极表达':'我很开心|我很高兴|我很满意|我很期待|我放心了',
 '家庭照顾':'接孩子|陪家人|照顾父母|陪孩子|回家吃饭',
 '学习成长':'我在学|我报名|我想学|我正在研究|我去上课',
 '决策变化':'我决定|我改主意|我重新考虑|我放弃|我选了',
 '复盘与教训':'下次注意|我后悔|吸取教训|我发现问题|以后不能',
 '安排变化':'改天|改期|取消|推迟|改时间',
 '消费选择':'我买了|我下单|我想买|我不买|我决定买|我觉得太贵|我觉得划算',
 '改变或放弃':'我不再|我改变主意|我改主意|我决定不|我放弃|我取消了',
 '协作求助':'帮我看看|帮个忙|需要你帮|请你帮忙',
}
RX={k:re.compile(v) for k,v in RULES.items()}
SENSITIVE=re.compile(r'密码|密钥|验证码|银行|银行卡|账号|卡号|护照|身份证|token|password|secret|登录|https?://|(?:\d[\s-]*){8}',re.I)
MONEY=re.compile(r'^(我已收到货款|我收到货款|我已收款|货款已到账|我已收到工资|已付成本|我已付成本|报价|应收|我已退款)[: ]*(?:(AUD|CNY|USD|澳元|澳币|人民币|美元)\s*)?(\d{1,7}(?:\.\d{1,2})?)\s*(AUD|CNY|USD|澳元|澳币|人民币|美元)?[。!！]?$')
def amount(s):
 m=MONEY.fullmatch(s)
 if not m:return
 tag,a,num,b=m.groups()
 if bool(a)==bool(b) or Decimal(num)<=0:return
 cur={'澳元':'AUD','澳币':'AUD','人民币':'CNY','美元':'USD'}.get(a or b,a or b)
 kind={'报价':'报价','应收':'应收','我已收到工资':'工资','我已退款':'退款','已付成本':'成本','我已付成本':'成本'}.get(tag,'货款')
 return kind,cur,Decimal(num)

def records(path,enc):
 current=None
 declared=None
 blank=True
 with path.open(encoding=enc) as f:
  for i,row in enumerate(f,1):
   line=row.rstrip('\r\n')
   if current is None and i<=40:
    hit=COUNT.search(line)
    if hit:declared=int(re.sub('[,，]','',hit[1]))
   stamp=STAMP.fullmatch(line) if blank or current is None else None
   blank=not line.strip()
   if stamp:
    if current:yield (*current,declared)
    t=datetime.strptime(stamp[2],'%Y-%m-%d %H:%M:%S')
    if not 1990<=t.year<=2100:raise ValueError()
    current=[i,t,stamp[1].strip()=='我','']
   elif current and len(current[3])<=4096:
    current[3]+=line[:4097]+'\n'
  if current:yield (*current,declared)

def observe(monthly,days,hits,amounts,t,me,body,group,line,unknown=False):
 mo=t.strftime('%Y-%m')
 c=monthly[mo]
 c['本人' if me else '其他或未知']+=1
 if me:days[mo].add(t.day)
 if unknown:c['方向未知']+=1
 if unknown or (not me and group) or len(body)>4096:
  c['未分析内容']+=1
  return
 s=unicodedata.normalize('NFKC',body).strip()
 if (not s or s.startswith(('[','【','>','「','“')) or len(s)>4096 or SENSITIVE.search(s)
    or any(unicodedata.category(ch)=='Cf' for ch in s)):
  c['未分析内容']+=1
  return
 if me:c['本人可分析']+=1
 for k,r in RX.items():
  if not me and k!='商机候选':continue
  if r.search(s):
   c[k]+=1
   if len(hits[mo,k])<3:hits[mo,k].append(line)
 if me and not group:
  a=amount(s)
  if a:amounts.append((mo,line,*a))

def scan(path,group):
 for enc in ['utf-8-sig','utf-16','gb18030']:
  monthly=defaultdict(Counter); days=defaultdict(set); hits=defaultdict(list); amounts=[]; n=0
  try:
   for line,t,me,body,declared in records(path,enc):
    n+=1
    observe(monthly,days,hits,amounts,t,me,body,group,line)
   if n and n==declared:return monthly,days,hits,amounts
   if n:return None
  except UnicodeError:continue
  except ValueError:return None

def permitted(path):
 # Avoid even opening anything under the separate credentials and identity directory.
 def ok(p):return all(part.casefold()!='private' for part in p.parts)
 return ok(path) and ok(path.resolve(strict=True))

def unsafe(p):
 if not permitted(p):return True
 a=getattr(p.lstat(),'st_file_attributes',0)
 return p.is_symlink() or a & (0x1000|0x40000|0x400000) or (a & 1024 and not a & 0x80000 and not a & 0x100000)
def wx_batches(selected):
 # Never enumerate the account tree. Validate all selected WX1 parts as one unit.
 check=runpy.run_path(str(Path(__file__).with_name('check_memory.py')))
 paths=sorted(selected)
 if not 1<=len(paths)<=100 or len({p.parent for p in paths})!=1:raise ValueError()
 total=0
 for i,p in enumerate(paths,1):
  if p.name!=f'wx1-{i:04d}.jsonl' or unsafe(p) or not p.is_file():raise ValueError()
  size=p.stat().st_size
  if not 0<size<=32000000:raise ValueError()
  total+=size
 if total>640000000:raise ValueError()
 ids=set();positions=set();types={};peers={};order={};seen=Counter();highest=Counter()
 stats=Counter();totals=defaultdict(Counter);days=defaultdict(set);money=[]
 by_conversation=defaultdict(Counter);activity=defaultdict(set);refs=defaultdict(list)
 for idx,p in enumerate(paths,1):
  print('WX1',idx,'/',len(paths),flush=True)
  before=p.stat()
  n=size=0
  with p.open('rb') as stream:
   while True:
    raw=stream.readline(1048577)
    if not raw:break
    n+=1;size+=len(raw)
    if n>20000 or len(raw)>1048576 or size>32000000 or len(ids)>=500000:raise ValueError()
    r=json.loads(raw.decode('utf-8'),object_pairs_hook=check['unique'])
    if not check['valid'](r) or max(r['line'],r['seq'])>9007199254740991:raise ValueError()
    pos=(r['source_id'],r['seq'])
    if r['msg_id'] in ids or pos in positions:raise ValueError()
    ids.add(r['msg_id']);positions.add(pos)
    seen[pos[0]]+=1;highest[pos[0]]=max(highest[pos[0]],pos[1])
    chat,d=r['chat_id'],r['direction']
    group=r['chat_type']=='group'
    if types.setdefault(chat,group)!=group:raise ValueError()
    if not group and d=='other' and peers.setdefault(chat,r['sender_id'])!=r['sender_id']:raise ValueError()
    typ='群聊' if group else '私聊'
    stats[typ+'消息']+=1
    tag=order.setdefault(chat,'C'+str(len(order)+1).zfill(6))
    t=datetime.fromisoformat(r['time'])
    if not 1990<=t.year<=2100:raise ValueError()
    key=(r['time'][:7],tag,typ)
    me=d=='self'
    by_conversation[key]['本人' if me else '其他或未知']+=1
    if me:activity[key].add(t.day)
    if r['tz']=='unknown':stats['时区未知']+=1
    observe(totals,days,refs,money,t,me,r['text'],group,(idx,n),d=='unknown')
  if not n or size!=before.st_size or before.st_mtime_ns!=p.stat().st_mtime_ns:raise ValueError()
 if highest!=seen:raise ValueError('sequence gap')
 stats['私聊会话']=sum(not g for g in types.values());stats['群聊会话']=sum(types.values())
 rel=[(*key,c['本人'],c['其他或未知'],len(activity[key])) for key,c in by_conversation.items()]
 events=[(mo,k,'','','%d'%totals[mo][k],','.join(f'{idx}/{n}' for idx,n in lines)) for (mo,k),lines in refs.items()]
 amounts=[(mo,f'F{idx:04d}',line,k,cur,v) for mo,(idx,line),k,cur,v in money]
 return stats,totals,days,events,rel,amounts,len(paths)

def run(src,out):
 wx=isinstance(src,(tuple,list))
 if wx:
  stats,total,days,events,rel,money,files=wx_batches(src)
 elif not permitted(src) or src.is_symlink():raise ValueError()
 out.mkdir(exist_ok=False)
 def save(name,head,rows):
  with (out/('老C-'+name+'.csv')).open('x',encoding='utf-8-sig',newline='') as f:
   w=csv.writer(f);w.writerow(head);w.writerows(rows)
 if not wx:
  stats=Counter(); total=defaultdict(Counter); days=defaultdict(set); events=[]; rel=[]; money=[]; seen=set()
  paths=sorted(p for p in src.iterdir() if p.suffix.lower()=='.txt')
  files=len(paths)
  if not 1<=files<=999999:raise ValueError()
  for idx,p in enumerate(paths,1):
   if idx%100==0:print(idx,"/",len(paths),flush=True)
   typ='群聊' if '@chatroom' in p.name.lower() else '私聊'
   tag='C'+str(idx).zfill(6)
   try:
    if unsafe(p) or not p.is_file():raise ValueError()
    before=p.stat()
    signature=hashlib.sha256()
    with p.open('rb') as f:
     for chunk in iter(lambda:f.read(262144),b''):signature.update(chunk)
    digest=signature.digest()
    if digest in seen:stats['相同文件跳过']+=1;continue
    data=scan(p,typ=='群聊')
    if not data or before.st_mtime_ns!=p.stat().st_mtime_ns:raise ValueError()
   except (OSError,ValueError):
    stats['未纳入文件']+=1;continue
   seen.add(digest)
   monthly,active,hits,amounts=data
   stats[typ+'文件']+=1
   for mo,c in monthly.items():
    stats[typ+'消息']+=c['本人']+c['其他或未知']
    total[mo].update(c);days[mo].update(active[mo])
    rel.append((mo,tag,typ,c['本人'],c['其他或未知'],len(active[mo])))
   for (mo,key),lines in hits.items():
    events.append((mo,key,tag,typ,monthly[mo][key],','.join(map(str,lines))))
   for mo,line,k,cur,val in amounts:money.append((mo,tag,line,k,cur,val))
  stats['私聊会话']=stats['私聊文件'];stats['群聊会话']=stats['群聊文件']
  stats['时区未知']=stats['私聊消息']+stats['群聊消息']
 keys=['本人','其他或未知','未分析内容',*RX]
 save('逐月状态',['月份','本人有发言天数',*keys],([mo,len(days[mo]),*[total[mo][k] for k in keys]] for mo in sorted(total)))
 save('关系往来',['月份','会话代号','类型','本人','其他或未知','本人活跃天数'],sorted(rel))
 save('记忆线索',['月份','主题','会话代号','类型','命中消息数','批号/行号最多三条' if wx else '原文件行号最多三条'],sorted(events))
 freq=Counter((mo,k,cur,v) for mo,_,_,k,cur,v in money)
 sums=Counter()
 for mo,k,cur,v in freq:
  if freq[mo,k,cur,v]==1:sums[mo,cur,k]+=v
 save('收支复核',['月份','文件编号' if wx else '会话代号','行号','类别','币种','金额','状态'],([mo,tag,line,k,cur,v,'同月同类同额待排重' if freq[mo,k,cur,v]>1 else '待核实'] for mo,tag,line,k,cur,v in sorted(money)))
 save('月度金额',['月份','币种','类别','单次出现的候选合计，非利润'],[(*k,v) for k,v in sorted(sums.items())])
 def timeline():
  for mo in sorted(total):
   year,month=map(int,mo.split('-'))
   prev=f"{year-(month==1):04d}-{(month-2)%12+1:02d}"
   for k in RULES:
    n=total[mo][k]
    prior=total[prev][k] if prev in total else None
    if n or prior:
     yield [mo,k,n,prior if prior is not None else '未知',n-prior if prior is not None else '未知']
 save('变化时间线',['月份','主题','当月命中','上月命中','次数差，非程度'],timeline())
 msg=['# 本机初筛',('WX1 份数 ' if wx else '本层直接发现 TXT 数 ')+str(files),*[k+' '+str(stats[k]) for k in ['私聊会话','私聊消息','群聊会话','群聊消息','相同文件跳过','未纳入文件','时区未知']],
 '请用数据侧同批次的私聊、群聊和文件总数复核覆盖范围。',
 'WX1 已检查字段、重复编号、序号间隔、私聊发言方一致性与所选文件编号。无法检查末尾缺批或重新编号导致的重复。批号和行号都从 1 开始。' if wx else '只纳入摘要数量相符、读取期间未检测到修改的文件。未纳入包括格式不符、未在本机下载或无权限。未校验跨文件部分重叠。只查本层，群聊未确认导完。',
 '按导出时间分月，缺月未知。群聊不拆成人物关系。代号仅限本次。'+('WX1 关系表按会话首次出现编号，线索和收支按批号与 JSONL 行号定位。' if wx else '代号按本次目录全部 TXT 文件名排序，从 1 编号。'),
 '主题列为关键词候选数，可重叠。商机允许对方私聊，其余限本人。未识别所有否定、引用和转述。媒体占位没有转写。活跃天数不是工时，频率不是亲密度，健康与情感不作诊断。',
 '只有本人私聊中整条符合严格模板且币种明确才列金额。按月、币种、类别独立列候选，同额重复整组排除，未核对到账及成本，不能当作实际收入或净利。空白表示未知。']
 # Only numeric references leave the parser. No raw text, identifiers, paths or usernames.
 refs=defaultdict(list);cash=defaultdict(list);contacts=defaultdict(Counter)
 for mo,k,tag,typ,n,lines in events:
  if len(refs[mo,k])>=3:continue
  for pair in lines.split(','):
   if len(refs[mo,k])==3:break
   refs[mo,k].append(list(map(int,pair.split('/'))) if wx else [int(tag[1:]),int(pair)])
 for mo,tag,line,k,cur,v in sorted(money):
  cash[mo].append([int(tag[1:]),line,k,cur,int(v*100)])
 for mo,tag,typ,sent,received,_ in rel:
  contacts[mo][typ]+=1
 report=['month1','wx1' if wx else 'txt',files,[stats[k] for k in
   ['未纳入文件','相同文件跳过','私聊消息','群聊消息','时区未知']],list(RX),[]]
 for mo,c in sorted(total.items()):
  report[-1].append([mo,len(days[mo]),c['本人'],c['其他或未知'],c['本人可分析'],c['未分析内容'],
   contacts[mo]['私聊'],contacts[mo]['群聊'],[[c[k],refs[mo,k]] for k in RX],cash[mo]])
 blob=json.dumps(report,ensure_ascii=False,separators=(',',':')).encode('utf8')
 if total and len(blob)<=16000000 and len(money)<=50000:
  (out/'老C-月度回顾.json').write_bytes(blob)
 else:msg.append('没有可用月份或摘要过大，未生成网页回顾文件。请核对源文件和分批范围。')
 (out/'老C-核对.md').write_text('\n\n'.join(msg),encoding='utf8')
 return stats

def main():
 if os.name!='nt':raise ValueError()
 from tkinter import Tk, filedialog, messagebox
 root=Tk();root.withdraw()
 choice=messagebox.askyesnocancel('月度回顾','选“是”读取已脱敏的 WX1 文件，选“否”处理楼月 TXT 原件。请先确认输出目录未开启同步，且文件已在本机下载。')
 if choice is None:return
 if choice:
  files=filedialog.askopenfilenames(title='请从 wx1-0001 开始选齐同一账号的全部批次',filetypes=[('WX1','*.jsonl')])
  if not files:return
  src=[Path(f) for f in files]
  if not messagebox.askokcancel('批次范围',f'选择了 {len(src)} 份。请核对是否包含最后一份。仅在本机生成含收支候选的明文摘要。'):return
 else:
  selected=filedialog.askopenfilename(title='选择微信秘书目录内的交接给老C.md',filetypes=[('Markdown','*.md')])
  if not selected:return
  handoff=Path(selected)
  if handoff.name!='交接给老C.md' or unsafe(handoff) or handoff.stat().st_size>262144:raise ValueError()
  # Treat instructions as inert local text. No interpretation of file paths or commands.
  note=handoff.read_text(encoding='utf-8-sig')
  if not note.strip():raise ValueError()
  raw=handoff.parent/'聊天记录原件'
  folder=filedialog.askdirectory(title='选择聊天记录原件下的本人账号目录',initialdir=str(raw),mustexist=True)
  if not folder:return
  if not permitted(Path(folder)):raise ValueError()
  src=Path(folder).resolve(strict=True)
  if src.parent!=raw.resolve(strict=True) or src.name.lower()=='private':raise ValueError()
 destination=filedialog.askdirectory(title='选择非同步的本机输出目录（请勿选择仓库）',mustexist=True)
 if not destination:return
 base=Path(destination)/'整理结果'
 if base.drive.startswith('\\\\') or any((d/'.git').exists() for d in base.parents):raise ValueError()
 import ctypes
 if ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(base.anchor))!=3:raise ValueError()
 for name,val in os.environ.items():
  if name.lower().startswith('onedrive') and val and Path(val).resolve() in [base,*base.parents]:raise ValueError()
 for d in [*reversed(base.parents),base]:
  if not d.exists():d.mkdir()
  if not d.is_dir() or d.lstat().st_file_attributes & 1024:raise ValueError()
 if base.resolve()!=base:raise ValueError()
 out=base/datetime.now().strftime('老C-%Y%m%d-%H%M%S-%f')
 stats=run(src,out)
 print('完成本机初筛，请核实未纳入数量及重复数据。',out)
 print('私聊消息',stats['私聊消息'],'群聊消息',stats['群聊消息'],'未纳入文件',stats['未纳入文件'])
 if not (out/'老C-月度回顾.json').exists():
  messagebox.showwarning('未生成月度回顾','请查看新目录中的老C-核对.md，核实可读取的文件和报告大小。')
  sys.exit(2)
 messagebox.showinfo('本机初筛完成',f'结果目录已生成。请在秘书中打开「月度回顾」，选择本次的 老C-月度回顾.json。关闭后请妥善保管明文文件。\n{out}')
 app=Path(__file__).resolve().parents[1]/'Secretary.html'
 if app.is_file() and not app.is_symlink():
  import webbrowser
  webbrowser.open_new_tab(app.as_uri()+'#month-review')
 os.startfile(str(out))
if __name__=='__main__':
 try:main()
 except Exception:
  print('未完成。请核实 Windows、Python 含 Tk、文件已离线可用、WX1 批号连续且无冲突、选择的输入和输出目录权限。请勿把原数据或报错截图上传。')
  sys.exit(1)
