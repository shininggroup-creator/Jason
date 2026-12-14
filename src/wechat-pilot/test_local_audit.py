"""Standalone local-only verifier, synthetic data only."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import shutil,json
from tools.build_audit import build
root=Path(__file__).resolve().parent
page=root/'WX1-Check.html'
assert page.read_text(encoding='utf8')==build()
sample=json.loads(next(line for line in (root/'docs/03-memory.md').read_text(encoding='utf8').splitlines() if line.startswith('    {')))
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':340,'height':680})
    p.set_default_timeout(5000)
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=page.as_uri() else None)
    p.set_content(build())
    assert p.is_disabled('#files')
    p=b.new_page(viewport={'width':340,'height':680})
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url))
    p.set_content(build().replace('location.protocol', "'file:'"))
    def select(numbers):
        p.set_input_files('#files',[dict(name=f'wx1-{i:04}.jsonl',mimeType='application/json',buffer=json.dumps(dict(sample,seq=n,msg_id='m'+str(n),text='私密模拟')).encode()) for i,n in enumerate(numbers,1)])
        p.click('#run')
        p.wait_for_selector('#run:enabled')
        assert '私密模拟' not in p.content()
        return p.inner_text('#summary')
    assert '缺少编号' in select([1])
    p.fill('#total','21')
    assert '差额 0' in select(range(21,0,-1))
    p.click('#compare summary')
    p.fill('#parts','1 0 20 1 0 0 0 0 0')
    assert '差额 文字 +1、图片 -1' in select(range(1,22))
    p.fill('#parts','1 0 20 0 0 0 0 0 0')
    assert '七类消息合计与导出总数不符' in select(range(1,22))
    p.fill('#parts','1 0 21 0 0 0 0 0 0')
    assert '会话与七类数量相符' in select(range(1,22))
    p.fill('#parts','')
    assert p.evaluate('document.body.scrollWidth<=innerWidth')
    assert '消息编号重复' in select([1]*21)
    p.fill('#expected','2')
    assert '序号间隔 1 处' in select([3,1])
    p.click('#clear')
    assert not p.inner_text('#summary') and not p.input_value('#files') and not p.input_value('#total')
    assert not errors,errors
    b.close()
