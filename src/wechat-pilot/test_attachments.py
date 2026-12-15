"""User-initiated local search on fabricated attachments without uploading files."""
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':375,'height':812})
    p.set_default_timeout(5000)
    url='https://pilot.test/'
    errors=[]
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('dialog',lambda d:d.accept())
    p.add_init_script("""window.reads=0;const read=File.prototype.arrayBuffer;
        File.prototype.arrayBuffer=async function(){
           window.reads++;
           if(this.name==='slow.txt')await new Promise(r=>setTimeout(r,500));
           return read.call(this)
        }""")
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(label):
        p.get_by_role('button',name=label,exact=True).click()
    def query(text):
        p.fill('section input',text)
        p.press('section input','Enter')
    def file(name,value):
        return dict(name=name,mimeType='text/plain',buffer=value.encode() if isinstance(value,str) else value)
    query('查资料 蓝盒')
    p.get_by_label('资料范围').select_option('家庭')
    click('检索本机附件')
    picker=p.locator('#toolBody input[type=file]')
    status=p.locator('#attachmentStatus')
    out=p.locator('#attachmentHits')
    first='标题\r\n蓝盒 交期 5 天\r\n非命中内容'
    picker.set_input_files([file('quote.txt',first),file('quote.txt','蓝盒 交期 7 天'),file('copy.md',first),
        file('bad.txt',b'\xff'),file('a.pdf','蓝盒'),file('table.csv','蓝盒,<img src=x>,说明\n蓝盒 验证码')])
    assert '尚未读取' in status.inner_text() and p.evaluate('window.reads')==0
    click('读取所选文本')
    p.wait_for_selector('#attachmentStatus:has-text("已读取 3 份")')
    assert p.evaluate('window.reads')==5
    assert '同名不同内容' in p.inner_text('#toolBody') and '内容相同' in status.inner_text()
    assert '格式不支持' in status.inner_text() and '编码无效' in status.inner_text()
    assert '匹配 4 行' in out.inner_text() and out.locator('button').count()==3
    assert not out.locator('img').count() and '<img src=x>' in out.inner_text()
    p.get_by_label('正文关键词').fill('蓝盒 5')
    assert '第 2 行' in out.inner_text() and '7 天' not in out.inner_text()
    click('摘录为知识笔记')
    assert p.input_value('#scope')=='家庭' and p.input_value('#category')=='知识笔记'
    assert '5 天' in p.input_value('#workNote') and '非命中内容' not in p.input_value('#workNote')
    click('保存事项')
    p.wait_for_selector('#editWork',state='hidden')
    query('查附件 蓝盒')
    assert not out.inner_text()
    picker.set_input_files(file('slow.txt','蓝盒 旧文件'))
    click('读取所选文本')
    picker.set_input_files(file('next.tsv','蓝盒\t新文件'))
    click('读取所选文本')
    p.wait_for_selector('#attachmentHits:has-text("新文件")')
    p.wait_for_timeout(550)
    assert '旧文件' not in out.inner_text() and '新文件' in out.inner_text()
    picker.set_input_files(file('big.txt',b'x'*2000001))
    assert '未读取任何' in status.inner_text() and not out.inner_text()
    assert p.get_by_role('button',name='读取所选文本').is_disabled()
    picker.set_input_files(file('lines.txt','x\n'*200001))
    click('读取所选文本')
    p.wait_for_selector('#attachmentStatus:has-text("超出总行数限制")')
    assert not errors,errors
    b.close()
print('PASS opt-in attachment search, duplicate content, same name, format and size, plain text, scope, stale read and no network')
