"""Read-only, standard-library desktop search over the four local secretary CSVs."""
import argparse
import codecs
import csv
import os
import queue
import re
import stat
import sys
import threading
import unicodedata
from dataclasses import dataclass
from datetime import date
from pathlib import Path

FILES = {
    "月度": "老C-monthly.csv",
    "人物": "老C-relations-v2.csv",
    "群分类": "老C-群分类清单.csv",
    "证据": "老C-evidence.csv",
}
ALIASES = {
    "时间": "month year_month ym date datetime timestamp ts time sent_at message_time 月份 年月 月 时间 消息时间 日期 发言时间",
    "会话编号": "conv_id chat_id conversation_id thread_id session_id talker_id room_id group_id 会话编号 会话代号 会话ID 群ID 群代号",
    "人物编号": "person_id contact_id peer_id 人物编号 人物代号 人物ID 联系人ID 联系人代号",
    "证据编号": "evidence_id 证据编号 证据ID",
    "称呼": "display_name contact_name peer_name alias nickname remark name person 称呼 群名 群名称 名称 昵称 会话名称 备注名 联系人 人物 姓名",
    "类别": "category classification group_type relation relationship topic tag label 类别 分类 群分类 群类型 类型 主题 标签 关系 关系类型",
    "方向": "direction is_me speaker sender_role 方向 发言人 发送人 是否本人",
    "数量": "count n total messages message_count msg_count total_msgs msg_total 数量 消息数 消息总数 消息条数 总条数 条数 记录数",
    "摘要": "summary excerpt snippet preview quote note details evidence 片段 原文片段 摘要 内容摘要 证据摘要 节选 线索 证据",
    "正文": "raw_text full_text message_text original_text original_content message_content 正文 完整原文 原文 消息正文 消息原文 全文",
    "文本": "text content message body msg 内容 消息 文本 消息内容 聊天内容",
    "来源行": "line line_no source_line source_row seq row_number 原件行号 原文行号 来源行号 行号 序号",
}
IDENTITIES = ("会话编号", "人物编号", "证据编号")
SENSITIVE_HEADER = re.compile(r'密钥|密码|验证码|账号|账户|身份证|银行卡|护照|令牌|token|secret|password|auth|credential|api.?key|bank|passport',re.I)
SENSITIVE_VALUE = re.compile(r'密码|密钥|验证码|银行卡|身份证|护照号|登录凭证|password|secret|token|authorization|api.?key|(?:\d[ -]*){10}',re.I)
csv.field_size_limit(2 * 1024 * 1024)


def norm(s):
    return unicodedata.normalize("NFKC",s).strip().casefold()


def heading(s):
    return re.sub(r'[\s_./-]+','',norm(s))

def hidden_column(name):
    return heading(name)=='voicetranscript' or SENSITIVE_HEADER.search(norm(name))



def available(p):
    metadata=p.lstat()
    attrs=getattr(metadata,'st_file_attributes',0)
    if not stat.S_ISREG(metadata.st_mode) or attrs & (1024|4096|0x40000|0x400000):
        raise ValueError("文件是链接或尚未在本机可用")
    return metadata.st_size,metadata.st_mtime_ns,metadata.st_ino


def root_folder():
    if os.name!='nt' or not os.getenv('LOCALAPPDATA'):
        raise ValueError('需要 Windows 本机的 LOCALAPPDATA')
    path=Path(os.environ['LOCALAPPDATA']) / 'WeChatSecretary'
    if not path.is_absolute() or not path.is_dir() or path.drive.startswith('\\\\'):
        raise ValueError('本机整理目录不可用')
    for folder in (path,*path.parents):
        if getattr(folder.lstat(),'st_file_attributes',0)&1024:
            raise ValueError('整理目录包含重定向，请先复核')
    return path


@dataclass(frozen=True)
class Table:
    name: str
    path: Path
    encoding: str
    delimiter: str
    headers: tuple
    roles: dict
    signature: tuple

    def verify(self):
        if available(self.path)!=self.signature:
            raise ValueError("文件已变动，请重新打开")


