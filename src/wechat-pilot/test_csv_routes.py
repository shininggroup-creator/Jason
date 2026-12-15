"""Synthetic cross-table checks. Add --window on a test desktop to exercise Tk."""
from pathlib import Path
import csv
import runpy
import sys
import tempfile
import threading

api=runpy.run_path(str(Path(__file__).resolve().parent/'tools/local_tables.py'))
def check(tables):
    month=api['calendar_month']
    assert month('2024-02-29 22:15:30')=='2024-02'
    assert month('2024年2月')=='2024-02' and month('2024/02/29')=='2024-02'
    assert month('2024-02-29T23:30:00-08:00')=='2024-02'
    assert not any(month(w) for w in ['2025-02-29','2024-13','22/04/06','2024-03-01 25:00','2024-02/01','2024年4-01','2024-02-01日'])
    def rows(name,role,term='',scope=None):
        t=tables[name];result=[]
        api['search'](t,t.roles[role],term,threading.Event(),lambda row:result.append(row) or True,scope=scope)
        return result
    def route(a,b,meta):return api['association'](tables[a],tables[b],meta)
    hits=rows('证据','会话编号','C1')
    assert len(hits)==3
    person=route('证据','人物',hits[0][2])
    assert len(rows('人物','称呼',scope=person))==1
    source=rows('人物','称呼',scope=person)[0]
    evidence=route('人物','证据',source[2])
    assert len(rows('证据','正文',scope=evidence))==2
    assert len(rows('证据','正文','样品',scope=evidence))==1
    assert not rows('证据','正文','其他',scope=evidence)
    month_scope=route('证据','月度',hits[0][2])
    result=rows('月度','数量',scope=month_scope)
    assert len(result)==1 and result[0][1]=='8'
    linked=route('月度','证据',result[0][2])
    assert len(rows('证据','正文',scope=linked))==3
    assert rows('群分类','称呼',scope=route('证据','群分类',rows('证据','正文','群议题')[0][2]))[0][1]=='测试组'
    for meta in ({'会话编号':'C1'}, {'会话编号':'C1','人物编号':'unknown'}, {'会话编号':'','人物编号':'X'}):
        try:route('人物','证据',meta)
        except ValueError:pass
        else:raise AssertionError('unsafe join')

def gui(folder):
    import tkinter as tk
    from tkinter import ttk
    from unittest.mock import patch
    failures=[];finished=[]
    original=tk.Tk.mainloop
    def run(window):
        def children(parent):
            for w in parent.winfo_children():
                yield w
                yield from children(w)
        widgets=list(children(window))
        box=next(w for w in widgets if type(w) is ttk.Entry)
        grid=next(w for w in widgets if isinstance(w,ttk.Treeview))
        table,col=[w for w in widgets if isinstance(w,ttk.Combobox)]
        btn={w.cget('text'):w for w in widgets if isinstance(w,ttk.Button)}
        detail=next(w for w in widgets if type(w) is tk.Text)
        def click(label):
            assert not btn[label].instate(['disabled']),label
            btn[label].invoke()
        def choose():
            grid.selection_set(grid.get_children()[0])
        def ready(name,n):
            assert table.get()==name and len(grid.get_children())==n,(name,table.get(),len(grid.get_children()))
        def steps():
            assert '联合搜索' in col.get()
            box.insert(0,'次要')
            click('搜索');yield
            ready('证据',1)
            choose();yield
            assert '摘要' in detail.get('1.0','end') and '次要' in detail.get('1.0','end')
            box.delete(0,'end')
            box.insert(0,'样品')
            click('搜索');yield
            ready('证据',1)
            choose();yield
            assert '寄样品' in detail.get('1.0','end') and '正文' in detail.get('1.0','end')
            timeline=next(w for w in widgets if isinstance(w,ttk.Treeview) and w is not grid)
            click('回顾这段往来');yield
            assert timeline.winfo_ismapped() and not grid.winfo_ismapped()
            assert timeline.get_children()==('2024-02-29','2024-03-02','2024-03','2024-02')
            timeline.selection_set('2024-03-02');click('查看所选时段');yield
            ready('证据',1)
            choose();yield
            assert '按期交付' in detail.get('1.0','end') and not timeline.winfo_ismapped()
            click('返回上次查询');yield
            assert timeline.winfo_ismapped()
            timeline.selection_set('2024-02');click('查看所选时段');yield
            ready('证据',1)
            choose();yield
            assert '寄样品' in detail.get('1.0','end')
            click('返回上次查询');yield
            click('返回上次查询');yield
            ready('证据',1)
            assert box.get()=='样品' and not timeline.get_children()
            choose()
            click('查人物');yield
            ready('人物',1)
            choose();click('查证据');yield
            ready('证据',2)
            click('搜索');yield
            ready('证据',2)
            box.insert(0,'样品');click('搜索');yield
            ready('证据',1)
            choose();click('看同月');yield
            ready('月度',1)
            choose();click('查证据');yield
            ready('证据',3)
            click('返回上次查询');yield
            ready('月度',1)
            click('返回上次查询');yield
            ready('证据',1)
            assert box.get()=='样品'
            click('停止并清空');yield
            ready('证据',0)
            assert not box.get() and btn['返回上次查询'].instate(['disabled'])
            box.insert(0,'约定寄送');click('搜索');yield
            ready('证据',1)
            choose();yield
            click('核对同单记录');yield
            assert timeline.get_children()==('2026-04-08','2026-04-11','2026-04')
            timeline.selection_set('2026-04-11');click('查看所选时段');yield
            ready('证据',1)
            choose();yield
            assert '改期' in detail.get('1.0','end') and col.instate(['disabled'])
            click('停止并清空');yield
            assert not col.instate(['disabled'])
            box.insert(0,'分页');click('搜索');yield
            ready('证据',50)
            click('继续查看');yield
            ready('证据',5)
            choose();click('回顾这段往来');yield
            assert timeline.winfo_ismapped()
            click('遮屏  Esc');yield
            assert not timeline.get_children() and not timeline.winfo_ismapped()
            assert not grid.get_children() and not box.get() and not detail.get('1.0','end').strip()
            finished.append(True)
        stream=steps()
        def advance():
            try:next(stream)
            except StopIteration:window.destroy();return
            window.after(150,advance)
        def fail(kind,exc,trace):
            failures.append(exc);window.destroy()
        window.report_callback_exception=fail
        window.after(150,advance)
        window.after(14000,window.destroy)
        original(window)
    with patch.object(tk.Tk,'mainloop',run):
        api['desktop'](folder)
    if failures:raise failures[0]
    assert finished

