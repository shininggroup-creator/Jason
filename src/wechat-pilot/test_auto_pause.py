"""Opt-in auto cover, clock, suspended history and unavailable storage."""
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':375,'height':812},is_mobile=True,has_touch=True)
    p.set_default_timeout(4000)
    base='https://pilot.test/'
    errors=[]
    requests=[]
    p.route('**/*',lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:requests.append(r.url))
    p.clock.install()
    p.add_init_script("""window.exposed=false;
      new MutationObserver(()=>{
        if(sessionStorage.getItem("jason.shield.v1") && document.querySelector("main:not([hidden])")&&
           !document.querySelector("#shield[open]"))window.exposed=true
      }).observe(document,{subtree:true,childList:true,attributes:true})""")
    def ready():
        p.wait_for_selector('#status:not(:empty)',state='attached')
    def background(hidden):
        p.evaluate("""hidden=>{
          Object.defineProperty(document,'hidden',{value:hidden,configurable:true});
          document.dispatchEvent(new Event('visibilitychange'))
        }""",hidden)
    p.goto(base)
    ready()
    background(True)
    assert p.is_visible('main')
    background(False)
    p.click('#settings summary')
    p.select_option('#shieldPref','1')
    p.click('#paste')
    p.fill('#conversation','测试：继续核对')
    p.clock.fast_forward(41000)
    p.keyboard.press('End')
    p.clock.fast_forward(30000)
    assert p.is_visible('#conversation')
    p.clock.fast_forward(31000)
    assert p.is_visible('#shield') and not p.is_visible('#conversation')
    p.click('#resume')
    assert p.input_value('#conversation')=='测试：继续核对'
    background(True)
    background(False)
    assert p.is_visible('#shield')
    assert p.evaluate("Object.keys(JSON.parse(sessionStorage.getItem(shieldKey))).sort()")==['mode','paused']
    p.reload()
    ready()
    assert p.is_visible('#shield') and not p.evaluate('exposed')
    p.click('#resume')
    p.reload()
    ready()
    assert p.is_visible('#shield') and not p.evaluate('exposed')
    p.click('#resume')
    p.click('#settings summary')
    p.select_option('#shieldPref','away')
    p.clock.fast_forward(920000)
    assert p.is_visible('main')
    p.evaluate("window.dispatchEvent(new Event('pagehide'))")
    assert p.is_visible('#shield')
    p.click('#resume')
    p.select_option('#shieldPref','off')
    p.click('#pause')
    p.reload()
    ready()
    assert p.is_visible('#shield') and not p.evaluate('exposed')
    p.click('#resume')
    p.reload()
    ready()
    assert p.is_visible('main')
    p.add_init_script("""Object.defineProperty(Storage.prototype,'setItem',{value:()=>{throw Error('blocked')}})""")
    p.reload()
    ready()
    p.click('#settings summary')
    p.select_option('#shieldPref','away')
    assert '无法保存' in p.inner_text('#shieldHint')
    background(True)
    assert p.is_visible('#shield') and '无法保存' in p.inner_text('#shieldWarning')
    assert set(requests)=={base},requests
    assert not errors,errors
    b.close()
    print('PASS manual default, inactivity reset, background, protected reload, resume, disabled, storage limits')
