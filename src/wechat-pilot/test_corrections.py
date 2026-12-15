"""Reject an inferred connection without losing other user work."""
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
    def count(t):
        return p.locator('#list article').filter(has_text=t).count()
    data=[['2026-12-02 10:00','甲','对方','请付款'],
          ['2026-12-02 10:01','甲','对方','马上能确认吗？'],
          ['2026-12-02 10:02','甲','对方','请保密'],
          ['2026-12-02 10:03','乙','对方','请付款'],
          ['2026-12-02 10:04','乙','对方','马上能确认吗？']]
    p.locator('footer input').set_input_files(dict(name='demo.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("2 位联系人")')
    query('查人 甲')
    p.locator('#list article').filter(has_text='马上能确认吗').get_by_text('提醒我',exact=True).click()
    p.fill('#when','2098-01-01T10:00')
    p.click('#schedule button')
    p.wait_for_selector('#agenda button')
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    query('付款核对')
    card=p.locator('#paymentList article').filter(has=p.get_by_text('2026-12-02 10:00 · #1',exact=True))
    for i in [2,3]:
        card.locator('summary').click()
        click('只解除关联 #'+str(i))
        p.get_by_text('已解除的付款关联 · '+str(i-1),exact=True).wait_for()
        assert p.evaluate('!ignored.size && reminders.length===1 && !reminders[0].paused && rows.find(r=>r.i===1).tags.includes(3)')
        if i==2:
            assert '催促付款' not in card.inner_text() and '要求保密' in card.inner_text()
    assert not card.count() and p.locator('#paymentList article').count()==1
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    query('付款核对')
    assert not card.count()
    p.locator('#linkHistory summary').click()
    click('恢复关联 #1 与 #2')
    card.wait_for()
    assert '催促付款' in card.inner_text() and '要求保密' not in card.inner_text()
    p.click('#toolClose')
    query('待回复')
    assert count('马上能确认吗')==2
    assert p.evaluate('reminders.length===1 && !reminders[0].paused')
    p.click('#vault summary')
    secret=secrets.token_urlsafe(20)
    p.fill('#pass',secret)
    p.fill('#repeat',secret)
    with p.expect_download() as dl:p.click('#export')
    payload=dl.value.path().read_bytes()
    p.click('#demo')
    assert p.evaluate('excludedLinks.size===0')
    p.locator('#bundle').set_input_files(dict(name='test.jsa',mimeType='application/octet-stream',buffer=payload))
    p.fill('#pass',secret)
    p.click('#recover')
    p.wait_for_selector("#vaultHint:text('已在临时视图')")
    query('付款核对')
    assert '催促付款' in card.inner_text() and '要求保密' not in card.inner_text()
    assert p.evaluate("""()=>{
      const data=snapshotData().data;
      return !validExclusions(['0/0'],data)&&!validExclusions(['0/4'],data)&&
      !validExclusions(['0/1','0/1'],data)&&!validExclusions(['0/999'],data)&&
      !validExclusions(['bad'],data)&&validExclusions(['0/2'],data)&&events.at(-1).cue===1
    }""")
    p.locator('#linkHistory summary').click()
    click('恢复关联 #1 与 #3')
    p.wait_for_selector('#linkHistory',state='detached')
    p.click('#toolClose')
    if not p.locator('#save').is_visible():p.click('#storage summary')
    p.click('#save')
    assert '付款关联纠错' in notices[-1]
    assert p.evaluate('!active && snapshot.excludedLinks.length===1 && excludedLinks.size===0')
    assert not errors,errors
    b.close()
print('PASS scoped correction, independent reminders, reversibility, sample isolation, encrypted recovery and invalid pairs')
