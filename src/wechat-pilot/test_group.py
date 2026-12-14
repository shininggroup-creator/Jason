"""Review long group discussion with owner checks and context invalidation."""
import secrets
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    errors=[]
    def page():
        p=b.new_page(viewport={'width':320,'height':860},timezone_id="Australia/Brisbane")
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
    def click(name):
        p.get_by_role('button',name=name,exact=True).click()
    query('整理群聊')
    src=p.locator('#toolBody textarea')
    nick=p.locator('#toolBody input')
    nick.fill('小林')
    original=['甲：决定周六交货','乙：我明天寄样','丙：@小林总 收到','丁：@小林 请核对交期','甲：尾款需要对账']
    src.fill('\n'.join(original+['乙：什么时候发货？']*88))
    click('整理线索')
    assert '第 1 行' in p.inner_text('#toolBody details')
    assert '第 1 行' not in p.inner_text('#toolBody article:first-of-type')
    click('问题 88')
    click('下一页')
    assert '第 13–24 条' in p.inner_text('#toolBody')
    click('上一页')
    click('风险 1')
    assert '尾款' in p.inner_text('#toolBody article')
    click('提及 1')
    assert '小林总' not in p.inner_text('#toolBody article')
    click('决定或变更 1')
    assert '第 1 行' in p.inner_text('#toolBody article')
    click('行动 3')
    p.get_by_text('转为团队任务').last.click()
    assert p.input_value('#owner')=='乙' and p.input_value('#workNote')==original[1]
    assert p.input_value('#startAt')==''
    click('保存事项')
    p.wait_for_selector('#editWork',state='hidden')
    assert p.evaluate("workItems.filter(w=>w.owner==='乙'&&w.category==='团队任务').length")==1
    query('整理群聊')
    src.fill('甲：我负责发货\n乙：请取消安排\n甲：我们明天寄样\n乙：我明天发货吗？')
    click('整理线索')
    assert '待核实' in p.inner_text('#toolBody article')
    nick.fill('甲')
    assert not p.locator('#toolBody article').count()
    click('整理线索')
    click('行动 2')
    assert '负责人建议 · 我。' in p.locator('#toolBody article').last.inner_text()
    click('决定或变更 1')
    assert '待核实' in p.inner_text('#toolBody article')
    src.fill('甲：请核对')
    assert not p.locator('#toolBody article').count()
    click('整理线索')
    close()
    assert not errors,errors
    print('PASS group summary, older change, pagination, exact mention, owner review and stale inputs')
    b.close()
