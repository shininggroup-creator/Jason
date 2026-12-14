"""Read-only local aliases in voice queries. No real speech required."""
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
    p.click('#settings summary')
    def save(alias,target):
        p.fill('#alias',alias)
        p.fill('#target',target)
        click('保存口令')
        p.wait_for_selector('#aliases:has-text("'+alias+' → '+target+'")')
    save('查漏','待回复')
    save('找客户甲','查人 林岚')
    save('计划','今天安排')
    save('收工检查','查漏')
    save('建任务','新建事项')
    save('发消息','发送消息')
    save('查亲友','查人 小夏')
    load()
    p.evaluate("window.state='available'")
    click('口述指令')
    p.get_by_text('可用口令和习惯说法',exact=True).click()
    helpbox=p.locator('#toolBody details').filter(has_text='可用口令和习惯说法')
    for s in ['查漏 → 待回复','找客户甲 → 查人 林岚','计划 → 今天安排']:
        assert s in helpbox.inner_text()
    for s in ['收工检查','建任务','发消息','查亲友']:
        assert s not in helpbox.inner_text()
    click('查漏 → 待回复')
    click('试查校对文字')
    out=p.locator('#voiceResults')
    assert '消息线索' in out.inner_text() and '待回复' in out.inner_text()
    def ask(q):return p.evaluate('q=>quickVoiceResult(q)',q)
    assert ask('秘书，查漏。')==ask('待回复')
    assert '工作事项' in ask('查待办')['result'] and '消息线索' in ask('待办')['result']
    assert ask('找客户甲')==ask('查人 林岚')
    for q in ['收工检查','建任务','发消息','查亲友']:
        assert 'spoken' not in ask(q)
    assert '最近往来' in ask('找客户甲')['result'] and '林岚' not in ask('找客户甲')['spoken']
    p.evaluate("""()=>{
      profiles.set('林岚',{group:'客户',muted:true,note:''});
      shortcuts.set('停止','待回复');
      shortcuts.set('查待办','新建事项');
    }""")
    p.evaluate('''()=>{
      rows=[{name:'乙',tags:[1,2,3]},{name:'乙',tags:[3]},{name:'丙',tags:[3],done:true},
            {name:'小夏',tags:[3]},{name:'林岚',tags:[3]},{name:'丁',tags:[3],payment:['风险']},
            {name:'戊',tags:[3],i:888}];ignored.add(888)
    }''')
    assert ask('查漏')['result']=='消息线索 2 条 · 涉及 1 位联系人'
    assert '1 条' in ask('查承诺')['result']
    assert 'spoken' not in ask('找客户甲')
    assert not p.evaluate("voiceAliasAllowed('听工作简报','待回复')")
    assert ask('停止')=={'stop':True}
    assert '工作事项' in ask('查待办')['result']
    click('连续查 60 秒')
    p.evaluate("""rec.onresult({results:['查漏','计划','建任务','停止'].map(t=>({isFinal:true,0:{transcript:t}}))})""")
    assert out.locator('strong').all_text_contents()==['待回复','今天安排']
    assert '不支持连续查询' in out.inner_text()
    assert not p.is_visible('#editWork') and p.evaluate('calls.at(-1)')=='abort'
    assert not errors,errors
    b.close()
    print('PASS alias persistence, opt-outs, message vs work, reserved controls and no command chaining')