def inspect(folder,name):
    path=folder / FILES[name]
    signature=available(path)
    with path.open('rb') as stream:
        sample=stream.read(65536)
    if not sample:raise ValueError('文件为空')
    if sample.startswith((codecs.BOM_UTF16_LE,codecs.BOM_UTF16_BE)):
        encoding='utf-16'
    else:
        try:
            codecs.getincrementaldecoder('utf-8-sig')().decode(sample,final=False)
            encoding='utf-8-sig'
        except UnicodeDecodeError:
            encoding='gb18030'
    with path.open(encoding=encoding,newline='') as stream:
        line=stream.readline(65537)
    if len(line)>65536 or '\x00' in line:raise ValueError('无法确认表头编码')
    options=[]
    for sep in (',','\t',';','|'):
        try:headers=tuple(x.strip() for x in next(csv.reader([line],delimiter=sep,strict=True)))
        except (csv.Error,StopIteration):continue
        if len(headers)>=2:options.append((len(headers),sep,headers))
    if not options:raise ValueError('无法识别分隔符')
    width,sep,headers=max(options)
    if width>256 or not all(headers) or len(set(map(heading,headers)))!=width:
        raise ValueError('表头重复、缺列或过宽')
    roles={}
    for key,choices in ALIASES.items():
        acceptable=set(map(heading,choices.split()))
        hits=[i for i,h in enumerate(headers) if heading(h) in acceptable and not hidden_column(h)]
        if len(hits)==1:roles[key]=hits[0]
    if available(path)!=signature:raise ValueError('文件正在变化')
    return Table(name,path,encoding,sep,headers,roles,signature)


def inventory(folder):
    tables={};issues={}
    for name in FILES:
        try:tables[name]=inspect(folder,name)
        except FileNotFoundError:issues[name]='未找到'
        except (OSError,UnicodeError,csv.Error):issues[name]='编码、路径或读取失败'
        except ValueError as error:issues[name]=str(error)
    return tables,issues


def private(s):
    normalized=norm(s)
    return SENSITIVE_VALUE.search(normalized) or any(unicodedata.category(c)=='Cf' for c in normalized)


def records(table,stop):
    table.verify()
    with table.path.open(encoding=table.encoding,newline='') as stream:
        reader=csv.reader(stream,delimiter=table.delimiter,strict=True)
        if tuple(x.strip() for x in next(reader,[]))!=table.headers:
            raise ValueError('表头已变化')
        while not stop.is_set():
            start=reader.line_num+1
            row=next(reader,None)
            if row is None:break
            if not row:continue
            if len(row)!=len(table.headers):raise ValueError(f'第 {start} 行列数不符')
            yield start,row
    table.verify()


def link(source,destination,index):
    # Exact header and stable ID value only. Never associate a name, date or arbitrary text.
    role=next((k for k,i in source.roles.items() if i==index and k in IDENTITIES),None)
    if not role or role not in destination.roles:raise ValueError('未识别到共同的稳定编号列')
    other=destination.roles[role]
    if heading(source.headers[index])!=heading(destination.headers[other]):
        raise ValueError('两表编号列不同，不能自动关联')
    return other


def evidence_column(table):
    return next((table.roles[k] for k in ('正文','文本','摘要','来源行') if k in table.roles),None)


def calendar_label(value):
    """Use the date as exported. A month is never promoted to its first day."""
    raw=value.strip()
    if len(raw)>48:return ''
    match=re.fullmatch(r'([1-9][0-9]{3})年([0-9]{1,2})月(?:([0-9]{1,2})日)?',raw)
    if match:
        year,month,day=match.groups()
    else:
        match=re.fullmatch(
            r'([1-9][0-9]{3})([-/])([0-9]{1,2})(?:\2([0-9]{1,2})'
            r'(?:[T ](?:[01][0-9]|2[0-3]):[0-5][0-9](?::[0-5][0-9](?:[.][0-9]{1,9})?)?'
            r'(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])?)?)?',raw)
        if not match:return ''
        year,_,month,day=match.groups()
    try:
        label=date(int(year),int(month),int(day or 1)).isoformat()
    except ValueError:return ''
    return label if day else label[:7]


def calendar_month(value):
    return calendar_label(value)[:7] or None


def usable_id(value):
    return (0 < len(value) <= 100 and value.strip()==value
            and norm(value) not in ('', 'unknown', 'null', 'none', 'nan', 'n/a', 'na', '-', '0', '未知', '未确定', 'self', '我')
            and not private(value))


@dataclass(frozen=True)
class Scope:
    source: Table
    target: Table
    keys: tuple = ()
    month: str = ''
    period: str = ''
    order: str = ''
    order_column: int = -1

    def matches(self, row):
        if self.keys and any(row[self.target.roles[k]]!=v for k,v in self.keys):return False
        if self.order and (self.order_column<0 or sheet_order(row[self.order_column])!=self.order):return False
        if self.period:
            label=calendar_label(row[self.target.roles['时间']])
            return bool(self.keys) and (not label if self.period=='unknown' else label.startswith(self.period))
        if self.month:
            return calendar_month(row[self.target.roles['时间']])==self.month
        return bool(self.keys)

    def label(self):
        if self.period:
            label='日期未确认' if self.period=='unknown' else self.period
            return label+(' · 同单 '+self.order if self.order else '')+' · 精确匹配 '+'、'.join(k for k,_ in self.keys)
        if self.month:
            return self.month+' 同月范围，仅按时间筛选，不代表同一人或同一件事'
        if len(self.keys)==1 and self.keys[0][0]=='会话编号':
            return '仅按会话编号匹配，可能涉及多人'
        return '精确匹配 '+'、'.join(k for k,_ in self.keys)+'，可继续输入关键词缩小范围'


