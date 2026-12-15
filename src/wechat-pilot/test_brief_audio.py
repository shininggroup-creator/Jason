"""Local-only brief playback with cancellation and no automatic speech."""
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
    click('iPhone 快捷指令')
    click('听取工作简报')
    assert p.evaluate('audioLog.length===0')
    click('本机朗读简报')
    assert '本机中文语音不可用' in p.inner_text('#toolBody')
    assert p.evaluate('audioLog.length===0')
    p.evaluate("voices.push({lang:'zh-Hans-CN',localService:true})")
    click('本机朗读简报')
    assert p.evaluate('audioLog[0][0] && audioLog[0][2]===spokenSnapshot()')
    assert p.get_by_text('本机朗读简报',exact=True).is_disabled()
    p.evaluate('window.prior=lastAudio')
    click('停止朗读')
    click('本机朗读简报')
    p.evaluate("prior.onend({type:'end'})")
    assert '正在播报摘要' in p.inner_text('#toolBody')
    click('刷新播报稿')
    click('本机朗读简报')
    p.evaluate("window.dispatchEvent(new Event('secretarypause'))")
    assert p.evaluate("calls.filter(x=>x==='cancel').length===3")
    click('本机朗读简报')
    p.evaluate('phoneSetup()')
    assert p.evaluate("calls.at(-1)==='cancel' && !activeSpeechStop")
    click('听取工作简报')
    click('本机朗读简报')
    p.evaluate("lastAudio.onend({type:'end'})")
    assert '播报结束' in p.inner_text('#toolBody')
    click('本机朗读简报')
    click('关闭')
    p.wait_for_selector('#toolBody:empty',state='attached')
    assert p.evaluate('!activeSpeechStop')
    assert p.evaluate("calls.filter(x=>x==='cancel').length===5")
    assert not errors,errors
    b.close()
