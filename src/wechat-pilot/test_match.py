"""Match a scoped need to suppliers and compare actual offers."""
import json
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':820})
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
    data=[['2026-12-03 08:00','客户甲','对方','订单A 规格：蓝盒，数量 20箱']]
    notes={'陈舟':'深圳','工厂乙':'深圳 蓝盒 加厚','工厂丙':'广州 加厚蓝盒','同城厂':'深圳 纸杯','停产厂':'深圳 不再供应蓝盒','勿联厂':'深圳 蓝盒','测试友':'深圳 蓝盒'}
    for name in notes:
        data.append(['2026-12-03 08:00',name,'对方','收到'])
    p.locator('footer input').set_input_files(dict(name='test.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("8 位联系人")')
    p.evaluate("""obj=>{for(const [name,note] of Object.entries(obj))profiles.set(name,{group:name==='测试友'?'朋友':'供应商',note,muted:name==='勿联厂'});
        profiles.set('客户甲',{group:'客户',note:'深圳'});render()}""",notes)
    make('蓝盒采购')
    make('蓝盒私人保留事项','个人')
    query('查需求 客户甲')
    click('按需求找供应商')
    out=p.locator('#resourceList')
    assert '3 位匹配' in out.inner_text() and '拒收待处理 1 项' in out.inner_text(),out.inner_text()
    assert '陈舟' in out.locator('article').last.inner_text()
    for name in ['同城厂','停产厂','勿联厂','测试友','私人保留事项']:
        assert name not in out.text_content()
    p.get_by_label('工厂乙',exact=True).check()
    fill('地区（可选）','深圳')
    assert '2 位匹配' in out.inner_text() and '工厂丙' not in out.inner_text()
    assert not out.locator('input:checked').count()
    p.get_by_label('工厂乙',exact=True).check()
    p.get_by_label('陈舟',exact=True).check()
    click('带入比价 · 已选 2 家')
    assert p.get_by_label('统一采购数量').input_value()=='20'
    assert p.get_by_label('采购单位').input_value()=='箱'
    assert p.get_by_label('同一规格（可选）').input_value()=='蓝盒'
    assert p.get_by_label('可比报价').input_value().startswith('工厂乙 |  |  | ')
    fill('可比报价','工厂乙 | 2.50 | 10 | 3\n陈舟 | 3 | 15 | 5')
    click('核对到货成本')
    assert 'AUD 60.00' in p.inner_text('#supplierResult')
    click('核对采购 · 工厂乙')
    assert p.input_value('#party')=='工厂乙' and p.input_value('#stage')=='需核实'
    assert '客户甲' not in p.input_value('#workNote')
    p.click('#cancelWork')
    query('找供应商 蓝盒 加厚')
    assert '2 位匹配' in out.inner_text() and '陈舟' not in out.inner_text()
    assert not errors,errors
    b.close()
