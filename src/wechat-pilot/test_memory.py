"""Personal recollection, relationship timelines and explicit corrections."""
import secrets
import json
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':375,'height':810})
    p.set_default_timeout(4500)
    errors=[]
    url='https://pilot.test/'
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    notices=[]
    def dialog(d):
        notices.append(d.message)
        if '付款关联纠错' in d.message:d.dismiss()
        else:d.accept()
    p.on('dialog',dialog)
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    def query(t):
        p.fill('section input',t)
        p.press('section input','Enter')
    query('我们的记忆')
    out=p.locator('#toolBody')
    assert '演示数据不能代表你' in out.inner_text()
    click('关闭')
    data=[
        ['2015-02-01 12:00','甲','我','我的理想是开一家书店'],
        ['2015-02-01 13:00','甲','对方','我喜欢音乐'],
        ['2015-02-02 13:00','甲','我','我喜欢画画'],
        ['2022-02-01 13:00','甲','我','我不再考虑开店了'],
        ['2023-02-01 13:00','甲乙','我','我希望每年读很多书'],
        ['2024-02-01 12:00','甲乙','我','我喜欢转账'],
        ['2024-02-02 12:00','甲乙','我','我喜欢“引用的话”'],
        ['2024-02-03 12:00','甲乙','我','我喜欢唱歌吗？'],
        ['2099-02-03 12:00','乙','我','我喜欢未来']]
    p.locator('footer input').set_input_files(dict(name='demo.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("3 位联系人")')
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    query('我的理想')
    assert out.locator('article').count()==4,out.inner_text()
    assert all(x not in out.inner_text() for x in ['音乐','引用的话','转账','唱歌','未来'])
    card=out.locator('article').filter(has_text='书店')
    card.locator('summary').click()
    card.get_by_text('对方 · 我喜欢音乐',exact=False).wait_for()
    assert '画画' not in card.inner_text()
    def mark(text,label):
        out.locator('article').filter(has_text=text).get_by_role('button',name=label,exact=True).click()
        out.get_by_text('标记已保存到本机。').wait_for()
        p.wait_for_selector('main:not([inert])',state='attached')
    mark('书店','仅代表当时')
    mark('读很多书','仍认可')
    mark('画画','识别错了')
    out.locator('article').filter(has_text='书店').get_by_role('button',name='看双方历年往来').click()
    assert '2 个年份' in out.inner_text() and '我发 2 条 · 对方发 1 条' in out.inner_text()
    assert '2023' not in ' '.join(out.locator('article').all_inner_texts())
    out.locator('article').filter(has_text='2015 年').get_by_role('button').click()
    assert out.locator('article').count()==1 and '书店' in out.inner_text()
    click('误判')
    assert '画画' in out.inner_text()
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    query('我们的记忆')
    click('认可')
    assert '读很多书' in out.inner_text() and '书店' not in out.inner_text()
    click('关闭')
    p.click('#vault summary')
    secret=secrets.token_urlsafe(20)
    p.fill('#pass',secret)
    p.fill('#repeat',secret)
    with p.expect_download() as dl:p.click('#export')
    payload=dl.value.path().read_bytes()
    p.click('#demo')
    assert p.evaluate('memoryMarks.size===0')
    p.locator('#bundle').set_input_files(dict(name='test.jsa',mimeType='application/octet-stream',buffer=payload))
    p.fill('#pass',secret)
    p.click('#recover')
    p.wait_for_selector("#vaultHint:text('已在临时视图')")
    assert p.evaluate("memoryMarks.size===3 && memoryMarks.get(0)==='过往'")
    assert p.evaluate("!validMemoryMarks([[1,'认可']],snapshotData().data)")
    query('人物关系')
    assert '2 个代号' in out.inner_text()
    click('甲')
    assert '2 个年份' in out.inner_text()
    click('误判')
    click('撤回标记')
    assert p.evaluate("!memoryMarks.has(2)")
    assert not errors,errors
    b.close()
