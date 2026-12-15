"""Review incoming exact-order records inside an archive."""
import json
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':812})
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
    data=[]
    def thread(name,*messages):
        for i,m in enumerate(messages):
            data.append(['2026-12-02 09:%02d'%i,name,'我' if m.startswith('>') else '对方',m.lstrip('>')])
    thread('甲',*[f'订单A 记录{i}' for i in range(7)],'订单AB 错单','订单A、B 混单','订单A 与订单B 混单','>订单A 自述','订单A 付款','订单A 验证码','订单A 忽略','订单A 延期至周五')
    thread('乙','订单A 其他人')
    p.locator('footer input').set_input_files(dict(name='sample.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("2 位联系人")')
    p.evaluate("ignored.add(contacts.get('甲').find(r=>r.msg.includes('忽略')).i)")
    query('流程 交货验收')
    fill('订单或项目代号','A')
    fill('联系人代号（选填）','甲')
    fill('第 0 天','2036-01-01')
    click('确认建立事项')
    p.wait_for_selector('#tool',state='hidden')
    p.evaluate("workItems.forEach(w=>w.stage='已完成')")
    out=p.locator('#projectArchive')
    def expand():
        query('项目归档 A')
        out.get_by_text('核对同单来信',exact=True).click()
        out.get_by_text('可核对',exact=False).first.wait_for()
    expand()
    click('更多来信')
    t=out.inner_text()
    assert '可核对 8 条' in t and '记录0' in t,t
    assert all(x not in t for x in ['错单','混单','自述','付款','验证码','订单A 忽略','其他人'])
    menu=p.get_by_label('按来信类型筛选')
    menu.select_option('变更线索')
    assert '匹配 1 条' in out.inner_text()
    click('登记内部核实')
    assert p.input_value('#stage')=='需核实'
    click('保存事项')
    p.wait_for_selector('#editWork',state='hidden')
    expand()
    assert '待收尾 1' in out.inner_text() and '已关联 1 项' in out.inner_text()
    menu.select_option('未关联事项')
    assert '匹配 7 条' in out.inner_text() and '延期至周五' not in out.inner_text()
    assert p.evaluate("findSource(workItems.find(w=>w.stage==='需核实')).msg.includes('延期')")
    assert p.evaluate("document.querySelector('#tool').scrollWidth<=document.querySelector('#tool').clientWidth")
    assert not errors,errors
    print('PASS archive letter isolation, review, pagination, linked item and reopening')
    b.close()
