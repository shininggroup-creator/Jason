"""Exact per-person tasks, shared names, hidden mentions and safe export."""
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
      initialize(['南店','南店二部','北店','家人甲','暂停甲'].map(name=>['2026-04-01 08:00',name,'对方',name==='暂停甲'?'不要再联系':'请核对']),false);
      const c=document.createElement('canvas');c.width=c.height=112;
      profiles.set('南店',{group:'客户',note:'',salutation:'王经理',photo:encodePhoto(c)});
      profiles.set('南店二部',{group:'客户',note:'',salutation:'王经理'});
      profiles.set('家人甲',{group:'家人',note:''});
    }""")
    def profile(name):
        click('找人')
        p.locator('#list').get_by_role('button',name=name,exact=True).click()
    def save(subject):
        p.fill('#subject',subject)
        p.click('#workForm button[type=submit]')
        p.wait_for_selector('#editWork',state='hidden')
    for who,title in [('南店二部','二部寄样'),('北店','确认南店的协议'),('南店','核对规格')]:
        profile(who)
        click('为此人建事项')
        assert p.input_value('#party')==who
        if who=='南店':
            p.wait_for_selector('#workIdentity .face[data-photo]')
            assert '多人使用' in p.inner_text('#workIdentity')
        save(title)
        assert p.locator('#list article').count()==1
    click('返回档案')
    p.get_by_label('资源备注').fill('待修改')
    click('为此人建事项')
    assert not p.is_visible('#editWork') and '请先更新档案' in p.inner_text('#status')
    p.get_by_label('资源备注').fill('')
    click('关联事项 1')
    p.wait_for_selector('.personScope .face[data-photo]')
    assert p.locator('#list article').count()==1 and '核对规格' in p.inner_text('#list')
    with p.expect_download() as doc:click('导出表格')
    csv=doc.value.path().read_text(encoding='utf-8-sig')
    assert '核对规格' in csv and '二部' not in csv and '北店' not in csv
    p.get_by_label('事项状态').select_option(label='全部状态')
    assert p.locator('#list article').count()==1
    click('新建事项')
    assert p.input_value('#party')=='南店'
    save('确认样品')
    assert p.locator('#list article').count()==2
    click('全部联系人')
    assert p.locator('#list article').count()==4
    assert p.evaluate('workItems.every(x=>x.source===null)')
    profile('家人甲')
    click('为此人建事项')
    assert p.input_value('#scope')=='家庭'
    click('取消')
    profile('暂停甲')
    click('记内部事项')
    assert '暂不联系' in p.inner_text('#workWarning')
    assert p.evaluate("document.querySelector('#editWork').scrollWidth<=document.querySelector('#editWork').clientWidth")
    assert not errors,errors
    b.close()
