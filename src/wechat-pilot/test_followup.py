"""Acceptance tests for one buyer, two simultaneous orders. No external requests."""
import json
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

APP=Path(__file__).with_name("Secretary.html")
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=shutil.which('chromium'))
    context=browser.new_context(timezone_id='Australia/Brisbane')
    p=context.new_page()
    p.set_default_timeout(5000)
    p.route('https://pilot.test/',lambda r:r.fulfill(path=APP, content_type='text/html'))
    p.on('dialog',lambda d:d.accept())
    failures=[]
    p.on('pageerror',lambda e: failures.append(str(e)))
    p.on('request',lambda r: failures.append(r.url) if r.url!='https://pilot.test/' else None)
    def load():
        p.goto('https://pilot.test/')
        p.wait_for_selector('#status:not(:empty)')
    def submit(q):
        p.fill('section input',q)
        p.press('section input','Enter')
    def upload(data):
        p.locator('footer input[type=file]').set_input_files(dict(name='case.json',mimeType='application/json',buffer=json.dumps(data).encode()))
        p.wait_for_selector('#source:text("本地导入")')
    def save():
        p.click('#storage summary')
        p.click('#save')
        p.wait_for_selector('#source:text("自动保存")')
    def by_text(text):
        return p.locator('article').filter(has_text=text)
    def clickid(card,label):
        card.get_by_role('button',name=label,exact=True).click()
    load()
    data=[
        ['2026-12-11 08:00','商户甲','我','订单A 我明天发报价'],
        ['2026-12-11 09:00','商户甲','我','订单A 报价已发出'],
        ['2026-12-11 09:01','商户甲','对方','订单A 收到'],
        ['2026-12-11 09:02','商户甲','我','订单B 报价已发出'],
        ['2026-12-11 09:03','商户甲','对方','订单B 不考虑了'],
        ['2026-12-11 09:04','商户甲','对方','订单A 含运费吗？'],
        ['2026-12-11 09:05','商户甲','我','订单C 报价准备好了'],
        ['2026-12-11 09:06','商户甲','我','订单D 报价还未发送'],
        ['2026-12-11 09:07','商户甲','我','我明天发报价单。'],
        ['2026-12-11 09:08','商户甲','我','我下周一寄样。'],
        ['2026-12-11 09:09','商户甲','我','我在2026年2月30日发货。'],
    ]
    upload(data)
    save()
    submit('报价后续')
    assert p.locator('article').count()==2
    a,b=by_text('订单A 报价已发出'),by_text('订单B 报价已发出')
    assert '含运费' in a.inner_text() and '不考虑' not in a.inner_text()
    assert '拒绝或变更' in b.inner_text() and '核对归属' in b.inner_text()
    print('PASS: quotes separated, latest question, cancellation, unsent exclusions')
    submit('我的承诺')
    assert '推算 2026-12-12' in by_text('我明天发报价单').inner_text()
    assert '推算 2026-12-14' in by_text('下周一寄样').inner_text()
    assert '推算' not in by_text('2月30日').inner_text()
    print('PASS: relative dates, invalid dates')
    for i,msg in enumerate(['我明天发报价单','下周一寄样']):
        clickid(by_text(msg),'提醒我')
        p.click('#tomorrow')
        p.click('#schedule button')
        p.wait_for_selector(f'#pending:text("{i+1}")')
    clickid(by_text('我明天发报价单'),'标为处理完')
    p.wait_for_selector('#pending:text("1")')
    assert '已暂停' in p.inner_text('#agenda')
    load()
    assert p.inner_text('#pending')=='1'
    submit('已处理')
    clickid(by_text('我明天发报价单'),'撤销')
    p.wait_for_selector('#pending:text("2")')
    assert '已暂停' not in p.inner_text('#agenda')
    print('PASS: two orders at same time; one paused; restore after reload')
    assert not failures,failures
    load()
    data=[
        ['2026-12-10 08:00','商户甲','我','订单A 报价已发出 初版'],
        ['2026-12-10 08:01','商户甲','对方','订单A 能否再便宜点？'],
        ['2026-12-10 08:02','商户甲','我','订单A 报价已发出 修订版'],
        ['2026-12-10 08:03','商户甲','对方','订单A 包含运费吗？'],
        ['2026-12-10 08:04','商户甲','我','订单B 报价已发出'],
        ['2026-12-10 08:05','商户甲','对方','订单B 取消'],
        ['2026-12-10 08:06','商户甲','对方','订单B 谢谢'],
        ['2026-12-10 08:07','商户甲','我','订单C 报价已发出'],
        ['2026-12-10 08:08','商户甲','对方','订单C 和订单B 一起核实'],
    ]
    upload(data)
    p.wait_for_selector('#source:has-text("9 条消息")')
    submit('待回复')
    assert p.locator('article').count()==1 and '包含运费' in p.inner_text('#list')
    submit('报价后续')
    old=by_text('初版')
    assert '新版报价' in old.inner_text() and '包含运费' not in old.inner_text()
    assert '核对归属' in by_text('订单C 报价').inner_text()
    cancelled=by_text('订单B 报价')
    assert '拒绝或变更' in cancelled.inner_text() and '订单B 取消' in cancelled.inner_text()
    clickid(cancelled,'记录核实事项')
    assert p.input_value('#stage')=='需核实' and p.input_value('#project')=='B'
    assert not p.is_visible('#lossReason')
    p.select_option('#stage','未成交')
    p.select_option('#lossReason','交期')
    p.click('#workForm button[type=submit]')
    p.wait_for_selector('#list:has-text("未成交原因 · 交期")')
    save()
    load()
    today=p.evaluate("localStamp(new Date()).slice(0,10)")
    def report(n):
        submit('月报')
        p.fill('#day',today)
        p.dispatch_event('#day','change')
        assert '未成交事项 · '+str(n) in p.inner_text('#profile')
    report(1)
    p.get_by_text('未成交事项 · 1',exact=True).click()
    assert '交期 1' in p.inner_text('#profile')
    submit('事项')
    p.get_by_label('事项状态',exact=True).select_option('已结束')
    p.get_by_text('更新',exact=True).click()
    assert p.input_value('#lossReason')=='交期'
    p.select_option('#stage','进行中')
    p.click('#workForm button[type=submit]')
    p.wait_for_selector('#editWork',state='hidden')
    report(0)
    assert not failures,failures
    print('PASS: version boundaries, unanswered sibling order, cancellation, reason persistence and reopened monthly count')
    submit('报价后续')
    assert '待核实 3' in p.inner_text('#profile')
    p.get_by_text('旧版或已结束 1',exact=True).click()
    assert p.locator('article').count()==1 and '初版' in p.inner_text('#list')
    load()
    upload([['2026-12-01 08:00','甲','我','订单A 报价已发出'],
            ['2026-12-02 08:00','乙','我','订单B 报价已发出'],
            ['2026-12-05 08:00','丙','我','报价已发出']])
    p.wait_for_selector('#source:has-text("3 条消息")')
    submit('等回复的报价')
    assert p.locator('article').count()==2
    assert '已过 4 天' in p.locator('article').first.inner_text()
    assert '待核实 1' in p.inner_text('#profile')
    assert not failures,failures
    print('PASS: superseded version filter, unmatched reply bucket, oldest waiting first')
