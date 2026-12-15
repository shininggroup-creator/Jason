"""Offline review routing, conflict handling and explicitly saved decision."""
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':375,'height':820},timezone_id='Australia/Brisbane')
    p.set_default_timeout(4000)
    url='https://pilot.test/'
    errors=[]
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('dialog',lambda d:d.accept())
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    def query(t):
        p.fill('section input',t)
        p.press('section input','Enter')
    def fill(t,v):
        p.get_by_label(t,exact=True).fill(v)
    query('多AI调度')
    fill('待评审方案','请提供验证码')
    click('生成评审分工')
    assert '移除' in p.inner_text('#toolBody')
    fill('待评审方案','合并客户查找入口')
    click('生成评审分工')
    ref=p.inner_text('#reviewRef').split()[-1]
    assert '合并客户查找入口' in p.get_by_label('Kimi 评审问题').input_value()
    assert '林岚' not in p.get_by_label('Codex 评审问题').input_value()
    def submit(*rows):
        fill('评审回执','\n'.join(rows))
        assert not p.inner_text('#reviewOpinions')
        click('核对意见')
        return p.inner_text('#reviewOpinions')
    a=ref+'|Kimi|支持|减少一次选择|待观察误点'
    b1=ref+'|Codex|反对|原有搜索可能失效|需复测'
    c=ref+'|Gemini|支持|旧入口点击少|需核实样本'
    for bad in [a,a.replace(ref,'wrong'),c.replace('Gemini','未知'),c.replace('旧入口点击少','密码'),c+'|extra']:
        assert '第 2 行未通过' in submit(a,bad)
    assert '未收到' in submit(a)
    assert '立场冲突' in submit(a,b1,c)
    choice=p.get_by_label('我的决定')
    assert '采纳' not in choice.locator('option').all_text_contents()
    assert '重复依据' in submit(a,a.replace('Kimi','Codex'),c)
    assert '采纳' not in choice.locator('option').all_text_contents()
    assert '立场相同' in submit(a,b1.replace('反对','支持'),c)
    assert '采纳' in choice.locator('option').all_text_contents()
    click('修改方案')
    p.get_by_label('评审类型').select_option('报价方案')
    click('生成评审分工')
    assert ref not in p.inner_text('#reviewRef')
    assert '第 1 行未通过' in submit(a)
    current=p.inner_text('#reviewRef').split()[-1]
    assert '立场冲突' in submit(a.replace(ref,current),b1.replace(ref,current).replace('Codex','DeepSeek'))
    click('核对决策草稿')
    assert '请填写脱敏' in p.inner_text('#reviewOpinions')
    fill('决定依据或下一步','先核实两项差异')
    click('核对决策草稿')
    assert p.input_value('#category')=='决策' and p.input_value('#stage')=='需核实'
    assert p.evaluate('workItems.length')==0
    assert 'Claude · 缺席' in p.input_value('#workNote') and '需复测' in p.input_value('#workNote')
    click('保存事项')
    p.wait_for_selector('#editWork',state='hidden')
    assert p.evaluate('workItems.length')==1
    assert not errors,errors
    b.close()
    print('PASS manual review routes, role validation, duplicate reasoning, conflict and draft')
