"""Review role suggestions and rollback on a 4725-contact sample."""
import json
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':800})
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
    data=[]
    for i in range(4715):
        data.append(['2026-12-01 08:00','代号%04d'%i,'对方','我想买纸箱' if i<42 else '你好'])
    for name,text in [('供货甲','我们是厂家，提供样品'),('双向甲','需要采购面料。我们生产纸箱。'),('否定甲','我不想买纸箱'),('转述甲','朋友说我想买纸箱'),('亲友甲','我想买纸箱'),('停联甲','我想买纸箱'),('风险甲','我想买纸箱，请马上付款'),('误判甲','我想买纸箱'),('客户甲','订单A 我需要采购纸箱'),('客户乙','我想询价')]:
        data.append(['2026-12-01 09:00',name,'对方',text])
    data.append(['2026-12-01 09:30','供货甲','我','我想买纸箱'])
    p.locator('footer input').set_input_files(dict(name='test.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("4725 位联系人")')
    p.evaluate("""profiles.set('供货甲',{group:'未分类',note:'原有备注',salutation:'王经理'});
      profiles.set('亲友甲',{group:'朋友',note:''});profiles.set('停联甲',{group:'未分类',note:'',muted:true});
      ignored.add(rows.find(r=>r.name==='误判甲').i);render()""")
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    p.locator('nav button').nth(1).click()
    click('分类核对')
    out=p.locator('#classificationList')
    assert '46 位有线索' in p.inner_text('#toolBody'),p.inner_text('#toolBody')[:300]
    assert out.locator('article').count()==20
    for who in ['否定甲','转述甲','风险甲','误判甲','亲友甲','停联甲']:
        assert who not in out.inner_text()
    click('勾选本页单向建议')
    assert out.locator(':checked[type=checkbox]').count()==19
    click('下一页')
    assert not out.locator(':checked[type=checkbox]').count()
    click('上一页')
    p.get_by_label('筛选联系人代号').fill('甲')
    assert out.locator('article').count()==3
    click('勾选本页单向建议')
    click('确认分类 2 人')
    p.wait_for_selector('#toolBody:has-text("撤销上批 2 人")')
    assert p.evaluate("profile('供货甲').group==='供应商'&&profile('客户甲').group==='客户'&&profile('双向甲').group==='未分类'")
    assert p.evaluate("profile('供货甲').note==='原有备注'&&profile('供货甲').salutation==='王经理'")
    assert p.evaluate('document.querySelector("#tool").scrollWidth<=document.querySelector("#tool").clientWidth')
    p.click('#toolClose')
    query('批量分类')
    click('撤销上批 2 人')
    p.wait_for_selector('#toolBody:has-text("已撤销 2 位")')
    assert p.evaluate("profile('供货甲').group==='未分类'&&!profiles.has('客户甲')")
    p.get_by_label('按分类建议筛选').select_option('双向线索')
    assert out.locator('input').is_disabled()
    p.get_by_label('核对分类 双向甲').select_option('供应商')
    click('确认分类 1 人')
    p.wait_for_selector('#toolBody:has-text("已更新 1 位")')
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    assert p.evaluate("profile('双向甲').group==='供应商'&&profile('亲友甲').group==='朋友'&&profile('停联甲').muted")
    query('分类核对')
    assert '撤销上批' not in p.inner_text('#toolBody')
    p.get_by_label('筛选联系人代号').fill('供货甲')
    click('勾选本页单向建议')
    click('确认分类 1 人')
    p.wait_for_selector('#toolBody:has-text("已更新 1 位")')
    p.click('#toolClose')
    query('查人 供货甲')
    p.get_by_label('资源备注').fill('改后备注')
    click('更新档案')
    p.wait_for_selector('#status:has-text("修改已保存")')
    assert p.evaluate("profile('供货甲').note==='改后备注'")
    query('自动分类')
    assert '上批档案已另行修改' in p.inner_text('#toolBody')
    assert '撤销上批' not in p.inner_text('#toolBody')
    assert not errors,errors
    b.close()
