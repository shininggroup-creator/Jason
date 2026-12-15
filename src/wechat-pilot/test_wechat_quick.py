"""Browser shortcut and paste-driven structured message preview."""
import json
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
    def paste(raw):
        p.get_by_label('微信文字',exact=True).evaluate("""(el,x)=>{
          el.value=x;el.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertFromPaste'}))
        }""",raw)
    p.locator('section input').first.focus()
    p.keyboard.press('Alt+Shift+w')
    assert not p.locator('#tool').is_visible()
    p.evaluate("document.activeElement.blur()")
    p.keyboard.press('Alt+Shift+w')
    p.wait_for_selector('#toolTitle:text("微信单条")')
    assert p.get_by_label('微信文字',exact=True).evaluate('x=>x===document.activeElement')
    raw='客户甲 2026-01-02 09:10:50\n确认规格\n样品两箱'
    paste(raw)
    click('采用消息头并预览')
    assert p.get_by_label('微信联系人代号',exact=True).input_value()=='客户甲'
    assert p.get_by_label('微信消息时间',exact=True).input_value()=='2026-01-02T09:10'
    click('确认导入这条消息')
    click('为此人追加微信')
    paste('客户乙 2026-01-02 09:11\n另一人')
    assert '代号不一致' in p.inner_text('#toolBody')
    paste('我 2026-01-02 09:11\n明天送到')
    click('采用消息头并预览')
    click('确认导入这条消息')
    assert p.evaluate('snapshotData().data[1]')==['2026-01-02 09:11','客户甲','我','明天送到']
    click('为此人追加微信')
    paste('追加样品')
    assert p.get_by_role('button',name='确认导入这条消息').is_visible()
    paste(raw+'\n我 2026-01-02 09:12\n第三条')
    assert not p.get_by_role('button',name='确认导入这条消息').count()
    click('转到多行核对')
    assert '新增 1 条' in p.inner_text('#notice') and p.evaluate('rows.length')==2
    assert not errors,errors
    b.close()