def identity_count(table,role):
    accepted=set(map(heading,ALIASES[role].split()))
    return sum(heading(h) in accepted for h in table.headers)


def shared_ids(src,dest):
    profiles = {src.name,dest.name} == {'人物','证据'}
    keys=[]
    for role in IDENTITIES:
        left=identity_count(src,role)
        right=identity_count(dest,role)
        if profiles and role=='会话编号' and (not left or not right):return ()
        if profiles and role=='人物编号' and bool(left)!=bool(right):return ()
        if not left or not right:continue
        if left!=1 or right!=1 or role not in src.roles or role not in dest.roles:return ()
        try:link(src,dest,src.roles[role])
        except ValueError:return ()
        keys.append(role)
    return tuple(keys)


def card_identity(table,meta,aliases):
    if table.name=='月度':return ''
    labels=[]
    for role in ('人物编号','会话编号'):
        if not identity_count(table,role):continue
        if role not in table.roles or not usable_id(meta.get(role,'')):return '编号待核对'
        key=(heading(table.headers[table.roles[role]]),meta[role])
        if key not in aliases and len(aliases)<20000:aliases[key]=len(aliases)+1
        labels.append(role[:2]+' '+str(aliases.get(key,'待核对')))
    return ' · '.join(labels) or '编号待核对'


def sheet_order(value):
    if not value or len(value)>16000 or private(value):return ''
    text=unicodedata.normalize('NFKC',value)
    marks=list(re.finditer(r'(?:订单号?|单号|\border\b\s*(?:no[.]?\s+)?)\s*[:：]?\s*#?\s*|#\s*',text,re.I|re.ASCII))
    if len(marks)!=1 or re.search(r'(?:[a-z][a-z0-9+.\-]{0,15}://|www\.)',text,re.I|re.ASCII):return ''
    if marks[0].group().startswith('#') and marks[0].start() and not text[marks[0].start()-1].isspace():return ''
    tail=text[marks[0].end():]
    found=re.match(r'[A-Za-z0-9][A-Za-z0-9_-]{1,23}(?![A-Za-z0-9_-])',tail)
    if not found:return ''
    code=found.group()
    if not re.search('[0-9]',code) or not re.search('[a-zA-Z]',code) or code.endswith(('_','-')):return ''
    rest=tail[found.end():]
    if re.match(r'\s*(?:[./+、,&]|和|及|或|与|and\b|or\b)\s*#?[A-Za-z0-9]',rest,re.I|re.ASCII):return ''
    if re.match(r'\s+[A-Za-z_-]*[0-9]',rest):return ''
    return code.upper()


def order_scope(table,meta,column,value):
    key=sheet_order(value)
    if not key or column not in (table.roles.get('正文'),table.roles.get('文本')) or column is None:
        raise ValueError('需在正文或文本列选择含有单个明确订单标记的记录。')
    bound=track_scope(table,meta)
    return Scope(table,table,bound.keys,order=key,order_column=column)


def association(src,dest,meta):
    src.verify()
    dest.verify()
    if src.name==dest.name:
        raise ValueError('当前已在该表。')
    if '月度' in (src.name,dest.name):
        month=calendar_month(meta.get('时间',''))
        if not month or '时间' not in dest.roles:
            raise ValueError('没有明确年月，无法按月筛选。')
        return Scope(src,dest,month=month)
    keys=[]
    for k in shared_ids(src,dest):
        if not usable_id(meta.get(k,'')):raise ValueError('共同编号缺失或不可靠，停止关联。')
        keys.append((k,meta[k]))
    if not keys:raise ValueError('没有明确的同名编号列，不按姓名关联。')
    return Scope(src,dest,tuple(keys))


ALL_TEXT = 'all_text'


def text_columns(table):
    if table.name!='证据':
        return ()
    return tuple(table.roles[k] for k in ('正文','文本','摘要') if k in table.roles)


