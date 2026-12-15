"""Separate overdue work from contact inactivity and protect non-work data."""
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
    names='甲乙丙丁戊己庚辛壬癸'
    data=[['2026-12-01 10:00',name,'对方','样本'] for name in names]
    data.extend([['2027-01-07 08:30','乙','我','更新'],['2026-12-31 09:00','丙','我','更新']])
    p.locator('footer input').set_input_files(dict(name='test.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("10 位联系人")')
    p.evaluate("""()=>{
      for(const name of contacts.keys())profiles.set(name,{note:'',group:name==='辛'?'朋友':'客户',
       muted:name==='壬',interval:['丙','戊','己'].includes(name)?7:name==='庚'?60:0});
    }""")
    def query(q):
        p.fill('section input',q)
        p.press('section input','Enter')
    def make(name,time='',stage='待处理',scope='工作'):
        p.click('#newWork')
        p.fill('#subject','回访安排'+name+scope)
        p.fill('#party',name)
        p.select_option('#scope',scope)
        p.select_option('#stage',stage)
        p.select_option('#category','客户回访')
        if time:p.fill('#startAt',time)
        click('保存事项')
        p.wait_for_selector('#editWork',state='hidden')
    make('乙','2026-12-29T09:00')
    make('甲','2027-01-08T11:00')
    make('丁')
    make('戊','2027-01-09T13:00')
    make('己','2026-12-02T11:00','暂停')
    make('癸','2026-12-01T14:00','待处理','家庭')
    make('癸','2026-12-02T10:00','已完成')
    query('近期问候')
    assert '待核实回访 1' in p.inner_text('#toolBody')
    click('查看已有客户回访')
    assert p.locator('#list article').count()==7
    query('长期遗漏')
    cards=p.locator('#list article')
    assert cards.count()==7,p.inner_text('#list')
    assert '逾期 10 天' in cards.nth(0).inner_text()
    assert '今天到期' in cards.nth(1).inner_text()
    assert '待定时间' in cards.nth(2).inner_text()
    assert '间隔已到' in cards.nth(3).inner_text()
    assert '久未往来' in cards.nth(4).inner_text()
    assert '已排期' in cards.nth(5).inner_text() and '已暂停' in cards.nth(6).inner_text()
    assert '家庭' not in p.locator('#list').text_content()
    assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
    p.get_by_label('回访分级',exact=True).select_option('0')
    p.get_by_label('回访对象').fill('乙')
    assert cards.count()==1
    cards.locator('summary').click()
    cards.get_by_text('回访安排乙工作',exact=False).click()
    assert p.input_value('#party')=='乙'
    p.click('#cancelWork')
    query('回访')
    cards.filter(has_text='丙').get_by_text('登记联系').click()
    contact=p.get_by_label('最近实际联系日期（选填）')
    contact.fill('2027-01-09')
    click('保存联系偏好')
    assert '不能晚于今天' in p.inner_text('#toolBody')
    contact.fill('2027-01-08')
    click('保存联系偏好')
    p.wait_for_selector('#tool',state='hidden')
    assert cards.count()==6 and '丙' not in p.inner_text('#list')
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    query('回访 30')
    assert '庚' in p.inner_text('#list') and '乙' not in p.inner_text('#list')
    query('回访分级')
    assert cards.count()==6 and '丙' not in p.inner_text('#list')
    assert p.evaluate("profile('丙').contactDay==='2027-01-08' && !validCare({contactDay:'2027-02-29'})")
    assert not errors,errors
    b.close()
print('PASS callback tiers, time boundaries, explicit days, private work, manual contact date, scheduling and reload')
