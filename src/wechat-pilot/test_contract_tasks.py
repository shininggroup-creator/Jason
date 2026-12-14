"""Atomic shipment handoff to local acceptance tasks."""
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':375,'height':812})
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
    def fill(t,v):
        p.get_by_label(t,exact=True).fill(v)
    def open_quote(q):
        p.fill('section input',q)
        p.press('section input','Enter')
        fill('客户代号','样本甲')
        fill('产品规格','包装盒')
        fill('数量','3')
        fill('单价','0.10')
        fill('有效至','2099-01-01')
    def plan():
        open_quote('拟报价单')
        fill('商机单号（选填）','sale-a')
        fill('更多商品（选填）','贴纸（每箱） | 2 | 1.25')
        click('计算并预览')
        click('转为合同初稿')
        p.locator('#termsEditor summary').first.click()
        click('按报价建立交货计划')
        fill('商品 1 第 1 批数量','1')
        click('商品 1 增加一批')
        for batch in ['商品 1 第 1 批','商品 1 第 2 批','商品 2 第 1 批']:
            fill(batch+'交货日','2099-01-15')
            fill(batch+'地点代号','仓库甲')
        click('核对合同初稿')
        p.get_by_text('建立交货跟进 · 3 批',exact=True).click()
    plan()
    save='确认建立交货跟进'
    def check(msg):
        click(save)
        assert msg in p.inner_text('#termsEditor'),p.inner_text('#termsEditor')
        assert p.evaluate('!workItems.length')
    check('核对商品 1')
    p.get_by_label('商品 1 验收单位').select_option('件')
    unit=p.get_by_label('商品 2 验收单位')
    assert unit.input_value()=='箱'
    unit.select_option('件')
    check('核对商品 2')
    unit.select_option('箱')
    fill('商品 2 第 1 批 检查时间','09:15')
    check('时间冲突')
    fill('商品 2 第 1 批 检查时间','10:00')
    assert p.evaluate("document.querySelector('#tool').scrollWidth<=document.querySelector('#tool').clientWidth")
    click(save)
    assert p.get_by_role('button',name='下载合同讨论稿').is_visible()
    click('查看交货跟进')
    p.wait_for_selector('#tool',state='hidden')
    assert p.evaluate("""workItems.length===3&&workItems.every(w=>w.stage==='需核实'&&w.project==='SALE-A'&&w.party==='样本甲'&&
        !deliveryReady(w.delivery)&&w.workNote.includes('仓库甲')&&w.startAt.startsWith('2099-01-15'))&&
        workItems.map(w=>w.delivery.total+w.delivery.unit).join(',')==='1件,2件,2箱'""")
    p.locator('#list article').first.get_by_text('分批验收',exact=True).click()
    assert '验收 0/' in p.inner_text('#toolBody')
    click('关闭')
    plan()
    assert '已有交货事项' in p.inner_text('#termsEditor')
    assert not p.get_by_role('button',name=save,exact=True).count()
    assert not errors,errors
    print('PASS shipment draft to acceptance, units, conflict atomicity and duplicate protection')
    b.close()
