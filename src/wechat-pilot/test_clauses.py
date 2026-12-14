"""Contract comparison on narrow screens, line references and safe handoff."""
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
    query('核对两版条款')
    report=p.locator('#clauseReport')
    left,right=p.locator('#toolBody textarea').all()
    def compare(a,b):
        left.fill(a)
        right.fill(b)
        p.get_by_text('比较条款',exact=True).click()
        return report.inner_text()
    assert '请先填写' in compare('','交付')
    assert '逐行一致' in compare(' 交期 10 天\n\n','交期 10 天')
    assert '顺序变化' in compare('保修\n交期 1 天','交期 1 天\n保修')
    result=compare('单价 5 元\n单价 8 元','单价 8 元\n单价 6 元')
    assert '数值待核对 0 组' in result and '新版独有 第 2 行' in result
    assert '数值待核对 0 组' in compare('批号 A123','批号 A456')
    result=compare('\n'.join('旧条款'+str(i) for i in range(65)),'<script>error()</script>')
    assert report.locator('article').count()==20
    for i in range(3):
        p.get_by_text('继续查看差异').click()
    assert report.locator('article').count()==66 and '第 65 行' in report.inner_text()
    assert not report.locator('script').count()
    a='总价 AUD 1,200.50\n\n预付款 30%，交期 10 个工作日，保修 2 年\n到期 2027-03-01\n免运费'
    changed='到期 2027-03-02\n免运费\n总价 USD 1,199.90\n预付款 40%，交期 12 天，保修 2 年'
    result=compare(a,changed)
    assert '数值待核对 3 组' in result and '原版独有 0 行' in result,result
    assert report.locator('mark').all_text_contents()==['AUD 1,200.50','USD 1,199.90','30%','10 个工作日','40%','12 天','2027-03-01','2027-03-02']
    assert p.evaluate('document.querySelector("#tool").scrollWidth<=document.querySelector("#tool").clientWidth')
    right.fill('改版')
    assert not report.inner_text()
    compare(a,changed)
    p.get_by_text('选入待办').nth(1).click()
    p.get_by_text('选入待办').last.click()
    p.get_by_text('取消选择').last.click()
    p.get_by_text('选入待办').first.click()
    p.get_by_text('建核对待办 · 2 处').click()
    assert p.input_value('#stage')=='需核实'
    assert '原版第 3 行、新版第 4 行' in p.input_value('#workNote')
    assert '原版第 1 行、新版第 3 行' in p.input_value('#workNote')
    assert '原版第 4 行' not in p.input_value('#workNote')
    assert '预付款' not in p.input_value('#workNote')
    p.get_by_text('保存事项',exact=True).click()
    p.wait_for_selector('#list:has-text("核对合同")')
    assert not errors,errors
    b.close()
print('PASS unique date, amount, period, rate, duplicate, reordered lines, pagination, stale input and safe handoff')
