"""Emergency cover while modal, speech and asynchronous downloads are active."""
from pathlib import Path
from datetime import datetime
import shutil
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':375,'height':820},timezone_id='Australia/Brisbane')
    p.clock.set_fixed_time(datetime.fromisoformat('2026-12-31T10:05:00+10:00'))
    p.set_default_timeout(4000)
    errors=[]
    url='https://pilot.test/'
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('dialog',lambda d:d.accept())
    def load():
        p.goto(url)
        p.wait_for_selector('#status:not(:empty)')
    def click(label):
        p.get_by_role('button',name=label,exact=True).click()
    p.add_init_script("""window.calls=[];window.state='downloadable';
    window.SpeechRecognition=class {
      static async available(o){calls.push(o);return window.state}
      get processLocally(){return this.local}
      set processLocally(v){this.local=v}
      start(){window.rec=this;calls.push([this.local,this.lang]);this.onstart()}
      abort(){calls.push('abort')}
      stop(){this.onend()}
    }""")
    p.add_init_script("""window.audioLog=[];
      window.SpeechSynthesisUtterance=class {constructor(text){this.text=text}};
      window.voices=[{lang:'zh-CN',localService:false},{lang:'en-US',localService:true}];
      Object.defineProperty(window,'speechSynthesis',{value:{
        getVoices(){return voices},
        speak(a){window.lastAudio=a;audioLog.push([a.voice.localService,a.lang,a.text]);calls.push('play');a.onstart()},
        cancel(){calls.push('cancel')}
      }})""")
    load()
    p.evaluate("window.state='available'")
    click('口述指令')
    permit=p.get_by_label('允许本次说')
    notice=p.locator('#speechNotice')
    def say(*messages):
        p.evaluate("a=>rec.onresult({results:a.map(t=>({isFinal:true,0:{transcript:t}}))})",messages)
    permit.check()
    click('连续查 60 秒')
    say('查待办')
    p.click('#tool .quickPause')
    assert p.is_visible('#shield') and not p.is_visible('#tool') and not p.is_visible('main')
    assert p.evaluate('calls.at(-1)')=='abort'
    p.keyboard.press('Escape')
    assert p.is_visible('#resume')
    p.evaluate("reminders=[{task:'核实日期',time:1,done:false}];tick()")
    assert '核实日期' not in p.text_content('#due')
    p.click('#resume')
    assert p.is_visible('#tool') and not permit.is_checked()
    say('查人林岚')
    assert not p.inner_text('#voiceResults')
    assert '核实日期' in p.text_content('#due')
    p.evaluate("voices.push({lang:'zh-Hans-CN',localService:true})")
    p.fill('#voiceText','查人 林岚')
    click('试查校对文字')
    click('播报结果')
    assert p.evaluate('calls.at(-1)')=='play'
    p.keyboard.press('Control+Shift+Period')
    assert p.is_visible('#shield') and p.evaluate('calls.at(-1)')=='cancel'
    p.click('#resume')
    assert p.input_value('#voiceText')=='查人 林岚' and not p.inner_text('#voiceResults')
    click('关闭')
    p.click('#paste')
    p.fill('#conversation','示例：需要报价')
    p.click('#intake .quickPause')
    assert p.is_visible('#resume') and not p.is_visible('#conversation')
    p.click('#resume')
    assert p.input_value('#conversation')=='示例：需要报价'
    p.keyboard.press('Escape')
    downloads=[]
    p.on('download',lambda d:downloads.append(d.suggested_filename))
    assert p.evaluate("""async()=>{
      const operation=backup(newId()).then(()=>false,()=>true);
      pauseScreen();document.querySelector('#resume').click();
      return await operation;
    }""")
    assert not downloads
    p.fill('section input','查人 林岚')
    p.press('section input','Enter')
    p.click('.actions summary')
    click('起草回复')
    p.fill('#draft','请核实交货数量')
    p.check('#acceptDraft')
    assert p.is_enabled('#copyDraft')
    p.click('#review .quickPause')
    assert p.is_visible('#shield') and not p.is_visible('#draft')
    p.evaluate("run('口述指令')")
    assert not p.is_visible('#tool')
    p.click('#resume')
    assert p.input_value('#draft')=='请核实交货数量'
    assert p.is_disabled('#copyDraft') and not p.is_checked('#acceptDraft')
    assert not errors,errors
    b.close()
    print('PASS emergency shield, speech abort, stale speech, playback, reminder suppression, modal input, interrupted backup')
