"""Compact briefing, responsive metadata and avatar navigation."""
import base64, secrets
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
    card=p.locator('#list .messageCard').first
    for width in [320,390,465,550,680,768,1200]:
        p.set_viewport_size({'width':width,'height':900})
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
        assert card.locator('.person small').is_visible()==(width<=680)
        assert card.locator('.wideStamp').is_visible()==(width>680)
        assert card.inner_text().count('发言')==1
        if width==390:
            assert card.bounding_box()['y']<590
            assert card.locator('.face').bounding_box()['width']==48
    for width in [390, 1200]:
        p.set_viewport_size({'width':width,'height':900})
        tags=p.locator('#stats .briefTag')
        assert tags.count()==4
        for i,count in enumerate([1,1,2,2]):
            tags.nth(i).click()
            assert tags.nth(i).get_attribute('aria-pressed')=='true'
            assert p.locator('#list .messageCard').count()==count
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            tags.nth(i).click()
            assert p.locator('#list .messageCard').count()==3
            assert '共 5 条' in p.inner_text('#info') and p.is_visible('#more')
    tags.nth(2).click()
    p.locator('#filters button').nth(1).click()
    assert not p.locator('#stats [aria-pressed=true]').count()
    tags.nth(2).click()
    assert p.locator('#list .messageCard').count()==2
    p.locator('#filters button').first.click()
    p.set_viewport_size({'width':320,'height':800})
    contact=card.locator('.person').get_attribute('aria-label')
    card.get_by_role('button',name=contact,exact=True).locator('.face').click()
    assert contact in p.inner_text('#profile')
    assert not errors,errors
    b.close()
