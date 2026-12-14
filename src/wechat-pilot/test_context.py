"""Adjacent synthetic payment signals, attribution, date and dismissed cues."""
import json
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':860})
    p.set_default_timeout(4000)
    url='https://pilot.test/'
    errors=[]
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('dialog',lambda d:d.accept())
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    data=[]
    def thread(name,*messages):
        for i,m in enumerate(messages):
            data.append(['2026-12-02 09:%02d'%i,name,'我' if m.startswith('>') else '对方',m.lstrip('>')])
    thread('甲','请付款，标记甲','马上，标记乙','别打电话')
    thread('乙','请付款')
    thread('丙','马上')
    thread('丁','订单A 请付款','订单B 立即')
    thread('戊','付款','>收到了','马上')
    thread('己','转账','立即发货')
    thread('庚','已打款','尽快')
    thread('辛','请付款','立即','再汇款')
    thread('壬','紧急','请安排汇款')
    thread('癸','订单K 更换收款账户','订单K 不要打电话')
    thread('子','订单A 订单B 付款','马上')
    thread('丑','付款','改天再说','立即')
    thread('寅','付款','不要马上')
    data.extend([
        ['2026-12-02 10:00','卯','对方','汇款'],
        ['2026-12-02 10:11','卯','对方','赶紧'],
        ['2026-12-02 23:59','辰','对方','汇款'],
        ['2026-12-03 00:00','辰','对方','马上'],
        ['2026-12-03 11:00','巳','对方','请付款'],
        ['2026-12-03 11:10','巳','对方','请保密']])
    p.locator('footer input').set_input_files(dict(name='sample.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("16 位联系人")')
    def matches():
        return p.evaluate("rows.filter(r=>r.payment.length).map(r=>r.name).sort()")
    assert set(matches())==set('甲壬癸巳'),matches()
    p.fill('#day','2026-12-02')
    assert '标记甲' not in p.inner_text('#list')
    def button(s):
        return p.get_by_role('button',name=s,exact=True)
    button('付款与安全核对 3 条').click()
    out=p.locator('#paymentList')
    assert '标记' not in out.inner_text()
    card=out.locator('article').filter(has=p.get_by_text('2026-12-02 09:00 · #1',exact=True))
    assert '09:01 · #2' in card.inner_text() and '09:02 · #3' in card.inner_text()
    card.get_by_text('建立核实待办').click()
    assert '标记' not in p.input_value('#workNote') and '相邻消息' in p.input_value('#workNote')
    p.click('#cancelWork')
    for i in [2,3]:
        p.fill('section input','付款核对')
        p.press('section input','Enter')
        card.locator('summary').click()
        button('忽略整条 #'+str(i)).click()
        p.locator('#toolClose').click()
        p.wait_for_selector('#toolBody:empty',state='attached')
        if i==2:
            assert p.evaluate("rows.find(r=>r.i===0).payment")==['要求保密或跳过核实']
    assert '甲' not in matches()
    p.evaluate("dismiss(rows.find(r=>r.i===1))")
    assert '甲' in matches()
    p.evaluate("toggleMark(rows.find(r=>r.i===0))")
    button('付款与安全核对 2 条').wait_for()
    p.click('#storage summary')
    p.click('#save')
    p.wait_for_selector('#source:text("自动保存")')
    p.reload()
    p.wait_for_selector('#source:text("自动保存")')
    assert p.evaluate("rows.find(r=>r.i===0).payment")==['催促付款']
    p.fill('section input','已处理')
    p.press('section input','Enter')
    p.locator('#list').get_by_text('撤销',exact=True).click()
    p.locator('#list').get_by_text('撤销',exact=True).wait_for(state='hidden')
    p.fill('section input','付款核对')
    p.press('section input','Enter')
    assert out.locator('article').count()==4
    assert not errors,errors
    b.close()
print('PASS adjacent request, reverse order, ambiguity, negation, intervening reply, cutoff, masking, ignore and restore')
