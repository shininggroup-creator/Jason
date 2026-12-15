"""Metadata, explicit hashing and read-only attachment comparison."""
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':812})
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
    query('找文件与版本')
    picker=p.locator('#toolBody input[type=file]')
    picker.evaluate("""el=>{
     const dt=new DataTransfer();
     for(const [name,data,time] of [['合同-v2.txt','old',3000],['合同-v10.txt','new',1000],['合同-v10.txt','other',2000],['合同-第10版.txt','new',1000],['送货单.xlsx','old',5000],['报价.xlsx','quote',1000]])
       dt.items.add(new File([data],name,{lastModified:time}));
     el.files=dt.files;el.dispatchEvent(new Event('change'));
    }""")
    out=p.locator('#versionFiles')
    assert '编号较低但修改较晚，请核实 v10' in out.inner_text()
    assert '6 个文件 · 3 组' in out.inner_text(),out.inner_text()
    p.get_by_label('文件分类').select_option('物流')
    assert '1 个文件' in out.inner_text() and p.evaluate('window.reads')==0
    click('本机校验全部所选文件')
    p.wait_for_selector('#toolBody:has-text("已校验 6 份")')
    assert '内容相同 · #1' in out.inner_text() and p.evaluate('window.reads')==6
    p.get_by_label('文件分类').select_option('合同')
    assert '同名不同内容' in out.inner_text() and '同版本号不同内容' in out.inner_text()
    assert '内容相同 · #4' in out.inner_text()
    picker.set_input_files(file('slow.txt','test'))
    click('本机校验全部所选文件')
    picker.set_input_files(file('替代.txt','new'))
    p.wait_for_timeout(550)
    assert '尚未读取' in p.inner_text('#toolBody') and 'slow' not in out.inner_text()
    p.click('#toolClose')
    query('查资料')
    p.get_by_label('资料范围').select_option('家庭')
    click('检索本机附件')
    picker.set_input_files([file('合同.txt','交期 7 天'),file('合同.txt','交期 12 天'),file('另一份.txt','验证码示例')])
    click('读取所选文本')
    p.get_by_text('选择两份附件核对条款').click()
    first=p.get_by_label('原版附件')
    second=p.get_by_label('新版附件')
    first.select_option(index=1)
    second.select_option(index=1)
    click('核对所选两版')
    assert '请选择两份内容不同' in p.inner_text('#toolBody')
    second.select_option(index=3)
    click('核对所选两版')
    assert '疑似敏感内容' in p.inner_text('#toolBody')
    second.select_option(index=2)
    click('核对所选两版')
    assert '数值待核对 1 组' in p.inner_text('#clauseReport')
    assert p.locator('#toolBody textarea[readonly]').count()==2
    assert p.evaluate('document.querySelector("#tool").scrollWidth<=document.querySelector("#tool").clientWidth')
    click('选入待办')
    click('建核对待办 · 1 处')
    assert p.input_value('#scope')=='家庭'
    note=p.input_value('#workNote')
    assert '7 天' not in note and '12 天' not in note and '原版第 1 行' in note and '新版第 1 行' in note
    import hashlib
    for val in ['交期 7 天','交期 12 天']:
        assert hashlib.sha256(val.encode()).hexdigest()[:12] in note
    assert not errors,errors
    b.close()
