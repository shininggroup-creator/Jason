"""Encrypted restoration of pending table scope without source messages."""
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
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    def query(t):
        p.fill('section input',t)
        p.press('section input','Enter')
    def read(data,match,name='text.csv'):
        p.get_by_label('选择脱敏对话表格').set_input_files(dict(name=name,mimeType='text/plain',buffer=data))
        click('检查表格')
        p.wait_for_selector('#toolBody:has-text("'+match+'")')
    click('批量导入对话')
    with p.expect_download() as dl:
        click('下载四列示例')
    example=dl.value.path().read_bytes()
    read(example,'新增 3 条')
    click('确认批量导入')
    assert p.evaluate('contacts.size')==2
    p.evaluate("profiles.set('示例甲',{group:'客户',note:'标签'});rows.find(r=>r.i===1).done=true")
    query('批量导入')
    head='时间,联系人代号,发言方,内容\n'
    raw=(head+''.join('2026-12-05 11:00,'+n+',我,暂缓测试'+n+'\n' for n in ['示例甲','示例乙','示例丙'])+'2026-12-09 11:00,示例乙,我,范围外\n').encode()
    def pick(data):
        p.get_by_label('选择脱敏对话表格').set_input_files(dict(name='file.csv',mimeType='text/plain',buffer=data))
    pick(raw)
    p.get_by_label('按日期或联系人筛选大表').check()
    p.get_by_label('结束日期').fill('2026-12-05')
    click('检查表格')
    p.get_by_label('跳过未逐个核对的重合代号').check()
    click('确认批量导入')
    import secrets
    key=secrets.token_hex(16)
    assert p.evaluate("""()=>{
        const data=snapshotData().data,packed=packBatch(data,lastBatch);
        if(JSON.stringify(packed).includes('示例'))return false;
        for(const bad of [{indices:[-1]},{indices:[0,0]},{indices:[packed.start]},{from:'2026-02-30'},{digest:'bad'},{extra:1}]){
            try{readBatch(data,{...packed,pending:{...packed.pending,...bad}});return false}catch{}
        }
        return true;
    }""")
    click('核对本批跟进')
    click('保存核对进度')
    p.get_by_label('核对进度口令',exact=True).fill(key)
    p.get_by_label('再次输入进度口令').fill(key)
    with p.expect_download() as dl:click('加密下载进度')
    progress=dl.value.path().read_bytes()
    click('关闭')
    query('批量导入')
    click('核对上次导入')
    click('一起备份样本和进度')
    def download():
        p.fill('#pass',key)
        p.fill('#repeat',key)
        with p.expect_download() as event:
            p.click('#export')
        return event.value.path().read_bytes()
    data=download()
    assert data[:4]==b'JSA1' and '示例甲'.encode() not in data
    p.close()
    p=b.new_page(viewport={'width':320,'height':760})
    p.set_default_timeout(12000)
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    prompts=[]
    def accept(d):
        prompts.append(d.message)
        d.accept()
    p.on('dialog',accept)
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    p.click('#vault summary')
    def recover(payload,expected):
        p.fill('#pass',key)
        p.set_input_files('#bundle',dict(name='sample.jsa',mimeType='application/octet-stream',buffer=payload))
        p.click('#recover')
        p.wait_for_selector('#vaultHint:has-text("'+expected+'")')
    recover(data,'继续本批核对')
    for payload in [data,progress]:
        assert p.evaluate("""async ([array,pass])=>{
            const buf=new Uint8Array(array),key=await derive(pass,buf.slice(4,20));
            const plain=await crypto.subtle.decrypt({name:'AES-GCM',iv:buf.slice(20,32),additionalData:buf.slice(0,4)},key,buf.slice(32));
            const text=new TextDecoder().decode(plain);
            return !text.includes('暂缓测试示例乙')&&!text.includes('暂缓测试示例甲')&&text.includes('indices');
        }""",[list(payload),key])
    assert p.evaluate('lastBatch.pendingTable.names.size===2')
    p.evaluate('lastBatch.pendingTable=null')
    query('批量导入')
    click('恢复核对进度')
    p.get_by_label('选择核对进度文件').set_input_files(dict(name='progress.jbp',mimeType='application/octet-stream',buffer=progress))
    p.get_by_label('核对进度口令',exact=True).fill(key)
    click('校验并恢复进度')
    click('暂缓 2 位 · 重选原表')
    pick(raw)
    click('继续核对暂缓代号')
    p.wait_for_selector('#toolBody:has-text("仅核对上次暂缓")')
    assert p.get_by_label('处理代号 ').count()==2
    assert not errors,errors
    b.close()
