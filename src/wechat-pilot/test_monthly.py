"""Monthly reconciliation by currency with explicit inclusion and historical cutoff."""
from datetime import datetime
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':820},timezone_id='Australia/Brisbane')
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
    p.clock.set_fixed_time(datetime.fromisoformat('2027-01-20T12:00:00+10:00'))
    query('应收')
    for title,value in [('往来代号','示例甲'),('单据代号','Red-A'),('单据总额','100.10'),('到期日','2026-12-28')]:
        fill(title,value)
    click('登记单据')
    for ref,date,value in [('期前','2026-12-30','10.00'),('首期','2027-01-01','0.10'),('截止日','2027-01-10','40.00'),('期后','2027-01-11','50.00')]:
        p.click('#billList summary')
        fill('本次核对代号',ref)
        fill('核对日期',date)
        fill('本次金额',value)
        click('确认已核对')
    assert p.evaluate("monthlyLedger('2027-01-01','2027-01-10').length===0")
    p.click('#billList summary')
    click('纳入经营月报')
    click('关闭')
    assert p.evaluate("""()=>{
      const b=bills[0];
      bills.push({...b,party:'小夏',code:'Private',parts:[]},
        {...b,code:'Voided',parts:[],voided:true},
        {...b,code:'Future',parts:[],due:'2027-01-12'},
        {...b,code:'Due',kind:'应付',parts:[],due:'2027-01-10'},
        {...b,code:'Red-AA',unit:'USD',kind:'应付',amount:350,parts:[
         {date:'2027-01-03',amount:300,ref:'退回',voided:true},
         {date:'2027-01-03',amount:200,ref:'核对代号甲',voided:false}]});
      return validBills(bills)&&!validBills([{...b,inReport:'true'}])
    }""")
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    def report(day):
        query('月报')
        p.fill('#day',day)
        p.dispatch_event('#day','change')
        p.locator('#monthlyLedger > summary').click()
    report('2027-01-10')
    panel=p.locator('#monthlyLedger')
    text=panel.inner_text()
    for line in ['AUD · 2 张','本月已核收 40.10 · 已核付 0.00','逾期未核收 50.00','到期待付 100.10','USD · 1 张','收付差额 -2.00','逾期未核付 1.50']:
        assert line in text,(line,text)
    with p.expect_download() as dl:click('仅导出收付汇总')
    data=dl.value.path().read_text()
    assert '40.10' in data and '-2.00' in data
    assert not any(x in data for x in ['示例甲','Red-A','小夏','Private','核对代号甲','退回'])
    with p.expect_download() as dl:click('导出摘要')
    assert '40.10' not in dl.value.path().read_text()
    panel.get_by_text('逐单核对 AUD').click()
    panel.get_by_text('核对当前单据').first.wait_for()
    assert '本月核对 2 笔' in panel.inner_text()
    assert not any(x in panel.inner_text() for x in ['Private','Voided','Future','小夏'])
    assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
    panel.get_by_text('核对当前单据').first.click()
    assert p.locator('#billList summary').count()==1
    assert '已核清' in p.inner_text('#billList')
    click('当前单据 · 返回全部')
    assert p.locator('#billList summary').count()==5
    click('关闭')
    report('2027-01-11')
    assert '本月已核收 90.10' in panel.inner_text() and '逾期未核付 100.10' in panel.inner_text()
    report('2027-02-01')
    assert '晚于今天' in panel.inner_text() and not panel.locator('article').count()
    query('周报')
    assert not panel.count()
    query('本月收付')
    assert p.input_value('#day')=='2027-01-20' and panel.evaluate('el=>el.open')
    assert '本月已核收 90.10' in panel.inner_text()
    assert not errors,errors
    b.close()
print('PASS monthly opt-in, earlier partial balance, cutoff, currencies, private exclusion, reversal, drill-down and export')
