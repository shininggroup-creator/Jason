"""Compare lead-time options with evidence from actual synthetic purchase entries."""
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':375,'height':820})
    p.set_default_timeout(5000)
    errors=[]
    url='https://pilot.test/'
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
        p.locator('#toolBody').get_by_label(t,exact=True).fill(v)
    def make(title,scope='工作',unit='箱'):
        p.click('#newWork')
        p.fill('#subject',title)
        p.select_option('#scope',scope)
        p.select_option('#category','采购')
        p.fill('#party','陈舟')
        click('保存事项')
        p.wait_for_selector('#editWork',state='hidden')
        if scope!='工作':return
        p.locator('#list article').filter(has_text=title).get_by_text('分批验收').click()
        fill('计划总量','10')
        p.get_by_label('验收单位').select_option(unit)
        click('开始验收')
        fill('批次代号','批次甲')
        fill('本批合格','7')
        fill('本批拒收','1')
        fill('拒收原因','包装破损')
        click('记入批次')
        if unit=='件':click('作废批次')
        click('关闭')
    make('纸品采购')
    make('配件采购',unit='件')
    make('私人保留事项','个人')
    query('查人 陈舟')
    click('查看采购历史')
    p.get_by_text('核对采购依据').click()
    p.wait_for_selector('#toolBody:has-text("包装破损")')
    assert '私人保留事项' not in p.inner_text('#toolBody')
    click('关闭')
    query('供应商比价')
    fill('统一采购数量','100')
    p.get_by_label('采购单位').select_option('箱')
    fill('同一规格（可选）','蓝盒 M')
    fill('最长交期（天，可选）','5')
    fill('可比报价','陈舟 2.55 20 7\n乙 2.80 0 3')
    click('核对到货成本')
    out=p.locator('#supplierResult')
    text=out.inner_text()
    assert '交期内最低到货成本 AUD 280.00 · 比全部最低价多 AUD 5.00' in text
    assert '箱 · 有效批次 1 · 合格 7 · 拒收 1 · 待补 3 · 拒收待处理 1' in text
    assert '件 · 有效批次 0 · 合格 0 · 拒收 0 · 待补 10' in text
    assert '工作采购 2 项' in text and '履约情况未知' in text
    assert '核对采购 · 陈舟' not in text and '超出交期' in text
    fill('最长交期（天，可选）','0')
    assert not out.inner_text()
    click('核对到货成本')
    assert '没有报价符合交期' in out.inner_text()
    fill('可比报价','Blue Box | 1 | 0 | 1\nBLUE BOX | 2 | 0 | 2')
    click('核对到货成本')
    assert '唯一脱敏代号' in out.inner_text()
    fill('可比报价','陈舟 | 2.55 | 20 | 7\n乙 2.80 0 3')
    fill('最长交期（天，可选）','3')
    click('核对到货成本')
    click('核对采购 · 乙')
    assert p.input_value('#category')=='采购' and p.input_value('#party')=='乙'
    assert p.input_value('#stage')=='需核实'
    assert '蓝盒 M · 100 箱' in p.input_value('#workNote')
    assert 'AUD 280.00' in p.input_value('#workNote') and '陈舟' not in p.input_value('#workNote')
    click('保存事项')
    p.wait_for_selector('#list:has-text("尚未下单")')
    assert not errors,errors
    b.close()
print('PASS supplier delivery evidence, unit and privacy separation, voids, lead time, stale quote and handoff')
