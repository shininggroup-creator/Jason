"""Simulated browser synthesis checks for offline-only summaries."""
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
    assert not permit.is_checked()
    p.fill('#voiceText','查人 林岚')
    click('试查校对文字')
    click('播报结果')
    assert '不可用' in notice.inner_text() and p.evaluate('audioLog')==[]
    p.evaluate("voices.push({lang:'zh-Hans-CN',localService:true})")
    click('播报结果')
    log=p.evaluate('audioLog')
    assert log[0][:2]==[True,'zh-Hans-CN'] and '最近往来' in log[0][2]
    assert '林岚' not in log[0][2] and '查人' not in log[0][2]
    click('停止播报')
    p.evaluate("lastAudio.onend({type:'end'})")
    assert '已停止' in notice.inner_text()
    click('连续查 60 秒')
    say('查待办','播报结果')
    assert p.evaluate('audioLog.length')==1
    click('停止并校对')
    permit.check()
    click('连续查 60 秒')
    say('查人林岚','查人小夏','明天安排','播报结果。','查逾期')
    assert p.evaluate('calls.slice(-2)')==['abort','play']
    line=p.evaluate('lastAudio.text')
    assert '第1条' in line and '第3条' in line and '明天安排' in line
    assert not any(x in line for x in ['林岚','小夏','第2条','第5条','播报结果','未找到'])
    p.evaluate("Object.defineProperty(document,'hidden',{value:true,configurable:true});document.dispatchEvent(new Event('visibilitychange'))")
    assert not permit.is_checked() and p.evaluate('calls.at(-1)')=='cancel'
    assert not p.inner_text('#voiceResults')
    p.evaluate('delete document.hidden')
    click('连续查 60 秒')
    say('听工作简报')
    assert p.evaluate('audioLog.length')==2
    click('停止并校对')
    permit.check()
    click('连续查 60 秒')
    say('查人林岚','听工作简报。','明天安排')
    assert p.evaluate("calls.slice(-2)")==['abort','play']
    assert p.evaluate('lastAudio.text===spokenSnapshot() && audioLog.length===3')
    assert p.inner_text('#voiceResults')==p.evaluate('spokenSnapshot()')
    assert '林岚' not in p.evaluate('lastAudio.text')
    say('听工作简报')
    assert p.evaluate('audioLog.length')==3
    click('停止播报')
    click('连续查 60 秒')
    p.evaluate("()=>{rec.abort=rec.stop=()=>{throw Error()}}")
    say('听工作简报')
    assert p.evaluate('audioLog.length')==3 and '未能确认听写已停止' in p.inner_text('#toolBody')
    assert not permit.is_checked() and p.get_by_role('button',name='连续查 60 秒').is_disabled()
    p.evaluate('rec.onend()')
    p.fill('#voiceText','今天安排')
    click('试查校对文字')
    click('播报结果')
    p.evaluate("lastAudio.onerror({type:'error'})")
    assert '不可用' in notice.inner_text()
    click('播报结果')
    click('关闭')
    p.wait_for_timeout(100)
    assert p.evaluate('calls.at(-1)')=='cancel'
    click('口述指令')
    p.get_by_text('本机语音检查',exact=True).click()
    p.fill('#voiceText','保留草稿')
    count=p.evaluate('audioLog.length')
    click('试播固定短句')
    assert p.evaluate('lastAudio.text')=='这是本机声音测试。'
    click('测试麦克风 10 秒')
    assert p.evaluate('calls.at(-2)')=='cancel'
    assert p.get_by_text('试播固定短句',exact=True).is_disabled()
    say('今天 安排。')
    assert '试说匹配' in p.inner_text('#voiceStatus')
    assert p.input_value('#voiceText')=='保留草稿' and not p.inner_text('#voiceResults')
    click('测试麦克风 10 秒')
    say('私密输入')
    assert '未匹配' in p.inner_text('#voiceStatus') and '私密输入' not in p.inner_text('#toolBody')
    click('测试麦克风 10 秒')
    click('停止试说')
    say('今天安排')
    assert '试说已取消' in p.inner_text('#voiceStatus')
    click('测试麦克风 10 秒')
    p.get_by_text('本机语音检查',exact=True).click()
    p.get_by_text('试说已取消。',exact=True).wait_for()
    assert p.evaluate('calls.at(-1)')=='abort'
    p.get_by_text('本机语音检查',exact=True).click()
    p.evaluate('''()=>{
      const timer=window.setTimeout;
      window.setTimeout=(fn,ms,...args)=>timer(fn,ms===10000?50:ms,...args);
    }''')
    click('测试麦克风 10 秒')
    p.get_by_text('试说结束，未收到完整短句。',exact=True).wait_for()
    assert p.evaluate('calls.at(-1)')=='abort'
    assert p.evaluate('audioLog.length')==count+1
    assert not errors,errors
    b.close()
    print('PASS simulated local synthesis, privacy, voice consent, cancel and late events')
