"""Cross-field contact lookup and photo suggestions without message leakage."""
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
      const data=Array.from({length:4723},(_,i)=>['2026-04-03 09:00','店铺'+i,'对方','无关往来']);
      data.push(['2026-04-02 08:00','南店','对方','只在往来中出现'],['2026-04-01 08:00','北店','对方','请核对']);
      initialize(data,false);
      const c=document.createElement('canvas');c.width=c.height=112;
      profiles.set('南店',{group:'客户',note:'深圳 包装 ABC',salutation:'王经理',photo:encodePhoto(c)});
      profiles.set('北店',{group:'供应商',note:'深圳 包装',salutation:'王经理'});
    }""")
    click('找人')
    click('大头像')
    q=p.get_by_label('搜索或输入口令')
    q.fill('深圳，王经理')
    p.wait_for_selector('.suggestPerson .face[data-photo]')
    assert p.locator('.suggestPerson').count()==2
    assert '只在往来' not in p.inner_text('#suggestions') and 'ABC' not in p.inner_text('#suggestions')
    q.press('Enter')
    assert p.locator('.gallery article').count()==2
    assert '王经理' in p.inner_text('#list')
    p.get_by_label('按头像筛选').select_option('yes')
    q.fill('王经理')
    assert p.locator('.suggestPerson').count()==1
    q.press('ArrowDown')
    q.press('Enter')
    assert '南店' in p.inner_text('#profile')
    click('返回找人')
    assert p.get_by_label('按头像筛选').input_value()=='yes'
    q.fill('只在往来中出现')
    assert not p.locator('.suggestPerson').count()
    q.press('Enter')
    assert '南店' in p.inner_text('#list')
    q.fill('找人 深圳 供应商 王经理')
    q.press('Enter')
    assert '北店' in p.inner_text('#list') and '南店' not in p.inner_text('#list')
    p.evaluate('beginWork()')
    p.fill('#party','客户 Ａｂｃ 包装')
    p.locator('#workIdentity .identityChoice').click()
    assert p.input_value('#party')=='南店'
    click('取消')
    click('微信单条')
    p.get_by_label('微信联系人代号',exact=True).fill('供应商 深圳')
    p.locator('#toolBody .identityChoice').click()
    assert p.get_by_label('微信联系人代号',exact=True).input_value()=='北店'
    assert p.evaluate("document.querySelector('#tool').scrollWidth<=document.querySelector('#tool').clientWidth")
    assert not errors,errors
    b.close()
