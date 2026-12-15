"""Prepare a meeting with an exact order and transfer an action to another owner."""
import json
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=shutil.which('chromium'))
    page=browser.new_page(viewport={'width':375,'height':812})
    page.set_default_timeout(4000)
    errors=[]
    url='https://pilot.test/'
    page.route(url,lambda route:route.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('request',lambda req:errors.append(req.url) if req.url!=url else None)
    page.on('dialog',lambda dialog:dialog.accept())
    def click(text):
        page.get_by_role('button',name=text,exact=True).click()
    def save():
        click('保存事项')
        page.wait_for_selector('#editWork',state='hidden')
    page.goto(url)
    page.wait_for_selector('#status:not(:empty)')
    data=[['2026-12-01 09:00','甲','对方','订单A 报价含运费吗？'],
          ['2026-12-01 09:01','甲','对方','订单AB 另一个规格'],
          ['2026-12-01 09:02','乙','对方','订单A 无关客户'],
          ['2026-12-01 09:03','甲','对方','订单A 明天下午3点开会吗？']]
    page.locator('footer input').set_input_files(dict(name='orders.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    page.fill('section input','查人 甲')
    page.press('section input','Enter')
    click('核对约会 2026-12-02 15:00')
    page.fill('#subject','议价会')
    save()
    click('会前资料与会后任务')
    content=page.inner_text('#toolBody')
    assert '含运费' in content and '另一个规格' not in content and '无关客户' not in content
    click('记录会后任务')
    assert page.input_value('#project')=='A' and page.input_value('#party')=='甲'
    page.fill('#subject','更新物流报价')
    page.fill('#owner','小组乙')
    save()
    page.click('#storage summary')
    page.click('#save')
    page.wait_for_selector('#source:text("自动保存")')
    page.reload()
    page.wait_for_selector('#source:text("自动保存")')
    page.fill('section input','事项')
    page.press('section input','Enter')
    click('来源会议 · 议价会')
    assert '更新物流报价 · 小组乙' in page.inner_text('#toolBody')
    click('关闭')
    page.locator('article').filter(has_text='更新物流报价').get_by_text('完成事项').click()
    page.wait_for_selector('article:has-text("更新物流报价")',state='detached')
    click('会前资料与会后任务')
    assert '更新物流报价 · 小组乙 · 已完成' in page.inner_text('#toolBody')
    assert not errors,errors
    print('PASS: meeting order isolation, owner handoff, reload, linked completion')