def preferred(table):
    if len(text_columns(table))>1:
        return ALL_TEXT
    priorities={
        '人物':('称呼','类别','人物编号','会话编号'),
        '群分类':('称呼','类别','会话编号'),
        '月度':('摘要','数量','时间'),
        '证据':('正文','文本','摘要','来源行'),
    }
    return next((table.roles[k] for k in priorities[table.name] if k in table.roles),None)


def search(table,column,term,stop,emit,exact=False,display=None,scope=None,progress=None):
    combined=column==ALL_TEXT
    if combined:
        candidates=text_columns(table)
        if not candidates or exact or display is not None:
            raise ValueError('没有可联合搜索的证据文本列。')
    elif not 0<=column<len(table.headers) or hidden_column(table.headers[column]):
        raise ValueError('不可查找该列')
    if display is not None and (not exact or display!=evidence_column(table)):
        raise ValueError('未确认可显示的证据列')
    if scope:
        if scope.target != table:raise ValueError('关联范围与当前表不符。')
        if scope.order and (not scope.keys or column!=scope.order_column or column not in text_columns(table)):
            raise ValueError('请使用同一组编号的原文字列核对订单。')
        scope.source.verify()
    if (not term.strip() and not scope) or len(term)>160 or private(term):
        raise ValueError('请输入非敏感检索词')
    if any(table.roles.get(k)==column for k in IDENTITIES) and term.strip():
        if not usable_id(term):raise ValueError('请输入完整有效的编号。')
        exact=True
    words=norm(term).split()
    scanned=matched=held=0
    for line,row in records(table,stop):
        scanned+=1
        if scanned%20000==0:
            table.verify()
            if scope:scope.source.verify()
            if progress:progress(scanned)
        if scope and not scope.matches(row):continue
        if combined:
            # Never join tokens across fields or emit two results for one CSV row.
            for selected in candidates:
                value=row[selected]
                if not value.strip():continue
                text=norm(value)
                if all(w in text for w in words):break
            else:continue
        else:
            value=row[column]
            if exact:
                if value!=term:continue
            elif words:
                text=norm(value)
                if not all(w in text for w in words):continue
        if display is not None:value=row[display]
        if not value.strip():continue
        if private(value) and not (column==table.roles.get('时间') and display is None and calendar_month(value)):
            held+=1
            continue
        fields={k:row[i] for k,i in table.roles.items()
                if k not in ('正文','文本','摘要') and row[i] and len(row[i])<=100 and (not private(row[i]) or (k=='时间' and calendar_month(row[i])))}
        if combined:fields["命中列"]=table.headers[selected]
        matched+=1
        if not emit((line,value,fields)):break
    if scope:scope.source.verify()
    return scanned,matched,held


def track_fields(table):
    if table.name!='证据' or not text_columns(table) or '会话编号' not in table.roles or '时间' not in table.roles:
        raise ValueError('需要证据表中的文字、会话编号和时间列。')
    keys=['会话编号']
    person_fields=set(map(heading,ALIASES['人物编号'].split()))
    if any(heading(h) in person_fields for h in table.headers):
        if '人物编号' not in table.roles:raise ValueError('人物编号有歧义，请先核实。')
        keys.append('人物编号')
    return keys


def track_scope(table,meta):
    keys=track_fields(table)
    if not all(usable_id(meta.get(k,'')) for k in keys):
        raise ValueError('没有可靠的编号，无法回顾这段往来。')
    return Scope(table,table,tuple((k,meta[k]) for k in keys))


def track_side(table,meta):
    value=norm(meta.get('方向',''))
    if '方向' in table.roles and heading(table.headers[table.roles['方向']]) in ('isme','是否本人'):
        if value in ('1','true','是'):return 0
        if value in ('0','false','否'):return 1
    if value in ('我','本人','self','me','outgoing','out','发出'):return 0
    if value in ('对方','他人','other','incoming','in','收到'):return 1
    return 2


def media_marker(value):
    label=value.strip()
    if len(label)>16 or not label.startswith(('[','［','【')):return ''
    label=unicodedata.normalize('NFKC',label)
    if not ((label.startswith('[') and label.endswith(']')) or
            (label.startswith('【') and label.endswith('】'))):return ''
    return {'语音':'voice','语音消息':'voice','图片':'image','图片消息':'image',
            '视频':'video','视频消息':'video','小视频':'video','文件':'file','文件消息':'file'}.get(label[1:-1].strip(),'')


