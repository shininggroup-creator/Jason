"""In-file contact directory with partial lookup, local identity and date boundaries."""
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
    p.evaluate("""()=>{
     initialize([['2025-01-01 00:00','北区 门店','对方','样本']],false);
     const icon=document.createElement('canvas');icon.width=icon.height=112;
     profiles.set('北区 门店',{group:'客户',note:'',photo:encodePhoto(icon)});
    }""")
    click('批量导入对话')
    picker=p.get_by_label('选择脱敏对话表格')
    p.get_by_label('按日期或联系人筛选大表').check()
    text='时间\t联系人代号\t发言方\t内容\n'
    text+=''.join(f'2025-01-01 09:00\t商店{i}\t我\t样本文字\n' for i in range(4724))
    text+='2025-01-02 11:00\t北区 门店\t对方\t未展示内容\n2025-01-01 10:00\t北区 门店\t我\t原文\n2024-12-30 13:00\t旧店\t我\t早期消息\n2025-01-01 12:00\t转账账户\t我\t检查\n'
    picker.set_input_files(dict(name='data.tsv',mimeType='text/plain',buffer=text.encode()))
    p.get_by_label('起始日期',exact=True).fill('2025-01-01')
    click('从表格中找人')
    p.wait_for_selector('.tablePeople .face[data-photo]')
    body=p.inner_text('#toolBody')
    assert '4725 位可选' in body and '隐藏 1 个' in body and '未展示内容' not in body
    assert '旧店' not in body and '转账账户' not in body
    assert p.locator('.tablePeople .identityChoice').count()==20
    click('再看 20 位')
    assert p.locator('.tablePeople .identityChoice').count()==40
    p.get_by_label('搜索表中联系人').fill('门 北')
    assert p.locator('.tablePeople .identityChoice').count()==1
    assert '2025-01-01 至 2025-01-02' in p.inner_text('.tablePeople')
    assert p.evaluate('rows.length===1&&tool.scrollWidth<=tool.clientWidth')
    click('预览 北区 门店')
    p.wait_for_selector('#toolBody:has-text("范围内 2 条")')
    assert p.get_by_role('button',name='确认批量导入').is_disabled()
    p.locator('#toolBody details summary').first.click()
    p.get_by_label('确认重合代号分别对应同一人').check()
    click('确认批量导入')
    assert p.evaluate("rows.length===3&&contacts.size===1")
    assert not errors,errors
    b.close()
