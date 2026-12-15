"""Opt-in style suggestions, recipient isolation and edit protection."""
import secrets
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':820})
    p.set_default_timeout(4500)
    errors=[]
    url='https://pilot.test/'
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('dialog',lambda d:d.dismiss() if '替换当前编辑' in d.message else d.accept())
    p.add_init_script("window.copies=[];Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>window.copies.push(text)}})")
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(label):
        p.get_by_role('button',name=label,exact=True).click()
    def query(q):
        p.fill('section input',q)
        p.press('section input','Enter')
    def draft(name):
        query('查人 '+name)
        p.click('.actions summary')
        click('起草回复')
        assert name in p.inner_text('#draftTarget') and '第 ' in p.inner_text('#draftTarget')
        assert p.is_disabled('#copyDraft')
    def options():
        p.click('#styleOptions summary')
        p.wait_for_selector('#styleBody input')
    def close():
        p.click('#closeDraft')
        p.wait_for_selector('#review',state='hidden')
    label=p.get_by_label('下次称呼',exact=True)
    for text in ['林经理，您好，想确认出货日期。','林经理，您好，请核对规格。']:
        draft('林岚')
        p.fill('#draft',text)
        options()
        assert label.input_value()=='林经理'
        assert p.get_by_label('下次语气').input_value()=='正式'
        assert p.locator('#styleBody button').count()==1
        p.click('#queueDraft')
        click('打开核对')
        click('归档')
        p.click('#toolClose')
    draft('林岚')
    assert not p.input_value('#draft').startswith('林经理')
    p.fill('#draft','我在等新的交货安排。')
    old=p.input_value('#tone')
    p.check('#acceptDraft')
    p.select_option('#tone','正式')
    assert p.input_value('#tone')==old and p.input_value('#draft')=='我在等新的交货安排。'
    assert p.is_disabled('#copyDraft')
    options()
    click('参考最近两份归档草稿')
    assert label.input_value()=='林经理'
    label.fill('验证码')
    click('记住下次开头')
    assert '只填写脱敏' in p.inner_text('#styleBody')
    click('参考最近两份归档草稿')
    p.check('#acceptDraft')
    click('记住下次开头')
    assert '已在本页记住' in p.inner_text('#styleBody')
    assert p.input_value('#draft')=='我在等新的交货安排。'
    assert p.is_disabled('#copyDraft') and not p.is_checked('#acceptDraft')
    assert p.evaluate("profile('林岚').group==='客户'&&profile('林岚').note.includes('包装盒')")
    assert p.evaluate("document.querySelector('#review').scrollWidth<=document.querySelector('#review').clientWidth")
    close()
    draft('陈舟')
    options()
    assert not label.input_value() and p.locator('#styleBody button').count()==1
    close()
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    draft('林岚')
    assert p.input_value('#draft').startswith('林经理，您好，')
    p.fill('#draft','Hi Alex, could you confirm the time?')
    options()
    assert label.input_value()=='Alex'
    click('记住下次开头')
    p.wait_for_selector('#styleBody:has-text("已保存")')
    close()
    draft('林岚')
    assert p.input_value('#language')=='English' and p.input_value('#tone')=='熟悉'
    assert p.input_value('#draft').startswith('Hi Alex, ')
    assert p.evaluate("!readGreeting('林经理，验证码')&&!readGreeting('您好，这是普通句子。')&&!archivedStyle('陈舟')")
    assert not errors and not p.evaluate('window.copies'),errors
    b.close()
print('PASS opt-in style, archive evidence, sensitive input, unsaved body, approval expiry, profile isolation and reload')
