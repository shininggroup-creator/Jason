"""WX1 aggregate-first contact review. Synthetic inputs only."""
from pathlib import Path
import json
import shutil
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parent
sample=json.loads(next(l for l in (root/'docs/03-memory.md').read_text(encoding='utf8').splitlines() if l.startswith('    {')))
def batch(name,rows):
    return dict(name=name,mimeType='application/json',buffer='\n'.join(json.dumps(r) for r in rows).encode())
records=[]
def add(chat,day,me=False,**kw):
    i=len(records)+1
    base=dict(sample,chat_id=chat,time=day+'T09:15:00',msg_id=f'm{i}',seq=i,sender_id='self' if me else 'other1',
              direction='self' if me else 'other',text='核对样本'+str(i))
    records.append(dict(base,**kw))
add('alpha','2024-01-29')
add('alpha','2024-02-29',True)
add('alpha','2024-02-29')
add('bravo','2024-01-30')
add('bravo','2024-02-29',True)
add('bravo','2024-02-29')
add('charlie','2024-01-31',True)
add('delta','2024-01-30')
add('echo','2024-02-01')
add('ignored','2024-03-03',kind='image',text='')
add('group','2024-03-01',chat_type='group')
add('hidden','2024-03-02',text='验证码示例')
add('unknown','2024-03-04',direction='unknown',sender_id='unknown')
add('old','2023-12-31')
add('alpha','2023-11-01',True)
files=[batch('wx1-0001.jsonl',records[::2]),batch('wx1-0002.jsonl',records[1::2])]
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=browser.new_page(viewport={'width':320,'height':850})
    p.set_default_timeout(4000)
    errors=[];network=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:network.append(r.url))
    p.route('**/*',lambda r:r.fulfill(path=root/'Secretary.html',content_type='text/html'))
    def query(q):
        p.fill('section input',q)
        p.press('section input','Enter')
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    out=p.locator('#toolBody')
    field=p.get_by_label('选择多份记忆文件')
    remote='https://pilot.test/'
    local='http://127.0.0.1:8787/'
    p.goto(remote)
    p.wait_for_selector('#status:not(:empty)')
    query('往来变化')
    assert not field.count() and '请在电脑上' in out.inner_text()
    p.goto(local)
    p.wait_for_selector('#status:not(:empty)')
    p.evaluate("""()=>{initialize([['2024-01-01 09:00','alpha','对方','示例']],false,[],{profiles:new Map()});
        const c=document.createElement('canvas');c.width=c.height=112;
        profiles.set('alpha',{...profile('alpha'),photo:c.toDataURL('image/jpeg').split(',')[1]})}""")
    click('核对微信记录')
    field.set_input_files(files)
    p.get_by_label('整批总份数').fill('2')
    click('只核对全部文件数量')
    click('用本批文件查看往来变化')
    assert field.evaluate('x=>x.files.length')==2 and p.get_by_label('整批总份数').input_value()=='2'
    assert not out.locator('.wxCompare').count()
    click('比较往来情况')
    cards=out.locator('.wxCompareCard')
    cards.first.wait_for()
    assert cards.count()==5 and '核对样本' not in out.text_content() and 'alpha' not in out.text_content()
    assert not out.locator('[data-photo=true]').count()
    assert '本期 2024-01-31 至 2024-02-29' in out.inner_text()
    kind=p.get_by_label('按往来情况查看')
    for k,n in [('mine',1),('other',1),('quiet',1),('both',2),('resumed',1)]:
        kind.select_option(k)
        assert cards.count()==n,k
    kind.select_option('all')
    p.get_by_label('排列方式').select_option('prior')
    p.get_by_label('仅看本期开始前').check()
    assert cards.count()==1 and '间隔 30 个完整日' in cards.inner_text()
    p.get_by_label('仅看本期开始前').uncheck()
    kind.select_option('resumed')
    assert '间隔 30 个完整日' in cards.inner_text() and '1 天双方发言' in cards.inner_text()
    cards.locator('summary').click()
    assert '第 1 份第 1 行' in cards.inner_text() and '第 2 份第 1 行' in cards.inner_text()
    assert '核对样本' not in cards.text_content()
    cards.get_by_text('查看这一条').first.click()
    cards.get_by_text('核对样本1',exact=True).wait_for()
    assert '核对样本2' not in cards.inner_text()
    cards.locator('summary').click()
    p.wait_for_function("()=>!document.querySelector('.wxCompareCard').textContent.includes('核对样本')")
    p.get_by_label('每期天数').select_option('60')
    assert cards.count()==1 and '间隔 88 个完整日' in cards.inner_text()
    p.get_by_label('每期天数').select_option('90')
    assert cards.count()==0
    kind.select_option('all')
    p.get_by_label('截至日期').fill('2024-01-30')
    assert cards.count()==4 and '2024-02-29' not in out.locator('.wxCompareResults').inner_text()
    p.get_by_label('用临时编号').uncheck()
    assert not cards.count()
    click('比较往来情况')
    cards.first.wait_for()
    p.get_by_label('查会话代号').fill('alpha')
    assert cards.count()==1 and 'alpha' in cards.inner_text()
    p.get_by_label('已核实同一人').check()
    cards.locator('canvas[data-photo=true]').wait_for()
    assert p.locator('#tool').evaluate('x=>x.scrollWidth<=x.clientWidth')
    p.evaluate('pauseScreen()')
    assert not cards.count() and not field.input_value()
    p.click('#resume')
    assert p.get_by_label('用临时编号').is_checked()
    field.set_input_files([files[0],batch('wx1-0002.jsonl',[records[0]])])
    click('比较往来情况')
    out.get_by_text('校验冲突',exact=False).first.wait_for()
    assert not cards.count() and 'alpha' not in out.inner_text()
    assert not errors and network==[remote,local],(errors,network)
    browser.close()
print('PASS local-only periods, evidence, boundary days, carryover, photos, shield and duplicates')