def track_stats(bound,anchor,stop,progress=None):
    table=bound.target
    months={};before=after='';same=unknown=media=0
    def count(hit):
        nonlocal before,after,same,unknown,media
        if media_marker(hit[1]):
            media+=1
            return not stop.is_set()
        meta=hit[2]
        label=calendar_label(meta.get('时间',''))
        if not label:unknown+=1
        else:
            months.setdefault(label[:7],[0,0,0])[track_side(table,meta)]+=1
            if len(anchor)==len(label)==10:
                if label==anchor:same+=1
                elif before<label<anchor:before=label
                elif label>anchor and (not after or label<after):after=label
        return not stop.is_set()
    _,total,held=search(table,bound.order_column if bound.order else preferred(table),'',stop,count,scope=bound,progress=progress)
    if stop.is_set():return None
    return dict(total=total-media,media=media,held=held,unknown=unknown,before=before,after=after,same=same,months=months)


def desktop(folder):
    import tkinter as tk
    from tkinter import ttk
    window=tk.Tk()
    window.title('微信秘书 · 本机四表')
    window.geometry('940x720')
    window.minsize(760,540)
    frame=ttk.Frame(window,padding=18)
    frame.pack(fill='both',expand=True)
    frame.columnconfigure(0,weight=1)
    frame.rowconfigure(6,weight=2);frame.rowconfigure(8,weight=1)
    tables,issues=inventory(folder)
    ttk.Label(frame,text='本机四表',font=('Microsoft YaHei UI',18,'bold')).grid(row=0,sticky='w')
    ttk.Label(frame,text='只读查询，不联网。摘要、正文和通用文本分别列出。缺列时可手动选择。').grid(row=1,sticky='w',pady=6)
    ttk.Label(frame,text='  '.join(k+' · '+issues.get(k,'可用') for k in FILES)).grid(row=2,sticky='w')
    if not tables:
        ttk.Label(frame,text='请核对本机整理目录和四个文件名，再重新打开。').grid(row=3,sticky='w')
        window.mainloop();return
    top=ttk.Frame(frame);top.grid(row=3,sticky='ew',pady=10)
    selector=ttk.Combobox(top,state='readonly',values=list(tables),width=10)
    selector.pack(side='left')
    cols=ttk.Combobox(top,state='readonly',width=25)
    cols.pack(side='left',padx=6)
    query=ttk.Entry(top)
    query.pack(side='left',expand=True,fill='x')
    message=ttk.Label(frame,wraplength=700)
    message.grid(row=4,sticky='w')
    tools=ttk.Frame(frame);tools.grid(row=5,sticky='ew',pady=10)
    grid=ttk.Treeview(frame,columns=('line','date','kind','label','value'),show='headings',selectmode='browse',height=9)
    for k,title,width in [('line','源表行号',85),('date','时间',145),('kind','类别',86),('label','本次编号',153),('value','匹配片段',210)]:
        grid.heading(k,text=title);grid.column(k,width=width,stretch=k=='value')
    grid.grid(row=6,sticky='nsew')
    scroll=ttk.Scrollbar(frame,orient='vertical',command=grid.yview)
    scroll.grid(row=6,column=1,sticky='ns');grid.configure(yscrollcommand=scroll.set)
    status=ttk.Label(frame,text='选择列后输入关键词。空格分开，需在同一个单元格中全部出现。')
    status.grid(row=7,sticky='w',pady=8)
    detail=tk.Text(frame,height=7,wrap='word',state='disabled',font=('Microsoft YaHei UI',11))
    detail.grid(row=8,sticky='nsew')
    review=ttk.Frame(frame)
    review.columnconfigure(0,weight=1);review.rowconfigure(1,weight=1)
    summary=ttk.Label(review,wraplength=690)
    summary.grid(row=0,sticky='w',pady=5)
    timeline=ttk.Treeview(review,columns=('period','kind','mine','others','unknown'),show='headings',selectmode='browse',height=8)
    for key,title in [('period','日期与月份'),('kind','核对范围'),('mine','本人'),('others','其他'),('unknown','方向未知')]:
        timeline.heading(key,text=title);timeline.column(key,width=120)
    timeline.grid(row=1,sticky='nsew')
    bar=ttk.Scrollbar(review,orient='vertical',command=timeline.yview)
    bar.grid(row=1,column=1,sticky='ns');timeline.configure(yscrollcommand=bar.set)
    ttk.Button(review,text='查看所选时段',command=lambda:drill()).grid(row=2,sticky='w',pady=5)
    aliases={};cache=[];fields=[];job=None;generation=0;scope=None;history=[];active_track=None
    result_column=tk.StringVar()
    def show(text=''):
        detail.configure(state='normal');detail.delete('1.0','end');detail.insert('1.0',text);detail.configure(state='disabled')
    def clear(*_):
        nonlocal job,generation,active_track
        generation+=1
        active_track=None;review.grid_remove();timeline.delete(*timeline.get_children());summary.config(text='')
        for widget in (grid,scroll,status,detail):widget.grid()
        if job:job.set()
        job=None
        cache.clear();grid.delete(*grid.get_children());show()
        status.config(text='已清空本次结果。')
        more.config(state='disabled',command='')
    def changed(*_,new_scope=None,restore_col=None):
        nonlocal scope
        scope=new_scope
        if _:history.clear()
        back.config(state='normal' if history else 'disabled')
        clear()
        table=tables[selector.get()]
        fields[:]=[i for i,h in enumerate(table.headers) if not hidden_column(h)]
        labels=[]
        for i in fields:
            role=next((k for k,v in table.roles.items() if v==i),'手选')
            labels.append(f'{role} · {table.headers[i][:42]}')
        if len(text_columns(table))>1:
            fields.insert(0,ALL_TEXT)
            labels.insert(0,'联合搜索 · '+'、'.join(k for k in ('正文','文本','摘要') if k in table.roles))
        query.delete(0,'end')
        cols.set('');cols.config(values=labels)
        prefer=preferred(table) if restore_col is None else restore_col
        if scope and scope.order:prefer=scope.order_column
        cols.configure(state='disabled' if scope and scope.order else 'readonly')
        if fields:cols.current(fields.index(prefer) if prefer is not None else 0)
        if scope:
            message.config(text='关联中 · '+scope.label()+'。切换表或停止清空可退出。')
        else:
            message.config(text='按编号列查找时仅匹配完整编号。其他列按关键词搜索。')
    def lookup(track=None):
        nonlocal job,active_track
        clear()
        active_track=track
        if cols.current()<0:return
        table=tables[selector.get()];idx=fields[cols.current()];term=query.get()
        bound=scope
        result_column.set('' if idx==ALL_TEXT else table.headers[idx])
        stop=job=threading.Event();stamp=generation
        events=queue.Queue(maxsize=2)
        # Keep a single progress value per query. Do not enqueue the data rows here.
        progress=[0]
        def notify(n):
            progress[0]=n
        status.config(text='正在本机检索…')
        def send(value):
            while not stop.is_set():
                try:events.put(value,timeout=.1);return True
                except queue.Full:pass
            return False
        def worker():
            batch=[];size=0
            def emit(hit):
                nonlocal size
                batch.append(hit);size+=len(hit[1])
                if len(batch)>=50 or size>=400000:
                    result=send(('page',batch.copy()));batch.clear();size=0
                    return result
                return not stop.is_set()
            try:
                if track:
                    send(('track',track_stats(*track,stop,notify)))
                    return
                counts=search(table,idx,term,stop,emit,scope=bound,progress=notify)
                send(('last',(batch,counts)))
            except (UnicodeError,csv.Error,OSError):
                send(('error','编码或文件读取异常，请检查源表。'))
            except ValueError as exc:send(('error',str(exc)))
            except Exception:send(('error','未完成，请检查表结构。'))
        def receive():
            if stop.is_set() or stamp!=generation:return
            try:typ,value=events.get_nowait()
            except queue.Empty:
                if progress[0]:status.config(text=f'已扫描至少 {progress[0]:,} 行，正在本机查找…')
                window.after(80,receive);return
            try:
                table.verify()
                if bound:bound.source.verify()
            except (OSError,ValueError):
                clear();status.config(text='源文件不可用或已改变，请重新打开。');return
            if typ=='error':clear();status.config(text=value);return
            if typ=='track':
                show_track(value)
                return
            if typ=='last':
                value,counts=value
                status.config(text='读完 %d 行 · 匹配 %d 行 · 疑似敏感已过滤 %d 行'%counts)
                more.config(state='disabled',command='')
                if not value:return
            cache[:]=value
            grid.delete(*grid.get_children());show()
            for i,(line,cell,metadata) in enumerate(cache):
                grid.insert('','end',iid=str(i),values=(line,metadata.get('时间',''),metadata.get('类别',''),card_identity(table,metadata,aliases),' '.join(cell.split())[:100]))
            if typ=='last':return
            status.config(text=f'本页 {len(cache)} 条。点击结果查看所选字段。继续查看以核对是否读完。')
            def advance():
                more.config(state='disabled');status.config(text='正在查找后续…');receive()
            more.config(state='normal',command=advance)

        threading.Thread(target=worker,daemon=True).start()
        window.after(25,receive)
    def select(*_):
        if grid.selection() and int(grid.selection()[0])<len(cache):
            try:
                tables[selector.get()].verify()
                if scope:scope.source.verify()
            except (OSError,ValueError):
                clear();status.config(text='源文件不可用或已改变，请重新打开。');return
            line,cell,meta=cache[int(grid.selection()[0])]
            note=' · '.join(k+' '+meta[k] for k in ('时间','类别','方向','数量','来源行') if k in meta)
            column_name=meta.get('命中列',result_column.get())
            show(f'第 {line} 行 · {column_name}\n'+note+'\n\n'+cell)
    def remember():
        history.append((selector.get(),fields[cols.current()],query.get(),scope,active_track))
        if len(history)>12:history.pop(0)
        back.config(state='normal')
    def review_track(by_order=False):
        table=tables[selector.get()]
        if not grid.selection() or not cache or fields[cols.current()] not in (*text_columns(table),ALL_TEXT):
            status.config(text='请先在证据表的文字列中选一条结果。');return
        _,cell,meta=cache[int(grid.selection()[0])]
        try:
            table.verify()
            if scope:scope.source.verify()
            column=table.headers.index(meta['命中列']) if '命中列' in meta else fields[cols.current()]
            route=order_scope(table,meta,column,cell) if by_order else track_scope(table,meta)
        except OSError:
            clear();status.config(text='源表不可用，请重新打开。');return
        except ValueError as exc:
            status.config(text=str(exc));return
        remember();lookup((route,calendar_label(meta.get('时间',''))))
    def show_track(data):
        route,anchor=active_track
        for widget in (grid,scroll,status,detail):widget.grid_remove()
        review.grid(row=6,columnspan=2,rowspan=3,sticky='nsew')
        kind='同一会话及人物编号' if len(route.keys)>1 else '同一会话，可能有多人'
        if route.order:kind+=' · 同单 '+route.order+'（仅核对原列明确写出单个单号的行）'
        summary.config(text=kind+' · 可查文字 {total} 行 · 媒体占位 {media} 行 · 日期未确认 {unknown} 行 · 已过滤 {held} 行。按导出日期汇总，不限原搜索词，仅统计行数。'.format(**data))
        for token,label in [(data['before'],'上次'),(anchor if data['same'] else '','当天'),(data['after'],'下次'),('unknown' if data['unknown'] else '','未确认')]:
            if token:timeline.insert('','end',iid=token,values=('日期未确认' if token=='unknown' else token,label))
        for month,counts in sorted(data['months'].items(),reverse=True):
            timeline.insert('','end',iid=month,values=(month,'整月',*counts))
        if timeline.get_children():timeline.selection_set(timeline.get_children()[0])
    def drill():
        if not active_track or not timeline.selection():return
        route=active_track[0];period=timeline.selection()[0]
        target=Scope(route.source,route.target,route.keys,period=period,order=route.order,order_column=route.order_column)
        remember();changed(new_scope=target);lookup()
    timeline.bind('<Double-1>',lambda _:drill())
    timeline.bind('<Return>',lambda _:drill())
    def linked(target):
        if not grid.selection() or not cache or target not in tables:
            status.config(text='请先选择一条结果，并确认目标表可用。');return
        src=tables[selector.get()];dest=tables[target]
        meta=cache[int(grid.selection()[0])][2]
        try:
            if scope:scope.source.verify()
            route=association(src,dest,meta)
        except OSError:
            clear();status.config(text='源表不可用，请重新打开。');return
        except ValueError as exc:
            status.config(text=str(exc));return
        idx=preferred(dest)
        if idx is None:
            status.config(text='目标表没有可识别的展示列，请切换后手动选择。');return
        remember()
        selector.set(target);changed(new_scope=route,restore_col=idx);lookup()
    def restore():
        if not history:return
        name,idx,term,prev,track=history.pop()
        selector.set(name);changed(new_scope=prev,restore_col=idx)
        query.insert(0,term);lookup(track)
    def reset():
        history.clear();aliases.clear();changed()
    def shield(*_):
        reset();window.iconify()
    ttk.Button(top,text='搜索',command=lookup).pack(side='left',padx=5)
    ttk.Button(top,text='回顾这段往来',command=review_track).pack(side='left')
    ttk.Button(top,text='核对同单记录',command=lambda:review_track(True)).pack(side='left',padx=3)
    more=ttk.Button(tools,text='继续查看',width=9);more.pack(side='left')
    back=ttk.Button(tools,text='返回上次查询',width=12,command=restore)
    back.pack(side='left',padx=5)
    for target,label in [('证据','查证据'),('人物','查人物'),('群分类','查群分类'),('月度','看同月')]:
        button=ttk.Button(tools,text=label,width=8,command=lambda name=target:linked(name))
        if target not in tables:button.configure(state='disabled')
        button.pack(side='left',padx=2)
    ttk.Button(tools,text='停止并清空',command=reset).pack(side='left')
    ttk.Button(tools,text='遮屏  Esc',command=shield).pack(side='right')
    selector.bind('<<ComboboxSelected>>',changed);cols.bind('<<ComboboxSelected>>',clear)
    grid.bind('<<TreeviewSelect>>',select);query.bind('<Return>',lambda e:lookup())
    term_var=tk.StringVar()
    query.configure(textvariable=term_var)
    term_var.trace_add('write',lambda *_:clear() if job else None)
    window.bind('<Escape>',shield);window.protocol('WM_DELETE_WINDOW',lambda:(clear(),window.destroy()))
    selector.set('证据' if '证据' in tables else next(iter(tables)));changed();window.mainloop()


