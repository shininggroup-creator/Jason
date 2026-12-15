"""Synthetic local-only CSV tests. No real account files, paths or credentials."""
import csv
import runpy
import tempfile
import threading
from pathlib import Path

api=runpy.run_path(str(Path(__file__).with_name('tools')/'local_tables.py'))
files=api['FILES']
def make(name,rows,enc='utf-8-sig',sep=','):
    with (base/files[name]).open('w',encoding=enc,newline='') as f:
        csv.writer(f,delimiter=sep).writerows(rows)

def find(t,key,word,exact=False,display=None):
    items=[]
    stats=api['search'](t,t.roles[key],word,threading.Event(),lambda hit:items.append(hit) or True,exact,display)
    return stats,items

def reject(call):
    try:call()
    except ValueError:return
    raise AssertionError('expected rejection')

with tempfile.TemporaryDirectory() as folder:
    base=Path(folder)
    make('月度',[['月份','消息总数'],['2025-03',70]],'utf-16','\t')
    make('人物',[['conv_id','备注名','关系'],['C01','同名','往来'],['C02','同名','合作']],'gb18030',';')
    make('群分类',[['群ID','群名','群分类'],['g1','演示组','服务']],'utf-8','|')
    make('证据',[['conv_id','消息时间','原文','片段','来源行','password'],
             ['C01','2025-01','第一行，计划\n第二行,交付','简短',111,''],
             ['C02','2025-02','不同人的说法','其他',113,''],
             ['c01','2025-02','大小写不同','其他',114,''],
             ['C01','2025-03','交付 验证码已过期','需过滤',115,'']])
    tables,issues=api['inventory'](base)
    assert not issues and len(tables)==4
    assert tables['月度'].encoding=='utf-16' and tables['人物'].encoding=='gb18030'
    assert find(tables['月度'],'时间','2025')[1][0][2]['数量']=='70'
    assert find(tables['群分类'],'类别','服务')[1][0][2]['称呼']=='演示组'
    people=tables['人物'];t=tables['证据']
    assert len(find(people,'称呼','同名')[1])==2
    assert api['link'](people,t,people.roles['会话编号'])==0
    reject(lambda:api['link'](people,t,people.roles['称呼']))
    reject(lambda:api['link'](tables['群分类'],t,0))
    assert api['evidence_column'](t)==2
    stats,hits=find(t,'会话编号','C01',True,2)
    assert stats==(4,1,1) and hits[0][1]=='第一行，计划\n第二行,交付'
    assert find(t,'正文','计划 交付')[1]==hits
    assert find(t,'正文','不同人的说法')[1][0][0]==4
    assert find(t,'摘要','计划')[1]==[]
    reject(lambda:api['search'](t,5,'x',threading.Event(),print))
    reject(lambda:find(t,'正文','密码'))
    for column in ('voice_transcript','Voice-Transcript','Voice Transcript'):
        make('证据',[['原文',column],['[图片]','不可直查']])
        check=api['inspect'](base,'证据')
        reject(lambda:api['search'](check,1,'不可直查',threading.Event(),lambda hit:True))
    make('证据',[['id','摘要'],['p','仅有片段']])
    reject(lambda:find(t,'正文','交付'))
    changed=api['inspect'](base,'证据')
    assert '正文' not in changed.roles and api['evidence_column'](changed)==1
    make('证据',[['time','time'],['a','b']])
    assert '证据' in api['inventory'](base)[1]
    make('证据',[['ts','content'],['too','many','columns']])
    reject(lambda:find(api['inspect'](base,'证据'),'文本','many'))
    make('证据',[['ts','content','message'],['date','one','two']])
    assert '文本' not in api['inspect'](base,'证据').roles
    stop=threading.Event();stop.set()
    assert not list(api['records'](changed:=api['inspect'](base,'证据'),stop))
print('PASS synthetic four-CSV mapping, full cell search, multi-line positions, exact joins, filtering and source changes')
