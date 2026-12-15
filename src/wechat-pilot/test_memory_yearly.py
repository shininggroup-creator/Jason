"""Per-chat annual evidence, gaps, distinct days and query scope."""
import json
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':800})
    p.set_default_timeout(4000)
    url='https://pilot.test/'
    errors=[]
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('dialog',lambda d:d.accept())
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    def query(t):
        p.fill('section input',t)
        p.press('section input','Enter')
    root=Path(__file__).resolve().parent
    item=json.loads(next(x for x in (root/'docs/03-memory.md').read_text(encoding='utf8').splitlines() if x.startswith('    {')))
    def row(i,**kw):
        return dict(item,seq=i,msg_id='m'+str(i),**kw)
    query('跨批查记忆')
    out=p.locator('#toolBody')
    def run(*parts):
        p.get_by_label('选择多份记忆文件').set_input_files([dict(name=str(i)+'.jsonl',mimeType='application/json',buffer='\n'.join(map(json.dumps,part)).encode()) for i,part in enumerate(parts)])
        click('开始跨批查询')
        p.wait_for_selector('#toolBody:has-text("可查私聊"),#toolBody:has-text("冲突")')
    p.get_by_label('原话关键词').fill('线索')
    mask=p.get_by_label('用临时编号隐藏全部会话代号')
    mask.check()
    first=[row(i,time='2019-01-01T12:00:00',text='线索甲') for i in range(1,12)]
    later=[row(12,time='2019-01-01T13:00:00',direction='self',sender_id='self',text='普通'),
           row(13,time='2019-01-02T13:00:00',text='普通'),
           row(14,time='2022-01-02T13:00:00',text='普通'),
           row(15,time='2023-01-02T13:00:00',text='线索乙')]
    title='按年看这个会话的往来'
    run(later,first+[row(16,chat_id='c2',text='线索丙')])
    assert not out.get_by_text(title).count()
    out.locator('article').first.get_by_text('只看这个会话').click()
    out.get_by_text(title).click()
    cards=out.locator('.year-review')
    cards.first.wait_for()
    assert cards.count()==3 and '有记录 2 天 · 双方发言 1 天' in cards.first.inner_text()
    assert '我 1 条 · 对方 12 条 · 匹配 11 条' in cards.first.inner_text()
    assert '我先发 0 天 · 对方先发 1 天' in cards.first.inner_text()
    assert '2020 至 2021 年 · 未见可查文字' in out.inner_text()
    assert '匹配 0 条' in cards.nth(1).inner_text() and not cards.nth(1).locator('button').count()
    assert '普通' not in out.inner_text() and 'c1' not in out.inner_text()
    click('定位 2023 年首条匹配')
    out.locator('article').filter(has_text='本年首条匹配').get_by_text('线索乙').wait_for()
    click('返回全部匹配')
    assert not cards.count()
    run(first)
    out.get_by_text(title).click()
    cards.first.wait_for()
    assert cards.count()==1 and '双方发言 0 天' in cards.first.inner_text()
    def pair(i,day,first,second):
        return [row(i,time=day+'T'+first,text='线索甲',direction='self',sender_id='self'),
                row(i+1,time=day+'T'+second,text='普通')]
    pairs=[]
    for i,day in enumerate(['2023-12-31','2024-01-01','2024-01-30','2024-01-31','2024-02-29']):
        pairs.extend(pair(2*i+1,day,'10:00:00','10:00:00' if i==4 else '11:00:00' if i<3 else '09:00:00'))
    run(pairs[1::2],pairs[::2])
    out.get_by_text(title).click()
    out.get_by_text('对比最近两个 30 天').click()
    recent,prior=out.locator('.wx-period').all()
    assert '2024-01-31 至 2024-02-29' in recent.inner_text()
    assert '我先发 0 天 · 对方先发 1 天 · 同秒无法判断 1 天' in recent.inner_text()
    assert '2024-01-01 至 2024-01-30' in prior.inner_text()
    assert '我先发 2 天 · 对方先发 0 天' in prior.inner_text()
    assert '我先发 2 天 · 对方先发 1 天 · 同秒无法判断 1 天' in cards.last.inner_text()
    assert '普通' not in out.inner_text() and 'c1' not in out.inner_text()
    assert p.evaluate("document.querySelector('#tool').scrollWidth<=document.querySelector('#tool').clientWidth")
    recent.get_by_text('查看匹配日期 · 2 天').click()
    recent.get_by_label('按当天发言情况筛选').select_option('对方先发')
    assert recent.locator('button').count()==1
    recent.get_by_role('button',name='2024-01-31 · 对方先发 · 匹配 1 条').click()
    chosen=out.locator('article').filter(has_text='当天首条匹配')
    chosen.get_by_text('2024-01-31 10:00:00',exact=False).wait_for()
    assert '普通' not in out.inner_text()
    cards.last.get_by_text('查看匹配日期 · 4 天').click()
    cards.last.get_by_role('button',name='2024-02-29 · 同秒无法判断 · 匹配 1 条').click()
    chosen.get_by_text('2024-02-29 10:00:00',exact=False).wait_for()
    run([row(i,time=f'2023-03-{i:02}T09:00:00',text='线索日期'+str(i)) for i in range(1,24)])
    out.get_by_text(title).click()
    cards.first.get_by_text('查看匹配日期 · 23 天').click()
    click('更早的匹配日期')
    click('2023-03-13 · 仅见对方 · 匹配 1 条')
    chosen.get_by_text('线索日期13',exact=True).wait_for()
    assert '第 2 / 3 页' in out.inner_text()
    click('返回日期列表')
    assert p.evaluate("document.activeElement.textContent.startsWith('2023-03-13')")
    assert cards.first.get_by_text('2023-03-04',exact=False).is_visible()
    assert p.evaluate("document.querySelector('#tool').scrollWidth<=document.querySelector('#tool').clientWidth")
    click('只核对全部文件数量')
    assert not cards.count() and not out.get_by_text(title).count()
    assert not errors,errors
    b.close()