def evidence_audit(table,stop):
    columns=text_columns(table)
    if not columns:raise ValueError('没有可唯一识别的证据文字列。')
    try:keys=track_fields(table)
    except ValueError:keys=[]
    a=dict(total=0,visible=0,full=0,text=0,summary=0,blank=0,held=0,linked=0,month=0,day=0,
           media=dict(voice=0,image=0,video=0,file=0))
    by_column={table.roles.get(role):label for role,label in [('正文','full'),('文本','text'),('摘要','summary')]}
    for _,row in records(table,stop):
        a['total']+=1
        column=next((i for i in columns if row[i].strip()),None)
        if column is None:
            a['blank']+=1
            continue
        if private(row[column]):
            a['held']+=1
            continue
        marker=media_marker(row[column])
        if marker:
            a['media'][marker]+=1
            continue
        a['visible']+=1
        a[by_column[column]]+=1
        if keys and all(usable_id(row[table.roles[k]]) for k in keys):
            a['linked']+=1
            label=calendar_label(row[table.roles['时间']])
            if label:a['month']+=1
            if len(label)==10:a['day']+=1
    if stop.is_set():raise ValueError('已停止，不返回部分统计。')
    return a


def report_routes(tables):
    """Report known roles only. This is a header check, not a join against actual records."""
    evidence=tables.get('证据')
    if not evidence:
        yield '缺少可读的证据表，无法核对关联。'
        return
    roles=[k for k in ('正文','文本','摘要') if k in evidence.roles]
    yield '可查文字列类型 · '+('、'.join(roles) if roles else '未识别，请在本机手动选列')
    if '正文' not in roles:
        yield '未识别明确的正文列，不能确认全文覆盖。'
    for name in ('人物','群分类','月度'):
        dest=tables.get(name)
        if not dest:continue
        if name=='月度':
            support='两表有时间列，逐条核实年月' if '时间' in dest.roles and '时间' in evidence.roles else '未识别到两表时间列'
        else:
            keys=list(shared_ids(evidence,dest))
            support='、'.join(keys) if keys else '缺少可确认的同名编号列'
        if preferred(evidence) is None or preferred(dest) is None:
            support+='，缺少自动展示列'
        yield '证据与'+name+' · '+support
    yield '仅检查表头。批次、编号体系、内容完整性和实际匹配结果待本机核实。'


