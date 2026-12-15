"""Browser-side entry points only. No Apple hardware or Siri emulation."""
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
    p.add_init_script("""window.actions=[];Object.defineProperty(navigator,'clipboard',{value:{
        readText:()=>actions.push('read'),writeText:async v=>actions.push(v)}});
        window.SpeechRecognition=class {
         static async available(){return 'available'}
         get processLocally(){return true}
         start(){actions.push('mic')}
        }""")
    def click(label):
        p.get_by_role('button',name=label,exact=True).click()
    def fragment(name):
        p.evaluate("x=>location.hash='jason/'+x",name)
        p.wait_for_function("() => !location.hash")
    p.goto(base+'#jason/today')
    p.wait_for_selector('#toolTitle:text("今天的安排")')
    assert '虚构演示' in p.inner_text('#toolBody')
    assert requests==[base],requests
    click('关闭')
    fragment('tomorrow')
    assert '明天' in p.inner_text('#toolTitle')
    click('关闭')
    for key,title in [('replies','待回复'),('follow','待办'),('brief','值得跟进的事')]:
        fragment(key)
        assert title in p.inner_text('#title')
    fragment('voice')
    assert p.input_value('#voiceText')=='' and not p.evaluate('actions')
    p.fill('#voiceText','查人 林岚')
    fragment('today')
    assert p.input_value('#voiceText')=='查人 林岚'
    click('关闭')
    fragment('new')
    p.fill('#subject','未提交事项')
    fragment('voice')
    assert p.input_value('#subject')=='未提交事项'
    p.click('#cancelWork')
    fragment('test')
    p.wait_for_selector('#deviceReport')
    click('关闭')
    for key,title in [('wechat','微信单条'),('receive','接收交接文件'),('scan','微信扫描结果'),
                      ('pocket','随身简报'),('health','电脑状态快照'),('roundtrip','双端往返自检')]:
        fragment(key)
        assert p.inner_text('#toolTitle')==title and not p.evaluate('actions')
        click('关闭')
    fragment('voice?text=hidden')
    assert not p.is_visible('#tool') and not p.input_value('section input')
    p.click('#pause')
    fragment('today')
    assert not p.is_visible('main') and not p.is_visible('#tool')
    p.click('#resume')
    p.fill('section input','未提交查询')
    fragment('replies')
    assert p.input_value('section input')=='未提交查询'
    p.fill('section input','')
    p.goto(base+'Secretary.html?mode=discard')
    p.wait_for_selector('#status:not(:empty)')
    click('iPhone 快捷指令')
    assert p.get_by_label('快捷入口').locator('option').count()==14
    p.get_by_label('快捷入口').select_option('voice')
    expected=base+'Secretary.html#jason/voice'
    assert p.input_value('#phoneAddress')==expected
    click('复制固定地址')
    assert p.evaluate('actions')==[expected]
    click('在本页试运行')
    p.wait_for_selector('#voiceText')
    assert '系统键盘听写' in p.inner_text('#toolBody')
    click('关闭')
    p.fill('section input','Siri')
    p.press('section input','Enter')
    click('在本页试运行')
    p.wait_for_selector('#toolTitle:text("今天的安排")')
    click('关闭')
    p.goto('http://127.0.0.1:8765/')
    p.wait_for_selector('#status:not(:empty)')
    click('iPhone 快捷指令')
    assert p.get_by_text('复制固定地址',exact=True).is_disabled()
    assert not errors,errors
    b.close()
print('PASS 14 phone destinations listed, no automatic dictation, draft/cover protection and local URL exclusion')
