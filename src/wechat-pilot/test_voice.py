"""Test actual text commands and simulated browser events, not acoustic accuracy."""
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
    load()
    for q in ['今天早上九点提醒我核对','明天三点提醒我查库存','明天25:10提醒我核实','明天七点或八点提醒我开会','明天下午三点七十分提醒我查订单','明天上午八点提醒我后天上午九点开会']:
        assert p.evaluate('q=>spokenReminder(q)',q) is None,q
    for q,stamp in [('提醒我明晚八点核价','2027-01-01T20:00'),('后天14:05提醒我核价','2027-01-02T14:05'),('明早九点零五分提醒我核价','2027-01-01T09:05')]:
        assert p.evaluate('q=>spokenReminder(q)',q)==dict(time=stamp,task='核价'),q
    p.evaluate("window.SpeechRecognition=class {};window.webkitSpeechRecognition=undefined")
    click('口述指令')
    assert p.get_by_text('开始口述',exact=True).is_disabled()
    assert '未启用在线' in p.inner_text('#voiceStatus')
    p.fill('#voiceText','明天下午三点半提醒我核对报价。')
    click('填入查询框')
    assert p.input_value('#task')==''
    click('查询')
    assert p.input_value('#when')=='2027-01-01T15:30' and p.input_value('#task')=='核对报价'
    assert p.inner_text('#pending')=='0'
    click('添加提醒')
    p.wait_for_selector('#pending:has-text("1")')
    p.add_init_script("""window.calls=[];window.state='downloadable';
    window.SpeechRecognition=class {
      static async available(o){calls.push(o);return window.state}
      get processLocally(){return this.local}
      set processLocally(v){this.local=v}
      start(){window.rec=this;calls.push([this.local,this.lang]);this.onstart()}
      abort(){calls.push('abort')}
      stop(){this.onend()}
    }""")
    load()
    click('口述指令')
    p.wait_for_selector('#voiceStatus:has-text("不可用")')
    assert p.evaluate('calls')==[dict(langs=['zh-CN'],processLocally=True)]
    p.get_by_text('本机语音检查',exact=True).click()
    assert '缺少本机中文识别包' in p.inner_text('#toolBody')
    p.evaluate('''()=>{
      window.originalCheck=SpeechRecognition.available;
      SpeechRecognition.available=()=>new Promise(resolve=>window.delayed=resolve);
      window.SpeechSynthesisUtterance=class {};
      window.localVoices=[{lang:'zh-CN',localService:false}];
      Object.defineProperty(window,'speechSynthesis',{value:{getVoices:()=>localVoices}});
    }''')
    click('重新检查语音')
    assert '朗读未检测到' in p.inner_text('#voiceAbility')
    p.evaluate('''()=>{
      localVoices.push({lang:'zh-CN',localService:true});
      SpeechRecognition.available=originalCheck;window.state='available';
    }''')
    click('重新检查语音')
    p.evaluate("delayed('unavailable')")
    assert '听写已就绪 · 朗读已检测到' in p.inner_text('#voiceAbility')
    assert p.evaluate('calls.length===2 && !window.rec')
    p.evaluate('''()=>{
      SpeechRecognition.available=()=>new Promise(resolve=>window.delayed=resolve);
      const timer=window.setTimeout;
      window.setTimeout=(fn,ms,...args)=>timer(fn,ms===5000?10:ms,...args);
    }''')
    click('重新检查语音')
    p.get_by_text('听写检查超时',exact=False).wait_for()
    p.evaluate("delayed('available')")
    assert p.get_by_text('开始口述',exact=True).is_disabled()
    p.evaluate("()=>{SpeechRecognition.available=originalCheck}")
    click('关闭')
    p.evaluate("window.state='available'")
    click('口述指令')
    click('开始口述')
    assert p.evaluate('calls.at(-1)')==[True,'zh-CN']
    assert p.get_by_text('重新检查语音',exact=True).is_disabled()
    p.evaluate("rec.onresult({results:[{isFinal:true,0:{transcript:'查人 林岚'}}]})")
    assert p.input_value('#voiceText')=='查人 林岚' and p.input_value('section input')==''
    assert p.evaluate('calls.at(-1)')=='abort'
    click('开始口述')
    p.evaluate("window.late=rec;rec.onerror()")
    p.evaluate("late.onresult({results:[{isFinal:true,0:{transcript:'错误结果'}}]})")
    assert p.input_value('#voiceText')=='查人 林岚'
    click('开始口述')
    click('停止并校对')
    assert '录音结束' in p.inner_text('#voiceStatus')
    click('开始口述')
    click('关闭')
    p.wait_for_timeout(80)
    assert p.evaluate('calls.at(-1)')=='abort'
    click('口述指令')
    assert p.input_value('#voiceText')==''
    assert not errors,errors
    b.close()
print('PASS spoken reminder grammar, year rollover, manual confirmation and simulated local-only speech controls')
