"""Shift remaining flow steps, protect other work and restore schedule."""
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
    def order(code,day='2096-02-28'):
        field('订单或项目代号').fill(code)
        field('第 0 天').fill(day)
    save=button('确认建立事项')
    def create(key,date):
        query('流程 交货验收')
        order(key,date)
        save.click()
        p.wait_for_selector('#tool',state='hidden')
    def card(s):
        return p.locator('#list article').filter(has_text='测试甲').filter(has_text=s)
    def schedule():
        return p.evaluate("workItems.filter(x=>x.project==='测试甲').map(w=>[w.subject,w.stage,w.startAt,w.endAt]).sort()")
    create('测试乙','2096-03-05')
    create('测试甲','2096-02-28')
    card('核对发货数量').get_by_text('完成事项').click()
    card('核对签收与差异').get_by_text('更新',exact=True).click()
    p.fill('#endAt','2096-02-29T12:00')
    button('保存事项').click()
    before=schedule()
    assert len(before)==3
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    def shift():
        card('核对签收与差异').get_by_text('从这步改期').click()
    shift()
    preview=p.locator('#shiftPreview')
    day=field('这一步改到哪天')
    commit=button('确认整组改期')
    assert commit.is_disabled()
    assert '已完成，保持原样' in preview.inner_text()
    day.fill('2096-03-06')
    assert '存在时间冲突' in p.inner_text('#toolBody') and commit.is_disabled()
    assert schedule()==before
    button('预览下一可用日 2096-03-07').click()
    assert day.input_value()=='2096-03-07' and schedule()==before
    day.fill('2096-03-01')
    assert '2096-03-01 12:00' in preview.inner_text()
    assert '2096-03-03 14:00' in preview.inner_text()
    close()
    assert schedule()==before
    shift()
    day.fill('2096-03-01')
    commit.click()
    undo=button('撤销上次改期')
    undo.wait_for()
    changed=schedule()
    assert ['核对发货数量','已完成','2096-02-28T09:00',''] in changed
    assert ['核对签收与差异','待处理','2096-03-01T11:00','2096-03-01T12:00'] in changed
    assert ['回访使用情况','待处理','2096-03-03T14:00',''] in changed
    undo.click()
    button('确认撤销改期').click()
    p.wait_for_selector('#tool',state='hidden')
    assert schedule()==before
    assert p.evaluate("workItems.filter(w=>w.log.at(-1).text.includes('撤销改期')).length")==2
    shift()
    day.fill('2096-03-01')
    commit.click()
    undo.wait_for()
    card('回访使用情况').get_by_text('完成事项').click()
    undo.wait_for(state='hidden')
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    assert ['回访使用情况','已完成','2096-03-03T14:00',''] in schedule()
    assert p.evaluate("workItems.filter(w=>w.project==='测试乙').every(w=>w.log.length===1)")
    query('查项目 测试甲')
    shift()
    assert day.input_value()=='2096-03-01'
    assert p.evaluate("""()=>{
      const w=workItems.find(w=>w.subject==='核对签收与差异'&&w.project==='测试甲');
      return !checkWork({...w,flowId:42},rows.length)&&moveStamp('2096-12-31T23:10',1)==='2097-01-01T23:10';
    }""")
    assert p.evaluate("""()=>{
      const actual=workItems.find(w=>w.subject==='核对签收与差异'&&w.project==='测试甲');
      const w={...actual,goalId:newId()};
      const source=workItems;
      try{
       workItems=[w];
       return shiftConflict([[w,{...w,startAt:'2097-01-01T11:00',endAt:''}]]).includes('跨年');
      }finally{workItems=source}
    }""")
    assert not errors,errors
    b.close()
print('PASS flow shift, conflict protection, completed rows, duration, cancellation, undo, stale guard and reload')
