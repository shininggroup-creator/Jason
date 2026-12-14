"""Project drill-down must not match other clients, scopes or longer order codes."""
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':800})
    p.set_default_timeout(4000)
    url='https://pilot.test/'
    errors=[]
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('dialog',lambda d:d.accept())
    p.add_init_script("""Object.defineProperty(navigator,'clipboard',{value:{readText(){throw Error('unexpected read')}}})""")
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    p.evaluate("""()=>{
      initialize(['南店','北店'].map(name=>['2026-04-01 08:00',name,'对方','请核对']),false);
      const c=document.createElement('canvas');c.width=c.height=112;
      profiles.set('南店',{group:'客户',note:'',photo:encodePhoto(c)});
      workItems=[
        ['核对规格','南店','A','工作'],['已寄样','南店','A','工作'],['交货','北店','A','工作'],
        ['编号较长','南店','AB','工作'],['个人事项','南店','A','个人'],['提到 A','南店','B','工作'],
        ['甲流程','','A','工作','x'],['甲下一步','','A','工作','x'],['乙流程','','A','工作','y'],
        ['独立甲','','A','工作'],['独立乙','','A','工作']
      ].map(([subject,party,project,scope,flowId],i)=>({subject,party,project,scope,flowId,
        id:newId(),source:null,category:'待办',stage:i===1?'已完成':'待处理',owner:'我',workNote:'',
        startAt:'',endAt:'',urgency:'普通',repeatCycle:'不重复',log:[]}));
      enterWork('规格')
    }""")
    def drill(subject):
        p.locator('#list article').filter(has_text=subject).get_by_role('button',name='同项目',exact=True).click()
    def names():
        return set(p.locator('#list article strong').all_text_contents())
    drill('核对规格')
    p.wait_for_selector('.personScope .face[data-photo]')
    assert names()=={'核对规格','已寄样'},names()
    assert p.get_by_label('事项范围',exact=True).is_disabled()
    with p.expect_download() as file: click('导出表格')
    text=file.value.path().read_text(encoding='utf-8-sig')
    assert '核对规格' in text and '已寄样' in text
    assert all(s not in text for s in ['北店','个人事项','编号较长','提到 A','独立甲'])
    click('新建事项')
    assert p.input_value('#project')=='A' and p.input_value('#party')=='南店'
    p.fill('#subject','确认包装')
    click('保存事项')
    p.wait_for_selector('#editWork',state='hidden')
    assert names()=={'核对规格','确认包装'},names()
    click('返回原列表')
    assert names()=={'核对规格'} and p.get_by_label('事项关键词').input_value()=='规格'
    p.evaluate('enterWork()')
    drill('甲流程')
    assert names()=={'甲流程','甲下一步'}
    click('返回原列表')
    drill('独立乙')
    assert names()=={'独立乙'}
    click('返回原列表')
    drill('个人事项')
    assert names()=={'个人事项'}
    assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
    assert not errors,errors
    b.close()
