"""Mixed Chinese and English clocks, invalid headers and boundary order."""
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
    p.add_init_script("""Object.defineProperty(navigator,'clipboard',{value:{readText(){throw Error('unexpected read')}}})""")
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    click('微信单条')
    raw='南店 2024年2月29日 下午11：58：20\n请核对时间'
    p.get_by_label('微信文字',exact=True).fill(raw)
    click('预览微信消息')
    click('采用消息头并预览')
    assert p.get_by_label('微信消息时间').input_value()=='2024-02-29T23:58'
    click('确认导入这条消息')
    click('粘贴对话')
    p.check('#blockMode')
    def preview(raw):
        p.fill('#conversation',raw)
        click('预览')
        assert p.input_value('#conversation')==raw
    for stamp in ['2023年2月29日 下午4:03','2024-02-29 上午00:10','2024/2/29 0:00 PM',
                  '2024年2月29日 下午13:20','2024-02-29 上午8:30 PM','2024/2-29 09:00',
                  '2024-02-29 11:59:60 PM','2024-02-29 1:70 PM','2024-02-29 24:00','2024-02-29 中午2:00']:
        preview(raw+'\n我 '+stamp+'\n待回复')
        assert p.is_disabled('#acceptText'),stamp
    for bad in ['下午2:00','南店 下午2:00','2024年2月29日 下午2:00']:
        preview(raw+'\n'+bad+'\n时间未确定')
        assert p.is_disabled('#acceptText'),bad
    conversation='南店：\n2024年2月29日 11：59 pm\n明天再谈\n我\n2024/3/1 上午12:01\n好的\n南店\n2024年3月1日 下午 12：02\n可以发货\n我\n2024-03-01 1:05PM\n时间：下午3:30'
    preview(conversation)
    assert '新增 4 条' in p.inner_text('#notice'),p.inner_text('#notice')
    click('确认导入')
    assert p.evaluate('snapshotData().data.map(x=>x[0])')==['2024-02-29 23:58','2024-02-29 23:59','2024-03-01 00:01','2024-03-01 12:02','2024-03-01 13:05']
    assert p.evaluate('rows[0].msg')=='时间：下午3:30'
    click('粘贴对话')
    preview('2024年3月1日 12:01 AM 我：好的\n2024-03-01 12:02 PM 南店：可以发货')
    assert '跳过 2 条' in p.inner_text('#notice') and p.is_disabled('#acceptText')
    assert not errors,errors
    b.close()