with tempfile.TemporaryDirectory() as td:
    base=Path(td)
    def save(name,rows):
        with (base/api['FILES'][name]).open('w',encoding='utf-8-sig',newline='') as f:
            csv.writer(f).writerows(rows)
    save('月度',[['年月','消息数'],['2024年2月',8],['2024-03',5]])
    save('人物',[['conv_id','person_id','称呼'],['C1','P1','同名'],['C10','P2','同名']])
    save('群分类',[['conv_id','群名','分类'],['G1','测试组','工作']])
    save('证据',[['conv_id','person_id','时间','正文'],
        ['C1','P1','2024-02-29 22:15:30','寄样品'],
        ['C1','P1','2024-03-02','按期交付'],
        ['C1','P9','2024-02-01','其他身份'],
        ['C10','P2','2024-02-08','其他会话'],
        ['G1','unknown','2024-04-02','群议题'],
        *[['D'+str(n),'B','2025-01-02','分页演示'] for n in range(55)]])
    tables,issues=api['inventory'](base)
    assert not issues
    check(tables)
    report='\n'.join(api['report_routes'](tables))
    assert '证据与人物 · 会话编号、人物编号' in report
    assert '证据与群分类 · 会话编号' in report and '两表有时间列' in report
    assert all(item not in report for item in ('conv_id','person_id','寄样品','同名','C1',str(base)))
    with (base/api['FILES']['证据']).open(encoding='utf-8-sig',newline='') as f:
        raw=list(csv.reader(f))
    save('证据',[raw[0]+['文本','摘要']]+[r+['', '次要样品' if i==0 else ''] for i,r in enumerate(raw[1:])]+[
        ['Q1','K1','2026-04-08','订单 Q-7 约定寄送','',''],
        ['Q1','K1','2026-04-09','订单 Q-70 取消','',''],
        ['Q1','K2','2026-04-10','订单 Q-7 别人','',''],
        ['Q1','K1','2026-04-11','订单 Q-7 改期','',''],
        ['Q1','K1','2026-04-11','https://example.invalid/#Q-7','',''],
        ['X','Y','2024-04-01','甲','测试多行\n补录','乙'],
        ['Y','Z','2024-04-05','','','仅有摘要'],
        ['Z','Q','2024-04-20','已过滤验证码','','已过滤']])
    tbl=api['inspect'](base,'证据')
    assert api['preferred'](tbl)==api['ALL_TEXT']
    def union(term):
        found=[]
        counts=api['search'](tbl,api['ALL_TEXT'],term,threading.Event(),lambda row:found.append(row) or True)
        return [(cell,meta['命中列']) for _,cell,meta in found],counts[2]
    assert union('样品')==([('寄样品','正文')],0)
    assert union('次要')==([('次要样品','摘要')],0)
    assert union('测试 补录')==([('测试多行\n补录','文本')],0)
    assert union('甲 乙')==([],0)
    assert union('仅有')==([('仅有摘要','摘要')],0)
    assert union('已过滤')==([],1)
    if '--window' in sys.argv:gui(base)
    tables,issues=api['inventory'](base)
    assert not issues
    source=tables['人物']
    bound=api['association'](source,tables['证据'],{'会话编号':'C1','人物编号':'P1'})
    save('人物',[['conv_id','person_id','称呼'],['C1','P2','变更']])
    try:
        api['search'](tables['证据'],3,'',threading.Event(),lambda x:True,scope=bound)
    except ValueError:pass
    else:raise AssertionError('stale association')
    save('证据',[['chat_id','摘要'],['C1','仅摘要']])
    report='\n'.join(api['report_routes'](api['inventory'](base)[0]))
    assert '不能确认全文覆盖' in report and '缺少可确认的同名编号列' in report
    assert '未识别到两表时间列' in report and '仅摘要' not in report
    save('证据',[['conv_id','正文'],*([['C1','用于检查中断']]*20002)])
    stop=threading.Event()
    progress=[]
    def cancel(n):
        progress.append(n)
        stop.set()
    counts=api['search'](api['inspect'](base,'证据'),1,'未命中',stop,lambda row:True,progress=cancel)
    assert progress==[20000] and counts==(20000,0,0)
print('PASS filtered bidirectional evidence links, stable keys, exported months and ambiguous identifiers',
      'with Tk' if '--window' in sys.argv else 'without Tk')
