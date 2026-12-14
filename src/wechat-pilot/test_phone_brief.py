"""Local counts-only Siri file, without hardware claims."""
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
    p.evaluate("""()=>{
      const d=localStamp(new Date()).slice(0,10);
      window.exampleBrief={scope:'工作',subject:'秘密标题',party:'客户代号',stage:'待办',startAt:d+'T13:30',endAt:d+'T14:30'};
      workItems.splice(0,workItems.length,exampleBrief,...[{stage:'暂停'},{stage:'已完成'},{scope:'家庭'},{scope:'个人'}].map(x=>({...exampleBrief,...x})));
      profiles.set('家人代号',{group:'家人'});
      workItems.push({...exampleBrief,party:'家人代号'});
    }""")
    click('听取工作简报')
    assert '共1项' in p.inner_text('#toolBody')
    assert p.evaluate('tool.scrollWidth<=tool.clientWidth')
    p.evaluate('workItems.push({...exampleBrief})')
    click('下载播报稿')
    assert '请核对后重新下载' in p.inner_text('#toolBody')
    with p.expect_download() as event:click('下载播报稿')
    assert event.value.suggested_filename=='Brief.txt'
    text=event.value.path().read_text()
    assert '共2项' in text and '虚构演示' in text and '生成于' in text and '待回复' in text
    assert all(x not in text for x in ['秘密标题','客户代号','家人代号','pilot.test'])
    p.evaluate("""()=>{const d=localStamp(new Date()).slice(0,10);
      const t=spokenSnapshot(new Date(d+'T10:00'));
      if(!t.includes('13点30分')||t.split('13点30分').length!==2)throw Error('wrong time');
    }""")
    click('关闭')
    click('iPhone 快捷指令')
    click('听取工作简报')
    assert p.evaluate('actions.length')==0 and not errors and requests==[base],(errors,requests)
    b.close()
