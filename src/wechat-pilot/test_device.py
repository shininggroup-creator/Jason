"""Verify capability checks without taking device identifiers or sample contents."""
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':375,'height':812})
    p.set_default_timeout(5000)
    url='https://pilot.test/'
    errors=[]
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    def inspect():
        p.goto(url)
        p.wait_for_selector('#status:not(:empty)')
        p.click('#deviceCheck')
        p.wait_for_selector('#toolBody button:has-text("下载自检报告"):enabled')
        return p.inner_text('#deviceReport')
    result=inspect()
    assert '浏览器存储 · 通过' in result and '加密与防篡改 · 通过' in result
    assert '跨页面保留 · 待验证' in result
    with p.expect_download() as dl:click('下载无数据测试文件')
    data=dl.value.path().read_bytes()
    picker=p.locator('#toolBody input[type=file]')
    picker.set_input_files(dict(name='unrelated.txt',mimeType='text/plain',buffer=data))
    assert '未读取' in p.inner_text('#deviceReport')
    picker.set_input_files(dict(name=dl.value.suggested_filename,mimeType='text/plain',buffer=data))
    p.wait_for_selector('#deviceReport:has-text("测试文件回读 · 通过")')
    with p.expect_download() as dl:click('下载自检报告')
    text=dl.value.path().read_text()
    assert '当前宽度正常' in text and all(x not in text for x in ['林岚','pilot.test','unrelated.txt','Mozilla','/workspace'])
    assert '已读到先前标记' in inspect()
    p.add_init_script("Object.defineProperty(window,'indexedDB',{value:undefined});Object.defineProperty(window.crypto,'subtle',{value:undefined})")
    result=inspect()
    assert result.count('不可用或超时')==2
    click('关闭')
    p.click('#kit summary')
    assert p.is_enabled('#groupTool') and not errors,errors
    print('PASS: storage marker, cryptographic round trip, tamper test, download readback, report privacy, unavailable APIs')
