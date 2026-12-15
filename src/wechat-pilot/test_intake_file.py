"""Validate local TXT intake, exact example, encoding, aborts and race protection."""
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
    allow=True; p.on('dialog',lambda d:d.accept() if allow else d.dismiss())
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    def query(t):
        p.fill('section input',t)
        p.press('section input','Enter')
    p.click('#paste')
    original=p.evaluate("JSON.stringify(rows)")
    text=p.locator('#conversation')
    picker=p.locator('#intakeFile')
    def choose(data,name='local.txt'):
        picker.set_input_files(dict(name=name,mimeType='text/plain',buffer=data))
    def notice(line):
        p.wait_for_selector('#notice:has-text("'+line+'")')
        assert 'local.txt' not in p.inner_text('#notice')
    with p.expect_download() as dl:
        click('下载格式示例')
    sample=dl.value.path().read_bytes()
    assert '示例甲' in sample.decode('utf-8-sig')
    choose(sample)
    notice('新增 2 条')
    assert p.evaluate('JSON.stringify(rows)')==original
    assert p.evaluate('document.querySelector("#intake").scrollWidth<=document.querySelector("#intake").clientWidth')
    previous=text.input_value()
    allow=False
    choose(sample)
    notice('未加入文件')
    assert text.input_value()==previous and p.is_disabled('#acceptText')
    allow=True
    for raw,msg in [(b'','非空'),(b'X'*800001,'800 KB'),(b'\xff\x01','编码不支持'),(b'abc\0abc','异常字符'),(b'A'*200001,'20 万字符')]:
        choose(raw)
        notice(msg)
        assert text.input_value()==previous and p.is_disabled('#acceptText')
    choose(sample,'other.csv')
    notice('只接受')
    choose(sample,'again.TXT')
    notice('跳过 2 条')
    click('确认导入')
    p.wait_for_selector('#intake',state='hidden')
    assert p.evaluate('rows.length')==2
    p.click('#paste')
    choose(sample)
    notice('新增 0 条')
    assert p.is_disabled('#acceptText')
    for enc,bom in [('utf-16le',b'\xff\xfe'),('utf-16be',b'\xfe\xff')]:
        text.fill('')
        choose(bom+'2026年12月1日 下午1：30 示例甲：核对订单\r我：收到'.encode(enc))
        notice(enc.upper())
        assert '新增 2 条' in p.inner_text('#notice')
    text.fill('')
    choose('甲：开始\n没有冒号'.encode())
    notice('1 行需修正')
    assert text.input_value().endswith('没有冒号') and p.is_disabled('#acceptText')
    p.evaluate("""()=>{
      const read=File.prototype.arrayBuffer;
      File.prototype.arrayBuffer=function(){
       if(this.name!=='slow.txt')return read.call(this);
       return new Promise(resolve=>{window.release=()=>resolve(read.call(this))})
      }
    }""")
    text.fill('')
    choose(sample,'slow.txt')
    notice('正在本机')
    text.fill('甲：新内容')
    p.evaluate('async()=>{await release();await new Promise(r=>setTimeout(r,50))}')
    assert text.input_value()=='甲：新内容' and p.is_disabled('#acceptText')
    text.fill('')
    choose(sample,'slow.txt')
    choose('乙：替换文件'.encode())
    notice('新增 1 条')
    p.evaluate('async()=>{await release();await new Promise(r=>setTimeout(r,50))}')
    assert text.input_value()=='乙：替换文件'
    p.evaluate('pauseScreen()')
    p.click('#resume')
    notice('重新预览')
    assert p.is_disabled('#acceptText')
    text.fill('')
    choose(sample,'slow.txt')
    p.click('#cancelText')
    p.wait_for_selector('#intake',state='hidden')
    p.evaluate('async()=>{await release();await new Promise(r=>setTimeout(r,50))}')
    assert not text.input_value() and p.evaluate('rows.length')==2
    assert not errors,errors
    print('PASS local text demo, BOM, invalid files, duplicate append, edit, second file, pause and close')
    b.close()
