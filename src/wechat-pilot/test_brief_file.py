"""Cross-zone brief validation, expiry at playback, no raw input rendered."""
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
    with p.expect_download() as event:click('下载播报稿')
    text=event.value.path().read_text()
    assert 'UTC+10:00' in text
    click('核对手机播报稿')
    p.evaluate("voices.push({lang:'zh-CN',localService:true})")
    def check(t,msg,allowed=False):
        picker=p.get_by_label('选择播报稿')
        picker.set_input_files(dict(name='Brief.txt',mimeType='text/plain',buffer=t.encode()))
        p.wait_for_selector('#toolBody:has-text("'+msg+'")')
        assert p.get_by_role('button',name='朗读文件简报').is_enabled()==allowed
        assert not picker.input_value()
    check(text+'示例私人内容','无法识别')
    assert '示例私人内容' not in p.inner_text('#toolBody')
    check(text.replace('+10:00','+14:00'),'已过期')
    check(text.replace('+10:00','-04:00'),'晚于本机')
    check(text.replace('10点05分','09点05分'),'已过期')
    check(text.replace('10点05分','11点05分').replace('+10:00','+11:00'),'生成于 0 分钟前',True)
    assert not p.evaluate('audioLog.length')
    click('朗读文件简报')
    assert p.evaluate('audioLog.length')==1
    click('停止朗读')
    check(text,'生成于 0 分钟前',True)
    p.clock.set_fixed_time(datetime.fromisoformat('2026-12-31T11:05:00+10:00'))
    click('朗读文件简报')
    assert '已过期' in p.inner_text('#toolBody') and p.evaluate('audioLog.length')==1
    assert p.evaluate("""()=>{
      workItems.splice(0,workItems.length,{scope:'工作',subject:'样例',party:'客户代号',stage:'待办',startAt:'2026-12-31T10:07',endAt:'2026-12-31T10:10'});
      const d=t=>new Date('2026-12-31T'+t);
      const txt=spokenSnapshot(d('10:05'));
      return readBriefText(txt,d('10:07')).ok&&!readBriefText(txt,d('10:08')).ok&&
       !readBriefText(spokenSnapshot(d('23:57')),new Date('2027-01-01T00:00')).ok;
    }""")
    assert not errors,errors
    b.close()
