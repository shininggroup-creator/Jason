"""Check same-order evidence and safe follow-up in a single group."""
import secrets
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    errors=[]
    def page():
        p=b.new_page(viewport={'width':320,'height':860},timezone_id="Australia/Brisbane")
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
    def click(name):
        p.get_by_role('button',name=name,exact=True).click()
    query('整理群聊')
    src=p.locator('#toolBody textarea')
    messages=['甲：我负责寄样 订单 ab-7','甲：订单 AB-70 决定周六发货','乙：订单 AB-7 改到周日','丙：订单 AB-7/AB-70 取消','丙：订单 AB-7 和订单 AB-70 取消','丁：订单 AB-7 已签收','丁：订单 AB-7 取消吗','甲：项目 AB-7 作废','乙：订单 AB-7 已完成吗？']
    src.fill('\n'.join(messages))
    click('整理线索')
    click('有后续 2')
    cards=p.locator('#toolBody article')
    assert cards.count()==2 and '第 6 行' in cards.last.inner_text()
    assert 'AB-70' not in cards.last.inner_text()
    cards.last.get_by_text('核对同单 AB-7 · 5 条').click()
    assert cards.count()==5
    text=cards.all_inner_texts()
    assert all('AB-70' not in t and '项目' not in t for t in text)
    assert '已完成吗' in text[0] and '有后续' not in text[0]
    click('返回原列表')
    assert cards.count()==2
    cards.last.get_by_text('创建核对任务').click()
    assert p.input_value('#owner')=='待核实' and p.input_value('#project')=='AB-7'
    assert '核对订单' in p.input_value('#subject') and p.input_value('#startAt')==''
    note=p.input_value('#workNote')
    assert messages[0] in note and messages[5] in note and 'AB-70' not in note
    click('保存事项')
    p.wait_for_selector('#editWork',state='hidden')
    assert p.evaluate("workItems.some(w=>w.project==='AB-7'&&w.stage==='待处理'&&w.owner==='待核实')")
    query('整理群聊')
    src.fill('甲：订单 C9 请安排交货\n乙：订单 C9 是否取消\n丙：订单 C9 和 D9 暂停\n乙：订单 C90 已完成')
    click('整理线索')
    assert '有后续' not in p.inner_text('#toolBody')
    src.fill('甲：订单 C9 请安排交货\n'+'\n'.join(['乙：订单 C9 请安排包装']*15)+'\n丙：订单 C9 改为周五')
    click('整理线索')
    click('有后续 16')
    click('下一页')
    cards.last.get_by_text('核对同单 C9 · 17 条').click()
    click('下一页')
    assert '请安排交货' in cards.last.inner_text()
    click('返回原列表')
    assert '第 13–16 条' in p.inner_text('#toolBody')
    src.fill('甲：订单 Q1 周三发货\n乙：订单 Q1 周五发货')
    click('整理线索')
    click('有后续 1')
    assert '周三发货' in cards.first.inner_text() and '周五发货' in cards.first.inner_text()
    close()
    assert not errors,errors
    print('PASS group order review, cancellation questions, mixed IDs, evidence, task save, page return')
    b.close()
