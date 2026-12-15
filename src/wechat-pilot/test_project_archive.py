"""Automatic local project archive and reopening."""
import secrets
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    errors=[]
    def page():
        p=b.new_context(viewport={'width':320,'height':860},timezone_id="Australia/Brisbane").new_page()
        p.route('https://pilot.test/',lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
        p.set_default_timeout(3500)
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.on('request',lambda r:errors.append(r.url) if r.url!='https://pilot.test/' else None)
        p.on('dialog',lambda d:d.accept())
        p.goto('https://pilot.test/')
        p.wait_for_selector('#status:not(:empty)')
        return p
    p=page()
    def query(q):
        p.fill("section input",q)
        p.press("section input","Enter")
    def close():
        assert p.evaluate('document.querySelector("#tool").scrollWidth<=document.querySelector("#tool").clientWidth')
        p.click('#toolClose')
        p.wait_for_selector('#toolBody:empty',state='attached')
    def button(s):
        return p.get_by_role('button',name=s,exact=True)
    def field(s):
        return p.get_by_label(s,exact=True)
    def create(code,who):
        query('流程 交货验收')
        field('订单或项目代号').fill(code)
        field('联系人代号（选填）').fill(who)
        field('第 0 天').fill('2096-03-%02d'%(1+p.evaluate('workItems.length')*2))
        button('确认建立事项').click()
        p.wait_for_selector('#tool',state='hidden')
    create('A','测试甲')
    create('A','测试乙')
    create('AB','测试甲')
    p.evaluate("""() => {
      for(const w of workItems)if(w.party==='测试甲')w.stage='已完成';
      workItems.find(w=>w.party==='测试甲'&&w.project==='A').stage='未成交';
      const items=workItems.filter(w=>w.party==='测试乙');
      items[0].stage='已完成';
      items[1].stage='暂停';
      items[2].startAt='2022-01-01T10:00';
      items[2].subject='检查签收';
    }""")
    query('项目归档 A')
    out=p.locator('#projectArchive')
    assert '已归档 1 · 待收尾 1' in out.inner_text(),out.inner_text()
    assert '逾期 1 · 暂停 1' in out.locator('article').first.inner_text()
    assert '已完成 2 · 未成交 1' in out.inner_text()
    field('项目状态').select_option('已归档')
    assert '测试乙' not in out.inner_text()
    button('查看项目变更').click()
    assert '已结束 3 项' in p.inner_text('#projectHistory')
    button('项目归档').click()
    field('按完整联系人代号筛选').fill('测试')
    assert out.locator('article').count()==0
    field('按完整联系人代号筛选').fill('测试乙')
    button('核对未结束事项').click()
    assert p.input_value('#subject')=='检查签收'
    p.select_option('#stage','已完成')
    button('保存事项').click()
    p.wait_for_selector('#editWork',state='hidden')
    query('项目归档 A')
    assert '未结束 1 · 逾期 0 · 暂停 1' in out.inner_text()
    close()
    p.evaluate("""() => {
      profiles.set('测试乙',{group:'朋友',note:''});
      const w=workItems.find(w=>w.party==='测试甲'&&w.project==='A');
      w.stage='需核实';
      for(let i=0;i<16;i++)workItems.push({...w,id:'demo'+i,project:'X'+i});
    }""")
    query('项目归档 A')
    assert '测试乙' not in out.inner_text() and '已归档 0 · 待收尾 1' in out.inner_text()
    close()
    query('项目归档')
    assert out.locator('article').count()==15
    button('更多项目').click()
    assert out.locator('article').count()==18
    close()
    assert not errors,errors
    print('PASS closed, reopened, paused, same-code isolation, action, visibility and pagination')
    b.close()
