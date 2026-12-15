"""Screen explicit matching order changes for manual callbacks."""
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
    def clock(t):
        p.clock.set_fixed_time(datetime.fromisoformat('2027-01-08T'+t+':00+10:00'))
    def query(q):
        p.fill('section input',q)
        p.press('section input','Enter')
    data=[['2027-01-08 09:00',n,'对方','早上好'] for n in '甲乙']
    p.locator('footer input').set_input_files(dict(name='test.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("2 位联系人")')
    p.evaluate("for(const name of contacts.keys())profiles.set(name,{group:'客户',note:''})")
    def make(name,subject,order,scope='工作',stage='待处理'):
        p.click('#newWork')
        p.fill('#subject',subject)
        p.fill('#party',name)
        p.fill('#project',order)
        p.select_option('#scope',scope)
        p.select_option('#stage',stage)
        p.select_option('#category','客户回访')
        click('保存事项')
        p.wait_for_selector('#editWork',state='hidden')
    clock('09:10')
    make('甲','首批','a1')
    make('甲','同前缀','A10')
    make('乙','同单号','A1')
    make('甲','无编号','')
    make('甲','私事','A1','家庭')
    make('甲','完结','A1',stage='已完成')
    make('甲','搁置','A1',stage='暂停')
    clock('09:15')
    make('甲','第二批','A1')
    clock('09:20')
    before=p.evaluate("JSON.stringify(workItems)")
    p.click('#paste')
    p.fill('#conversation','\n'.join('2027-01-08 09:%02d 甲：订单 A1 '%i+t for i,t in [
        (9,'改期旧消息'),(10,'改价'),(11,'能否改期？'),(12,'数量调整'),(13,'请重新报价'),
        (14,'取消'),(15,'恢复'),(16,'和订单 A2 取消'),(17,'付款后改期'),(18,'交期推迟'),(22,'未来撤单')]))
    p.click('#previewText')
    p.click('#acceptText')
    p.wait_for_selector('#intake',state='hidden')
    query('事项')
    p.get_by_label('事项状态').select_option('回访有变化')
    assert p.locator('#list article').count()==2,p.inner_text('#list')
    click('回访前核对 7 条 · a1')
    click('更多同单来信')
    text=p.inner_text('#toolBody')
    assert all(t in text for t in ['同分钟顺序未定','疑问、否定或条件待辨','恢复','交期推迟'])
    assert not any(t in text for t in ['A2','付款后','未来撤单','改期旧消息'])
    assert p.evaluate('document.querySelector("#tool").scrollWidth<=document.querySelector("#tool").clientWidth')
    click('关闭')
    query('回访分级')
    click('回访前核对 2 条 · A1')
    assert '同分钟顺序未定' in p.inner_text('#toolBody')
    click('编辑原回访')
    assert p.input_value('#subject')=='第二批'
    p.click('#cancelWork')
    assert p.evaluate("JSON.stringify(workItems)")==before
    p.evaluate("profiles.set('甲',{group:'客户',note:'',muted:true})")
    query('事项')
    assert '回访前核对' not in p.inner_text('#list')
    assert not errors,errors
    print('PASS callback creation boundary, same minute, recovery, separate orders, privacy and original edit')
    b.close()
