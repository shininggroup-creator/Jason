"""Test multi-utterance controls with simulated local recognition only."""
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
    load()
    click('口述指令')
    p.wait_for_selector('#voiceStatus:has-text("不可用")')
    assert p.evaluate('calls')==[dict(langs=['zh-CN'],processLocally=True)]
    click('关闭')
    p.evaluate("window.state='available'")
    click('口述指令')
    result=p.locator('#voiceResults')
    status=p.locator('#voiceStatus')
    def start():
        click('连续查 60 秒')
        assert p.evaluate("rec.continuous && rec.processLocally && rec.lang==='zh-CN'")
    def say(*texts):
        p.evaluate("a=>rec.onresult({results:a.map(t=>({isFinal:true,0:{transcript:t}}))})",texts)
    p.fill('#voiceText','今天安排')
    click('试查校对文字')
    assert '工作事项' in result.inner_text()
    p.fill('#voiceText','')
    assert not result.inner_text()
    start()
    say('查人林岚。')
    say('查人林岚。','明天安排')
    assert result.locator('strong').count()==2 and '最近往来' in result.inner_text()
    say('查人林岚。','明天安排','帮我发送消息','停止。','查逾期')
    assert '未执行其他操作' in result.inner_text() and result.locator('strong').count()==2
    assert '已停止' in status.inner_text() and p.evaluate('calls.at(-1)')=='abort'
    say('迟到结果')
    assert '迟到结果' not in result.inner_text()
    start()
    say('查人小夏','查待办')
    assert '小夏' not in result.inner_text() and '精确匹配' in result.inner_text()
    click('校对这句')
    assert p.input_value('#voiceText')=='查待办'
    assert p.evaluate('calls.at(-1)')=='abort'
    start()
    say('查人验证码')
    assert '敏感' in status.inner_text() and not result.inner_text()
    start()
    say(*(['查待办']*10))
    assert result.locator('strong').count()==8 and '已完成 8 句' in status.inner_text()
    start()
    say('查待办')
    p.evaluate("Object.defineProperty(document,'hidden',{value:true,configurable:true});document.dispatchEvent(new Event('visibilitychange'))")
    assert '已隐藏' in status.inner_text() and not result.inner_text()
    p.evaluate("delete document.hidden")
    start()
    click('停止并校对')
    assert p.evaluate('calls.at(-1)')=='abort'
    assert p.inner_text('#pending')=='0' and not p.input_value('section input')
    p.evaluate("""()=>{const original=window.setTimeout;window.setTimeout=(f,n,...a)=>{
        if(n===60000)window.limitFn=f;
        return original(f,n,...a)
    }}""")
    start()
    p.evaluate("window.limitFn()")
    assert '已停止' in status.inner_text() and p.evaluate('calls.at(-1)')=='abort'
    assert not errors,errors
    b.close()
    print('PASS simulated multi-command, repeats, restricted actions, privacy, correction and stop')