def main():
    parser=argparse.ArgumentParser()
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--check',action='store_true')
    mode.add_argument('--audit',action='store_true')
    args=parser.parse_args()
    try:
        folder=root_folder()
        if args.audit:
            try:
                counts=evidence_audit(inspect(folder,'证据'),threading.Event())
            except (OSError,ValueError,csv.Error):
                print('证据表不可读、列不明确或格式有误，未返回部分数量。')
                return 1
            print('证据表共 {total} 行，可查 {visible}，空白 {blank}，已过滤 {held}'.format(**counts))
            print('媒体占位单列，语音 {voice}，图片 {image}，视频 {video}，文件 {file}'.format(**counts['media']))
            print('按首个非空文字列统计，正文 {full}，文本 {text}，摘要 {summary}'.format(**counts))
            print('具备回看所需编号和时间列 {linked}，其中月份明确 {month}，精确到日 {day}'.format(**counts))
            print('仅统计证据表，不能据此确认历史消息完整性或身份一致。')
            return 0
        if not args.check:
            desktop(folder)
            return 0
        tables,issues=inventory(folder)
        for k in FILES:
            if k in issues:print(k,issues[k]);continue
            t=tables[k]
            print(k,t.encoding,repr(t.delimiter),'列数',len(t.headers),'可识别',','.join(t.roles))
        for line in report_routes(tables):print(line)
        return int(bool(issues))
    except Exception:
        print('未打开。请检查 Windows 本机目录、文件可用性及 Python 自带 Tk。')
        return 1


if __name__=='__main__':
    sys.exit(main())
