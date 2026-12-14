"""Closed work to reusable case, privacy boundaries and revisions."""
from datetime import datetime
import secrets
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':375,'height':820},timezone_id='Australia/Brisbane')
    p.set_default_timeout(4500)
    errors=[]
    url='https://pilot.test/'
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('dialog',lambda d:d.accept())
    def day(n):
        p.clock.set_fixed_time(datetime.fromisoformat(f'2026-12-{n:02d}T11:00:00+10:00'))
    day(7)
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    def query(t):
        p.fill('section input',t)
        p.press('section input','Enter')
    def make(category,title,note,scope='工作',name=''):
        p.click('#newWork')
        p.fill('#subject',title)
        p.fill('#workNote',note)
        p.select_option('#category',category)
        p.fill('#party',name)
        p.select_option('#scope',scope)
        p.select_option("#stage","未成交")
        p.select_option("#lossReason","交期")
        click('保存事项')
        p.wait_for_selector('#editWork',state='hidden')
    def expand():
        p.get_by_text('核对内容与版本',exact=True).click()
        p.wait_for_selector('#libraryResults pre:visible')
    make('报价','家庭报价','私记','家庭')
    assert not p.get_by_text('提炼案例',exact=True).count()
    make('报价','特殊报价','不可复制','工作','小夏')
    assert not p.get_by_text('提炼案例',exact=True).count()
    make('报价','特殊规格','原始备注','工作','模拟工厂')
    click('提炼案例')
    assert p.get_by_label('实际结果').input_value()=='未成交 · 交期'
    click('存为案例')
    assert p.get_by_text('请补齐主题和四项复盘内容。').is_visible()
    for key,val in [('主题','交期冲突'),('遇到的问题','排期紧'),('采取的做法','拆单'),('下次怎么做','先确认可接受的批次')]:
        p.get_by_label(key,exact=True).fill(val)
    click('存为案例')
    result=p.locator('#libraryResults')
    expand()
    assert '先确认可接受的批次' in result.inner_text()
    assert '待核实' in result.inner_text()
    assert not any(t in result.inner_text() for t in ['模拟工厂','原始备注','特殊规格'])
    click('修订资料')
    p.fill('#workNote',p.input_value('#workNote')+'，核对最晚到货日')
    click('保存事项')
    click('查看复盘')
    assert '第 2 版' in result.inner_text()
    expand()
    p.get_by_label('核实有效至').fill('2026-12-31')
    click('确认本版已核实')
    result.get_by_text('已核实 · 有效至',exact=False).first.wait_for()
    p.click('#toolClose')
    assert not p.get_by_text('提炼案例',exact=True).count()
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    query('查案例 到货日')
    assert p.get_by_label('资料类型').input_value()=='案例'
    assert result.locator('article').count()==1
    expand()
    assert '未成交 · 交期' in result.inner_text()
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
    p.click('#toolClose')
    p.evaluate("profiles.set('模拟工厂',{group:'家人',note:''})")
    query('查案例 交期')
    assert result.locator('article').count()==0
    p.click('#toolClose')
    p.evaluate("profiles.delete('模拟工厂');workFilter='已结束';select(14)")
    p.locator('#list article').filter(has_text='特殊规格').get_by_text('更新',exact=True).click()
    p.select_option('#stage','进行中')
    click('保存事项')
    p.wait_for_selector("#editWork",state="hidden")
    query('查案例 拆单')
    assert result.locator('article').count()==0
    p.click('#toolClose')
    click('完成事项')
    p.wait_for_selector("#status:text('已结束')")
    query('查案例 批次')
    expand()
    assert '原事项已更新' in result.inner_text() and '待核实' in result.inner_text()
    p.get_by_label('核实有效至').fill('2026-12-31')
    click('确认本版已核实')
    result.get_by_text('已核实 · 有效至',exact=False).first.wait_for()
    assert not errors,errors
    b.close()
print('PASS case extraction, privacy, duplicate guard, revision, reload, reclassification and reopened source')
