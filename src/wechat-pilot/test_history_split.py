"""Manual historical split, alias conflicts, links, batch progress and undo."""
import base64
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
      const data=Array.from({length:25},(_,i)=>['2026-04-02 10:00','原店','对方','纸盒第'+i+'件']);
      data.push(['2026-04-03 10:00','邻店','对方','询价']);
      initialize(data,false);
      profiles.set('原店',{group:'客户',note:'旧资料'});
      restoreBatch(data,{start:0,fresh:data,reviewed:new Set(['邻店','原店']),anchor:'原店'});
      reminders=[{link:dataset+'/24',time:Date.now()+999999,task:'备货',id:newId()}];
      select(5,'原店',true)
    }""")
    def begin():
        click('拆分同名记录')
        assert '关联提醒' in p.inner_text('#toolBody')
        assert p.locator('#toolBody input[type=checkbox]').first.is_disabled()
        click('下一页')
        p.locator('#toolBody input[type=checkbox]').last.check()
        click('上一页')
        p.locator('#toolBody input[type=checkbox]').nth(1).check()
        p.get_by_label('筛选原记录').fill('不存在')
        p.get_by_label('拆分到新代号').fill('邻店')
        click('预览拆分')
        assert '未被占用' in p.inner_text('#toolBody')
        p.get_by_label('拆分到新代号').fill('北店')
        click('预览拆分')
        assert p.locator('.splitPreview p').count()==2
        assert p.evaluate("document.querySelector('#tool').scrollWidth<=document.querySelector('#tool').clientWidth")
        click('确认拆分到临时副本')
        assert '已拆分到临时副本' in p.inner_text('#toolTitle'),p.inner_text('#toolBody')[-200:]
        assert p.evaluate("""contacts.get('北店').length===2&&contacts.get('原店').length===23&&profile('原店').note==='旧资料'&&!profile('北店').note&&
          byRow.get(reminders[0].link).name==='原店'&&lastBatch.reviewed.size===1&&lastBatch.reviewed.has('邻店')&&dirty&&!active""")
    begin()
    click('立即撤回拆分')
    assert p.evaluate("!contacts.has('北店')&&contacts.get('原店').length===25&&lastBatch.reviewed.size===2&&!dirty")
    p.evaluate("document.querySelector('#task').value='提醒草稿'")
    click('拆分同名记录')
    assert '提醒草稿' in p.inner_text('#toolBody') and p.input_value('#task')=='提醒草稿'
    click('关闭')
    p.evaluate("document.querySelector('#task').value=''")
    p.evaluate("saveSample()")
    assert p.evaluate("active")
    begin()
    assert p.evaluate("snapshot.data[0][1]==='原店'")
    click('立即撤回拆分')
    assert p.evaluate("active&&!dirty&&contacts.get('原店').length===25")
    begin()
    click('查看新档案')
    assert p.evaluate("term==='北店'&&snapshotData().data[0][1]==='北店'&&snapshotData().data[23][1]==='北店'")
    p.evaluate("profiles.set('北店',{group:'客户',note:'',muted:true});render()")
    click('拆分同名记录')
    assert '已暂停联系' in p.inner_text('#toolBody')
    assert not errors,errors
    b.close()
