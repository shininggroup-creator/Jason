"""Check supplier availability at product level."""
import json
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':820})
    p.set_default_timeout(5000)
    errors=[]
    url='https://pilot.test/'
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
        p.locator('#toolBody').get_by_label(t,exact=True).fill(v)
    notes={'甲厂':'深圳 蓝盒停产、红盒仍在售','乙厂':'广州 蓝盒在售，蓝盒暂停供货',
           '丙厂':'深圳 已停业，红盒有货','丁厂':'深圳 蓝盒尚未停产','戊厂':'深圳 蓝盒在售，红盒停产',
           '己厂':'深圳 蓝盒、红盒均停产','庚厂':'深圳 蓝盒有货，待确认','辛厂':'深圳 蓝盒停产，恢复供应',
           '壬厂':'深圳 蓝盒无现货','癸厂':'深圳 不再供应蓝盒，红盒有货'}
    data=[['2026-12-03 08:00',name,'对方','收到'] for name in notes]
    p.locator('footer input').set_input_files(dict(name='test.json',mimeType='application/json',buffer=json.dumps(data).encode()))
    p.wait_for_selector('#source:has-text("10 位联系人")')
    p.evaluate("""obj=>{for(const [name,note] of Object.entries(obj))profiles.set(name,{group:'供应商',note});render()}""",notes)
    p.click('#newWork')
    p.fill('#subject','蓝盒采购')
    p.select_option('#category','采购')
    p.fill('#party','甲厂')
    click('保存事项')
    p.wait_for_selector('#editWork',state='hidden')
    query('找供应商 蓝盒')
    out=p.locator('#resourceList')
    def choices():
        return out.locator('article label').all_text_contents()
    assert choices()==['戊厂'],out.text_content()
    review=out.locator('#supplyReview')
    review.locator('summary').click()
    assert review.locator('button:visible').count()==5,review.inner_text()
    assert review.locator('input').count()==0
    for name in ['乙厂','丁厂','庚厂','辛厂','壬厂']:
        assert name in review.inner_text()
    for name in ['甲厂','丙厂','己厂','癸厂']:
        assert name not in out.text_content()
    p.get_by_label('戊厂',exact=True).check()
    fill('产品关键词','红盒')
    assert set(choices())=={'甲厂','癸厂'},out.text_content()
    assert not out.locator('input:checked').count()
    fill('产品关键词','蓝盒')
    fill('地区（可选）','广州')
    assert '0 位匹配' in out.inner_text()
    review.locator('summary').click()
    click('核对档案 · 乙厂')
    assert p.locator('#list').is_visible()
    assert not errors,errors
    b.close()
