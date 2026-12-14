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
    "称呼": "display_name contact_name peer_name alias nickname remark name person 群名 群名称 名称 昵称 会话名称 备注名 联系人 人物 姓名",
    "类别": "category classification group_type relation relationship topic tag label 类别 分类 群分类 群类型 类型 主题 标签 关系 关系类型",
    "方向": "direction is_me speaker sender_role 方向 发言人 发送人 是否本人",
    "数量": "count n total messages message_count msg_count total_msgs msg_total 消息数 消息总数 消息条数 总条数 条数 记录数",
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
        hits=[i for i,h in enumerate(headers) if heading(h) in acceptable and not SENSITIVE_HEADER.search(norm(h))]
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


def search(table,column,term,stop,emit,exact=False,display=None):
    if not 0<=column<len(table.headers) or SENSITIVE_HEADER.search(norm(table.headers[column])):
        raise ValueError('不可查找该列')
    if display is not None and (not exact or display!=evidence_column(table)):
        raise ValueError('未确认可显示的证据列')
    if not term.strip() or len(term)>160 or private(term):raise ValueError('请输入非敏感检索词')
    words=norm(term).split()
    scanned=matched=held=0
    for line,row in records(table,stop):
        scanned+=1
        value=row[column]
        if exact:
            if value!=term:continue
        else:
            text=norm(value)
            if not all(w in text for w in words):continue
        if display is not None:value=row[display]
        if private(value):
            held+=1
            continue
        fields={k:row[i] for k,i in table.roles.items()
                if k not in ('正文','文本','摘要') and row[i] and len(row[i])<=100 and not private(row[i])}
        matched+=1
        if not emit((line,value,fields)):break
    return scanned,matched,held


