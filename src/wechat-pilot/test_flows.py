"""Reusable local workflows, safe batch creation and stale window."""
import secrets
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    errors=[]
    def page():
        p=b.new_context(viewport={'width':320,'height':860},timezone_id="Australia/Brisbane").new_page()
        p.route('https://pilot.test/',lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
        p.set_default_timeout(3500)
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.on('request',lambda r:errors.append(r.url) if r.url!='https://pilot.test/' else None)
        p.on('dialog',lambda d:d.accept())
        p.goto('https://pilot.test/')
        p.wait_for_selector('#status:not(:empty)')
        return p
    p=page()
    def query(q):
        p.fill("section input",q)
        p.press("section input","Enter")
    def close():
        assert p.evaluate('document.querySelector("#tool").scrollWidth<=document.querySelector("#tool").clientWidth')
        p.click('#toolClose')
        p.wait_for_selector('#toolBody:empty',state='attached')
    def button(s):
        return p.get_by_role('button',name=s,exact=True)
    def field(s):
        return p.get_by_label(s,exact=True)
    def order(code,day='2096-02-28'):
        field('订单或项目代号').fill(code)
        field('第 0 天').fill(day)
    save=button('确认建立事项')
    preview=p.locator('#flowPlan')
    query('办事流程')
    assert save.is_disabled()
    order('项目甲')
    assert '2096-03-01 10:00' in preview.inner_text()
    field('联系人代号（选填）').fill('小夏')
    assert save.is_disabled()
    field('联系人代号（选填）').fill('工厂甲')
    p.get_by_text('调整步骤或保存为常用流程').click()
    field('第几天（0 至 365）').nth(1).fill('0')
    field('开始时间').nth(1).fill('09:20')
    assert '冲突' in preview.inner_text() and save.is_disabled()
    field('开始时间').nth(1).fill('09:30')
    button('本次不用这步').last.click()
    field('常用流程名').fill('工厂甲回访')
    button('保存流程模板').click()
    assert p.get_by_text('请从模板名和步骤中去掉本次订单或联系人代号。').is_visible()
    field('常用流程名').fill('样品回访')
    button('保存流程模板').click()
    p.get_by_text('已保存，下次输入“流程 样品回访”。').wait_for()
    assert p.evaluate('document.querySelector("#tool").scrollWidth<=document.querySelector("#tool").clientWidth')
    close()
    p.reload()
    p.wait_for_selector('#status:not(:empty)')
    p.fill('section input','样品回访')
    p.get_by_role('option',name='流程 样品回访',exact=True).click()
    assert field('订单或项目代号').input_value()==field('联系人代号（选填）').input_value()==''
    assert field('流程模板').input_value()=='样品回访'
    order('项目甲')
    assert '将建立 2 项' in preview.inner_text()
    save.click()
    assert p.locator('#list article').count()==2
    query('流程 样品回访')
    order('项目甲','2097-12-31')
    assert '没有新步骤' in preview.inner_text() and save.is_disabled()
    order('项目乙')
    assert '时间冲突' in preview.inner_text() and save.is_disabled()
    close()
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    q=p.context.new_page()
    q.route('https://pilot.test/',lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    q.goto('https://pilot.test/')
    q.wait_for_selector('#source:text("自动保存")')
    query('流程 交货验收')
    order('项目乙','2097-12-31')
    assert '2098-01-01' in preview.inner_text()
    save.click()
    p.wait_for_selector('#status:text("已建立 3 项")')
    q.fill('section input','流程 售后处理')
    q.press('section input','Enter')
    q.get_by_label('订单或项目代号').fill('项目丙')
    q.get_by_label('第 0 天').fill('2098-03-01')
    q.get_by_text('确认建立事项',exact=True).click()
    q.wait_for_selector('#flowPlan:text("其他窗口")',timeout=4000)
    assert q.evaluate('workItems.length')==2
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    assert p.evaluate('workItems.length')==5
    query('流程 不存在')
    assert save.is_disabled() and '没有该模板' in preview.inner_text()
    assert not errors,errors
    b.close()
print('PASS flow templates, repeat protection, private scope, schedule overlap, leap year, stale window and batch reload')
