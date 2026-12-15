"""Cross-midnight and elapsed work slots, consistent spoken and on-screen timing."""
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
    p.evaluate("""()=>{
      const a='2026-12-30T',d='2026-12-31T',n='2027-01-01T';
      const w=(startAt,endAt,stage='待办')=>({scope:'工作',subject:'项目样例',party:'示例甲',owner:'我',stage,startAt,endAt});
      workItems.splice(0,workItems.length,w(a+'23:00',d+'00:00'),w(a+'23:00',d+'10:07'),
        w(d+'09:00',d+'10:05'),w(d+'09:01',''),w(d+'10:30',n+'01:00'),
        w(d+'11:00',d+'12:00','暂停'),w(d+'11:00',d+'12:00','已完成'));
      dailyPlan(0);
    }""")
    assert p.locator('.dayItems .planItem').count()==4
    search=p.get_by_label('筛选当天安排')
    for phase in ['计划时段内','时段已过','未设结束时间','即将开始']:
        search.fill(phase)
        assert p.locator('.dayItems .planItem').count()==1
    click('听取工作简报')
    text=p.evaluate('spokenSnapshot()')
    assert '共4项，从当前分钟起有1项开始' in text
    assert '计划时段内1项，时段已过1项，已开始但未设结束时间1项' in text
    assert '最早结束于10点07分' in text and '项目样例' not in text and '示例甲' not in text
    assert p.evaluate("""t=>{
      const at=x=>readBriefText(t,new Date('2026-12-31T'+x)).ok;
      return at('10:06')&&!at('10:07');
    }""",text)
    assert p.evaluate("""t=>{
      try{readBriefText(t.replace('时段已过1项','时段已过2项'));return false}catch{return true}
    }""",text)
    assert p.evaluate(r"""t=>readBriefText(t.replace('未办结','未结束').split('\n').filter(l=>!l.startsWith('计划时段内')&&!l.startsWith('当前时段')).join('\n')).ok""",text)
    assert not errors,errors
    b.close()