def desktop(folder):
    import tkinter as tk
    from tkinter import ttk
    window=tk.Tk()
    window.title('微信秘书 · 本机四表')
    window.geometry('900x690')
    window.minsize(620,520)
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
    message=ttk.Label(frame,wraplength=565)
    message.grid(row=4,sticky='w')
    tools=ttk.Frame(frame);tools.grid(row=5,sticky='ew',pady=10)
    grid=ttk.Treeview(frame,columns=('line','date','kind','value'),show='headings',selectmode='browse',height=9)
    for k,title,width in [('line','源表行号',85),('date','时间',145),('kind','类别',105),('value','匹配片段',270)]:
        grid.heading(k,text=title);grid.column(k,width=width,stretch=k=='value')
    grid.grid(row=6,sticky='nsew')
    scroll=ttk.Scrollbar(frame,orient='vertical',command=grid.yview)
    scroll.grid(row=6,column=1,sticky='ns');grid.configure(yscrollcommand=scroll.set)
    status=ttk.Label(frame,text='选择列后输入关键词。空格分开，需在同一个单元格中全部出现。')
    status.grid(row=7,sticky='w',pady=8)
    detail=tk.Text(frame,height=7,wrap='word',state='disabled',font=('Microsoft YaHei UI',11))
    detail.grid(row=8,sticky='nsew')
    cache=[];fields=[];job=None;generation=0
    result_column=tk.StringVar()
    def show(text=''):
        detail.configure(state='normal');detail.delete('1.0','end');detail.insert('1.0',text);detail.configure(state='disabled')
    def clear(*_):
        nonlocal job,generation
        generation+=1
        if job:job.set()
        job=None
        cache.clear();grid.delete(*grid.get_children());show()
        status.config(text='已清空本次结果。')
        more.config(state='disabled')
    def changed(*_):
        clear()
        table=tables[selector.get()]
        fields[:]=[i for i,h in enumerate(table.headers) if not SENSITIVE_HEADER.search(norm(h))]
        labels=[]
        for i in fields:
            role=next((k for k,v in table.roles.items() if v==i),'手选')
            labels.append(f'{role} · {table.headers[i][:42]}')
        query.delete(0,'end')
        cols.set('');cols.config(values=labels)
        prefer=next((table.roles[k] for k in ('正文','文本','摘要','称呼','时间','类别') if k in table.roles),None)
        if fields:cols.current(fields.index(prefer) if prefer is not None else 0)
        message.config(text='表头识别到正文列，范围以文件实际内容为准。' if '正文' in table.roles else '未唯一识别正文列。请核对所选字段，片段无法还原被省略的原文。')
    def lookup(exact=False,display=None):
        nonlocal job
        clear()
        if cols.current()<0:return
        table=tables[selector.get()];idx=fields[cols.current()];term=query.get()
        result_column.set(table.headers[idx if display is None else display])
        stop=job=threading.Event();stamp=generation
        events=queue.Queue(maxsize=2)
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
                counts=search(table,idx,term,stop,emit,exact,display)
                if batch:send(('page',batch))
                send(('end',counts))
            except (UnicodeError,csv.Error,OSError):
                send(('error','编码或文件读取异常，请检查源表。'))
            except ValueError as exc:send(('error',str(exc)))
            except Exception:send(('error','未完成，请检查表结构。'))
        def receive():
            if stop.is_set() or stamp!=generation:return
            try:typ,value=events.get_nowait()
            except queue.Empty:window.after(50,receive);return
            if typ=='error':clear();status.config(text=value);return
            if typ=='end':
                status.config(text='读完 %d 行 · 匹配 %d 行 · 疑似敏感已过滤 %d 行'%value);return
            cache[:]=value
            grid.delete(*grid.get_children());show()
            for i,(line,cell,metadata) in enumerate(cache):
                grid.insert('','end',iid=str(i),values=(line,metadata.get('时间',''),metadata.get('类别',''),' '.join(cell.split())[:100]))
            status.config(text=f'本页 {len(cache)} 条。点击结果查看所选字段。继续查看以核对是否读完。')
            def advance():
                more.config(state='disabled');status.config(text='正在查找后续…');receive()
            more.config(state='normal',command=advance)
            with events.mutex:
                finished=bool(events.queue and events.queue[0][0]=='end')
            if finished:more.config(state='disabled');receive()
        threading.Thread(target=worker,daemon=True).start()
        window.after(25,receive)
    def select(*_):
        if grid.selection() and int(grid.selection()[0])<len(cache):
            line,cell,_=cache[int(grid.selection()[0])]
            show(f'第 {line} 行 · {result_column.get()}\n\n'+cell)
    def linked():
        if not grid.selection() or not cache or '证据' not in tables:
            status.config(text='请先选择一条结果，并确认存在证据表。');return
        src=tables[selector.get()];dest=tables['证据']
        meta=cache[int(grid.selection()[0])][2]
        for k in IDENTITIES:
            if k not in meta or k not in src.roles:continue
            try:idx=link(src,dest,src.roles[k])
            except ValueError:continue
            display=evidence_column(dest)
            if display is None:
                status.config(text='未找到证据正文、摘要或行号列，请在证据表手选列。');return
            selector.set('证据');changed();cols.current(fields.index(idx))
            query.delete(0,'end');query.insert(0,meta[k]);lookup(True,display);return
        status.config(text='没有同名且明确的编号，已停止关联。不会按姓名猜测。')
    def shield(*_):
        clear();query.delete(0,'end');window.iconify()
    ttk.Button(top,text='搜索',command=lookup).pack(side='left',padx=5)
    more=ttk.Button(tools,text='继续查看');more.pack(side='left')
    ttk.Button(tools,text='按编号查证据',command=linked).pack(side='left',padx=8)
    ttk.Button(tools,text='停止并清空',command=clear).pack(side='left')
    ttk.Button(tools,text='遮屏  Esc',command=shield).pack(side='right')
    selector.bind('<<ComboboxSelected>>',changed);cols.bind('<<ComboboxSelected>>',clear)
    grid.bind('<<TreeviewSelect>>',select);query.bind('<Return>',lambda e:lookup())
    term_var=tk.StringVar()
    query.configure(textvariable=term_var)
    term_var.trace_add('write',lambda *_:clear() if job else None)
    window.bind('<Escape>',shield);window.protocol('WM_DELETE_WINDOW',lambda:(clear(),window.destroy()))
    selector.set('证据' if '证据' in tables else next(iter(tables)));changed();window.mainloop()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    try:
        folder=root_folder()
        if not args.check:
            desktop(folder)
            return 0
        tables,issues=inventory(folder)
        for k in FILES:
            if k in issues:print(k,issues[k]);continue
            t=tables[k]
            print(k,t.encoding,repr(t.delimiter),'列数',len(t.headers),'可识别',','.join(t.roles))
        return int(bool(issues))
    except Exception:
        print('未打开。请检查 Windows 本机目录、文件可用性及 Python 自带 Tk。')
        return 1


if __name__=='__main__':
    sys.exit(main())
