"""Explain omitted replies and review ambiguous work without private results."""
import json
from datetime import datetime
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':860},timezone_id='Australia/Brisbane')
    p.set_default_timeout(3500)
    url='https://pilot.test/'
    errors=[]
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('dialog',lambda d:d.accept())
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(title):
        p.get_by_role('button',name=title,exact=True).click()
    p.clock.set_fixed_time(datetime.fromisoformat('2027-01-08T12:00:00+10:00'))
    def query(q):
        p.fill('section input',q)
        p.press('section input','Enter')
    data=[['2027-01-01 10:00','店'+str(i),'对方','订单 A1 和订单 A2 都发货了吗？'] for i in range(13)]
    data.extend([
        ['2027-01-01 11:00','售后甲','对方','订单 B1 发错了，怎么处理？'],
        ['2027-01-01 12:00','售后甲','对方','订单 B1 已解决'],
        ['2027-01-01 13:00','取消乙','对方','订单 C1 可以发货吗？'],
        ['2027-01-01 13:10','取消乙','对方','不用回复'],
        ['2027-01-01 14:00','私人例','对方','能否寄样？'],
        ['2027-01-01 15:00','停联例','对方','订单 A1 和订单 A2 多少钱？'],
        ['2027-01-01 16:00','隐藏例','对方','订单 A1 和订单 A2 可以转账吗？'],
        ['2027-01-09 10:00','日期例','对方','今天有空吗？'],
        ['2027-01-08 10:00','普通例','对方','能否寄样？']
    ])
    p.evaluate("""d=>{initialize(d,false);profiles.set('私人例',{group:'家人'});profiles.set('停联例',{muted:true})}""",data)
    query('我先回复谁')
    p.locator('.priorityWhy summary').click()
    why=p.inner_text('.priorityWhy')
    assert '19 条未推荐' in why and '私人分类或敏感代号 · 1 条' in why and '暂停联系或拒联 · 1 条' in why and '账务或敏感信息 · 1 条' in why,why
    assert not any(x in p.inner_text('#profile') for x in ['私人例','停联例','隐藏例'])
    click('多笔订单或多种规格 · 13 条')
    assert p.locator('#toolBody .tableWindow').count()==12
    click('继续查看未推荐项')
    assert p.locator('#toolBody .tableWindow').count()==13
    assert '转账' not in p.inner_text('#toolBody')
    click('关闭')
    for label,word in [('后续有解决表述','已解决'),('后续有取消或停止线索','不用回复'),('晚于本机时间','日期例')]:
        click(label+' · 1 条')
        assert word in p.inner_text('#toolBody')
        assert p.evaluate('tool.scrollWidth<=tool.clientWidth')
        click('关闭')
    assert p.evaluate('visible.length===1 && !rows.some(r=>r.done)')
    assert not errors,errors
    b.close()
