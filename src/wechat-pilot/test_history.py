"""Project change history across tasks, separated by contact and scope."""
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
    card=p.locator('#list article').filter(has_text='核对发货数量').first
    card.get_by_text('更新',exact=True).click()
    p.fill('#owner','助理乙')
    p.fill('#workNote','清点箱数')
    button('保存事项').click()
    card.get_by_text('完成事项').click()
    other=p.locator('#list article').filter(has_text='核对签收与差异').first
    other.locator('summary').first.click()
    other.get_by_text('项目变更').click()
    out=p.locator('#projectHistory')
    assert '共 3 项 · 已结束 1 项' in out.inner_text(),out.inner_text()
    assert '负责人我 → 助理乙' in out.inner_text()
    assert '已完成' in out.locator('article').first.inner_text()
    field('筛选变更').fill('清点箱数')
    assert out.locator('article').count()==1
    close()
    create('A','测试乙')
    create('AB','测试甲')
    create('A','')
    create('B','')
    p.evaluate("workItems.filter(w=>w.project==='B').forEach(w=>w.project='A')")
    query('项目变更 A')
    menu=field('选择工作项目')
    assert menu.locator('option').count()==4,menu.inner_text()
    for i in range(4):
        menu.select_option(index=i)
        assert '共 3 项' in out.inner_text()
        assert ('清点箱数' in out.inner_text())==('测试甲' in menu.locator('option:checked').inner_text())
    close()
    p.evaluate("""() => {
      profiles.set('测试乙',{group:'家人',note:''});
      const item=workItems.find(w=>w.party==='测试甲'&&w.project==='A'&&w.owner==='助理乙');
      item.log.push({time:Date.now(),text:'验证码示例'});
      workItems.push({...item,scope:'个人',log:[{time:Date.now(),text:'个人示例'}]});
    }""")
    query('项目变更 A')
    assert menu.locator('option').count()==3
    menu.select_option(value=p.evaluate("projectKey(workItems.find(w=>w.owner==='助理乙'))"))
    assert '敏感记录已隐藏' in out.inner_text() and '个人示例' not in out.inner_text()
    out.get_by_text('核对事项').first.click()
    p.fill('#party','测试丙')
    button('保存事项').click()
    query('项目变更 A')
    menu.select_option(value=p.evaluate("projectKey(workItems.find(w=>w.party==='测试丙'))"))
    assert '转入当前项目' in out.inner_text() and '清点箱数' not in out.inner_text()
    close()
    p.evaluate("workItems.find(w=>w.party==='测试丙').log.push(...Array.from({length:22},(_,i)=>({time:Date.now()+i,text:'点验步骤'+i})))")
    query('项目变更 A')
    menu.select_option(value=p.evaluate("projectKey(workItems.find(w=>w.party==='测试丙'))"))
    assert out.locator('article').count()==20 and '点验步骤21' in out.locator('article').first.inner_text()
    button('更多变更').click()
    assert out.locator('article').count()==23
    close()
    query('项目变更 不存在')
    assert '没有匹配' in p.inner_text('#toolBody')
    close()
    assert not errors,errors
    b.close()
