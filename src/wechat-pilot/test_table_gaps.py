"""Filter audit gaps before preview limits and resume after partial acceptance."""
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
    p.evaluate("""initialize([['2026-01-01 09:00','示例甲','对方','请报价']],false)""")
    query('微信备份')
    click('核对表格导入范围')
    text=('时间,联系人代号,发言方,内容\n'+'2026-01-01 09:00,示例甲,对方,请报价\n'*21000+
          '2026-01-02 10:00,示例甲,我,已报价\n'*2+'2026-01-03 10:00,示例乙,对方,请报价\n2026-02-01 11:00,示例乙,我,稍后答复\n')
    def file(t):
        return dict(name='sample.csv',mimeType='text/csv',buffer=t.encode())
    p.get_by_label('选择待比对的脱敏表格').set_input_files(file(text))
    click('开始比对')
    click('复核 2026-01 的表格')
    gaps=p.get_by_label('只补录本页缺少的记录')
    assert gaps.is_checked()
    picker=p.get_by_label('选择脱敏对话表格')
    picker.set_input_files(file(text))
    click('检查表格')
    p.get_by_text('待补录 2 条',exact=False).wait_for()
    assert '重复 21001 条' in p.inner_text('#toolBody')
    assert p.get_by_text('确认批量导入').is_disabled()
    append=p.get_by_label('追加并保留当前档案和跟进')
    append.uncheck()
    assert not gaps.is_checked() and gaps.is_disabled() and not p.get_by_text('确认批量导入').count()
    append.check()
    click('检查表格')
    p.get_by_text('所选范围超过',exact=False).wait_for()
    assert p.evaluate('rows.length')==1
    gaps.check()
    click('检查表格')
    p.get_by_label('跳过未逐个核对的重合代号').check()
    click('确认批量导入')
    assert p.evaluate('rows.length')==2
    assert p.evaluate('''()=>{const d=snapshotData().data;return readBatch(d,packBatch(d,lastBatch)).pendingTable.gaps}''')
    click('暂缓 1 位 · 重选原表')
    picker.set_input_files(file(text.replace('稍后答复','明天答复')))
    click('继续核对暂缓代号')
    p.get_by_text('与上次表格不一致',exact=False).wait_for()
    picker.set_input_files(file(text))
    click('继续核对暂缓代号')
    p.get_by_text('仅核对上次暂缓的 1 位 · 1 条',exact=False).wait_for()
    p.get_by_label('处理代号 示例甲').select_option('same')
    click('重算导入预览')
    click('确认批量导入')
    assert p.evaluate('rows.length')==3
    assert not errors,errors
    b.close()
