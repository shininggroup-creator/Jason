"""Review last import by contact without duplicating tasks or exposing messages."""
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
    def read(data,match,name='text.csv'):
        p.get_by_label('选择脱敏对话表格').set_input_files(dict(name=name,mimeType='text/plain',buffer=data))
        click('检查表格')
        p.wait_for_selector('#toolBody:has-text("'+match+'")')
    click('批量导入对话')
    with p.expect_download() as dl:
        click('下载四列示例')
    example=dl.value.path().read_bytes()
    read(example,'新增 3 条')
    click('确认批量导入')
    assert p.evaluate('contacts.size')==2
    click('核对本批跟进')
    assert '我方 1 条，对方 0 条' in p.inner_text('#toolBody')
    click('关闭')
    query('新建事项')
    p.fill('#party','示例甲')
    p.fill('#subject','检查样品')
    p.fill('#startAt','2027-01-31T09:00')
    p.fill('#endAt','2027-01-31T10:00')
    p.click('#workForm button[type=submit]')
    p.wait_for_selector('#editWork',state='hidden')
    p.evaluate("profiles.set('示例乙',{group:'客户',note:'',muted:true})")
    query('批量导入')
    raw=example+('2026-12-02 10:00,示例乙,我,我明天确认\n2026-12-02 10:10,示例甲,对方,请勿联系\n'+
          '2026-12-02 10:10,示例甲,对方,请勿联系\n2026-12-02 10:12,示例丙,对方,我明天寄样\n'+
          ''.join('2026-12-02 10:30,代号%02d,我,退订\n'%i for i in range(25))).encode()
    read(raw,'新增 28 条')
    body=p.locator('#toolBody')
    assert '暂停联系 2 人（含新出现拒联或退订线索 1 人），其中有未结束事项 1 人' in body.inner_text()
    assert '我方 1 条，对方 1 条' in body.inner_text()
    assert not p.evaluate("contactHeld('示例甲')")
    p.get_by_label('确认重合代号分别对应同一人').check()
    click('确认批量导入')
    assert p.evaluate("contactHeld('示例甲') && workItems.length===1")
    click('核对本批跟进')
    assert '请勿联系' not in body.inner_text() and '我明天寄样' not in body.inner_text()
    assert body.locator('article').count()==20
    assert '示例甲' in body.locator('article').first.inner_text()
    click('再看 20 位')
    assert body.locator('article').count()==28
    for scope,count in [('暂停联系',2),('对方承诺',1),('我方承诺',1),('未结束事项',1)]:
        p.get_by_label('筛选本批联系人').select_option(scope)
        assert body.locator('article').count()==count
    assert p.evaluate('document.querySelector("#tool").scrollWidth<=document.querySelector("#tool").clientWidth')
    click('核对档案 示例甲')
    assert '暂不联系' in p.inner_text('#profile')
    query('批量导入')
    click('核对上次导入')
    p.get_by_label('查本批代号').fill('示例丙')
    assert body.locator('article').count()==1
    click('关闭')
    p.reload()
    p.wait_for_selector('#status:not(:empty)')
    click('批量导入对话')
    assert not p.get_by_text('核对上次导入').count()
    assert not errors,errors
    print('PASS batch preview, dedup, consent, hold priority, promises, existing tasks, pagination, profile, reset')
    b.close()
