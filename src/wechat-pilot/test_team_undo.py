"""Restore the last handoff without erasing history or overwriting later edits."""
import json
from datetime import datetime
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_context(viewport={'width':320,'height':860},timezone_id='Australia/Brisbane').new_page()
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
    def make(name,owner='甲组',scope='工作',stage='待处理',start=''):
        p.click('#newWork')
        p.fill('#subject',name)
        p.fill('#owner',owner)
        p.select_option('#scope',scope)
        p.select_option('#stage',stage)
        p.select_option('#category','团队任务')
        p.fill('#project','项目甲')
        p.fill('#workNote','原备注')
        if start:p.fill('#startAt',start)
        click('保存事项')
        p.wait_for_selector('#editWork',state='hidden')
    make('安排取样',start='2027-01-07T11:00')
    make('家庭日程','乙组','家庭',start='2027-01-07T11:00')
    make('其他项目','丙组')
    make('已结项',stage='已完成')
    make('私人安排','小夏')
    make('暂停跟进',stage='暂停')
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    query('团队交接')
    out=p.locator('#teamList')
    def label(t):return p.get_by_label(t,exact=True)
    assert out.locator('article').count()==3,out.inner_text()
    assert '已到期 1 项' in out.inner_text()
    for s in ['家庭日程','已结项','私人安排','原备注']:
        assert s not in out.text_content()
    label('按负责人查看').select_option('甲组')
    assert out.locator('article').count()==2
    label('交接状态').select_option('已到期')
    click('记录反馈')
    label('反馈摘要').fill('已备样')
    label('下一步').fill('请检查包装')
    label('接手人代号').fill('小夏')
    click('保存反馈与交接')
    assert '工作代号' in out.inner_text()
    label('接手人代号').fill('乙组')
    click('保存反馈与交接')
    assert '已有安排' in out.inner_text() and '家庭日程' not in out.inner_text()
    label('接手人代号').fill('丙组')
    label('更新进度').select_option('需核实')
    click('保存反馈与交接')
    p.wait_for_selector('#toolBody:has-text("未发送消息")')
    def task():
        return p.evaluate("workItems.find(w=>w.subject==='安排取样')")
    updated=task()
    assert updated['log'][-1]['handoff']['from']=='甲组'
    assert out.locator('article').count()==0
    assert p.get_by_role('button',name='立即撤销').is_visible()
    click('关闭')
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    query('团队交接')
    assert p.get_by_role('button',name='撤销本次交接').count()==1
    p.evaluate("""()=>{
      const w=workItems.find(w=>w.subject==='安排取样');
      workItems.push({...w,id:newId(),log:[],scope:'家庭',owner:'甲组',subject:'临时私事'});
    }""")
    click('撤销本次交接')
    assert '原负责人在该时段已有安排' in p.inner_text('#toolBody')
    assert '临时私事' not in p.inner_text('#toolBody')
    assert task()==updated
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    query('团队交接')
    click('撤销本次交接')
    p.wait_for_selector('#toolBody:has-text("已撤销上次记录")')
    restored=task()
    assert restored['owner']=='甲组' and restored['stage']=='待处理'
    assert restored['log'][:-1]==updated['log']
    for k in ('workNote','startAt','party','project','id'):
        assert updated[k]==restored[k]
    assert not p.get_by_role('button',name='撤销本次交接').count()
    assert '请检查包装' not in out.inner_text()
    label('交接状态').select_option('已到期')
    def submit():
        click('记录反馈')
        label('反馈摘要').fill('重新核实')
        label('下一步').fill('等待确认')
        click('保存反馈与交接')
        p.wait_for_selector('#toolBody:has-text("未发送消息")')
    submit()
    click('立即撤销')
    p.wait_for_selector('#toolBody:has-text("已撤销上次记录")')
    assert len(task()['log'])==len(restored['log'])+2
    submit()
    click('查看事项')
    p.fill('#workNote','交接后的补充')
    click('保存事项')
    p.wait_for_selector('#editWork',state='hidden')
    query('团队交接')
    assert not p.get_by_role('button',name='撤销本次交接').count()
    assert task()['workNote']=='交接后的补充'
    assert p.evaluate("""w=>{
      const e=w.log.at(-1);
      e.handoff.before='已完成';
      return !checkWork(w,rows.length)
    }""",updated)
    click('关闭')
    query('团队交接')
    label('交接状态').select_option('已到期')
    submit()
    sibling=p.context.new_page()
    sibling.set_default_timeout(4500)
    sibling.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    sibling.on('dialog',lambda d:d.accept())
    sibling.goto(url)
    sibling.wait_for_selector('#source:text("自动保存")')
    sibling.fill('section input','团队交接')
    sibling.press('section input','Enter')
    sibling.get_by_label('查项目或任务').fill('安排取样')
    sibling.get_by_role('button',name='查看事项',exact=True).click()
    sibling.fill('#workNote','其他窗口保留')
    sibling.get_by_role('button',name='保存事项',exact=True).click()
    sibling.wait_for_selector('#editWork',state='hidden')
    click('立即撤销')
    p.wait_for_selector('#toolBody:has-text("未能撤销")')
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    assert task()['workNote']=='其他窗口保留'
    assert not errors,errors
    b.close()
    print('PASS team undo, filtered owner, reload, conflicts, history, later edits and bad state')
