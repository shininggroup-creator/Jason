"""Reconcile fictional work references with active and voided bills."""
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':375,'height':820},timezone_id='Australia/Brisbane')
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
    p.click('#newWork')
    p.fill('#subject','应收检查')
    p.fill('#party','甲')
    p.fill('#project','Box-A')
    p.select_option('#category','应收核对')
    click('保存事项')
    p.wait_for_selector('#editWork',state='hidden')
    p.evaluate("""()=>{
     const w=workItems.at(-1);
     function task(project,options={}){
       workItems.push({...w,id:newId(),project,subject:'核对'+project,...options});
     }
     task('box-a');
     task('B');task('C');task('D',{stage:'已完成'});task('E',{stage:'已完成'});
     task('F');task('G',{party:''});task('H',{stage:'暂停'});
     task('I',{scope:'个人'});task('J',{party:'小夏'});task('K',{stage:'未成交'});
     task('L',{subject:'验证码'});task('M',{owner:'小夏'});
     task('N',{category:'应付核对'});task('O',{category:'采购'});
     const common={party:'甲',kind:'应收',amount:1000,due:'2025-01-01',unit:'AUD',parts:[],voided:false};
     bills=[{...common,code:'B',kind:'应付'},{...common,code:'C',voided:true},
      {...common,code:'D'},{...common,code:'E',parts:[{amount:1000,date:'2025-01-01',ref:'首笔',voided:false}]},
      {...common,code:'f'},{...common,party:'甲方',code:'Box-A'}];
     render()
    }""")
    query('早报')
    click('财务遗漏待核 6 组')
    out=p.locator('#gapList')
    assert out.locator('article').count()==6,out.inner_text()
    assert '未见单据 · 2 项' in out.inner_text()
    assert '验证码' not in out.text_content()
    before=p.evaluate('JSON.stringify(bills)')
    def select(reason):
        p.get_by_label('遗漏类型').select_option(reason)
    select('仅见反向单据')
    click('查看应付单据')
    assert '甲 · B · 应付' in p.inner_text('#billList')
    click('检查财务遗漏')
    select('仅见作废单据')
    click('检查作废记录')
    assert '已作废' in p.inner_text('#billList')
    click('检查财务遗漏')
    select('事项已结仍有余额')
    assert '应收 · 甲 · D' in out.inner_text()
    select('代号待补')
    assert '缺往来代号' in out.inner_text()
    select('未见单据')
    fill('查往来代号或订单','box-a')
    click('核实后补录')
    assert p.get_by_label('单据代号',exact=True).input_value()=='Box-A'
    assert '甲方' not in p.inner_text('#billList')
    for name in ['单据总额','单据币种','到期日']:
        assert not p.get_by_label(name,exact=True).input_value()
    click('登记单据')
    assert '核实币种' in p.inner_text('#billNotice')
    assert p.evaluate('JSON.stringify(bills)')==before
    p.get_by_label('单据币种').select_option('USD')
    fill('单据总额','15.05')
    fill('到期日','2027-01-01')
    click('登记单据')
    click('检查财务遗漏')
    assert out.locator('article').count()==5
    assert 'Box-A' not in out.inner_text()
    select('未见单据')
    click('核实后补录')
    assert p.get_by_label('收付方向').input_value()=='应付'
    assert not errors,errors
    b.close()
    print('PASS missing bills, direction, active balance, voids, privacy, grouping, reviewed input')
