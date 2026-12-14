"""Review local meeting proposal without external access."""
import json
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':812})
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
    def fill(t,v):
        p.get_by_label(t,exact=True).fill(v)
    data=[]
    def thread(name,*messages):
        for i,m in enumerate(messages):
            data.append(['2026-12-02 09:%02d'%i,name,'我' if m.startswith('>') else '对方',m.lstrip('>')])
    thread('甲','订单A 数量10箱，单价 AUD 2.20，含税','订单AB 数量99件','>订单A 数量88箱','订单A 数量12箱，明天发货','订单A 请付款 100元')
    thread('乙','订单A 数量66箱')
    thread('丙','订单A 需要10箱','请勿联系')
    p.locator('footer input').set_input_files(dict(name='sample.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("3 位联系人")')
    p.evaluate("profiles.set('乙',{group:'家人',note:''});render()")
    query('邮件核对 甲')
    fill('邮件日期','2026-12-03')
    out=p.locator('#mailResult')
    def check(s):
        fill('脱敏邮件片段',s)
        click('核对同单记录')
        return out.inner_text()
    mail='订单A 会议 2036-06-18 14:00-14:30'
    label='预填待核实会议'
    for msg in [mail+' UTC',mail+' 已取消',mail+' 或 15:00',mail.replace('14:30','13:00'),mail.replace('14:30','14:62'),mail.replace('2036','2020'),mail.replace('06-18','02-30')]:
        assert label not in check(msg)
    assert label in check(mail),out.inner_text()
    p.evaluate("""workItems.push({id:'hidden',scope:'家庭',owner:'我',subject:'私密安排',party:'乙',project:'',stage:'待处理',startAt:'2036-06-18T14:29'})""")
    click(label)
    assert '时段冲突' in out.inner_text() and '私密安排' not in out.inner_text()
    p.evaluate("workItems[0].startAt='2036-06-18T14:30'")
    assert label in check(mail)
    click(label)
    for k,v in dict(startAt='2036-06-18T14:00',endAt='2036-06-18T14:30',category='会议',party='甲',project='A',stage='需核实').items():
        assert p.input_value('#'+k)==v,k
    assert mail not in p.input_value('#workNote')
    p.evaluate("workItems=[]")
    click('保存事项')
    p.wait_for_selector('#editWork',state='hidden')
    query('邮件核对 甲')
    fill('邮件日期','2026-12-03')
    assert '已有同单会议' in check(mail) and label not in out.inner_text()
    assert p.evaluate('workItems.length===1') and not errors,errors
    print('PASS meeting draft, stale conflict, adjacency, duplicate and ambiguity')
    b.close()
