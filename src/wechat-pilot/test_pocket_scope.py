"""Export only eligible work from an exact customer or project selection."""
from pathlib import Path
import shutil
import secrets
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=shutil.which('chromium'))
    errors=[]
    def page(base,zone,width):
        p=browser.new_page(viewport={'width':width,'height':800},timezone_id=zone,is_mobile=width<400)
        p.set_default_timeout(5000)
        p.route(base,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.on('request',lambda r:errors.append(r.url) if r.url!=base else None)
        p.on('dialog',lambda d:d.accept())
        p.goto(base+'#jason/pocket')
        p.wait_for_selector('#toolTitle:text("随身简报")')
        return p
    def click(p,t):
        p.get_by_role('button',name=t,exact=True).click()
    def fill(p,t,v):
        p.get_by_label(t,exact=True).fill(v)
    pc=page('http://127.0.0.1:8765/','Asia/Shanghai',1200)
    phone=page('https://phone.test/','Australia/Brisbane',320)
    click(pc,'关闭')
    pc.evaluate("""()=>{
     initialize(['南店','南店二部'].map(name=>['2026-01-02 08:15',name,'对方','原消息']),false);
     const canvas=document.createElement('canvas');canvas.width=canvas.height=112;
     profiles.set('南店',{group:'客户',note:'私有备注',photo:encodePhoto(canvas)});
     const task=(subject,extra={})=>({subject,id:newId(),project:'订单甲',source:null,party:'南店',scope:'工作',category:'待办',stage:'待处理',startAt:'2098-01-03T23:15',workNote:'内部备注',owner:'我',urgency:'普通',log:[],...extra});
     workItems=[task('核对交期'),task('核对数量'),task('次日检查',{startAt:'2098-01-04T12:00'}),
        task('别的项目',{project:'订单甲二'}),task('别的客户',{party:'南店二部'}),task('付款'),
        task('聊天关联',{source:0}),task('已结束',{stage:'已完成'}),task('个人事项',{scope:'个人'}),
        task('暂缓',{stage:'暂停'}),task('未定时间',{startAt:''})];
     enterWork()
    }""")
    pc.locator('#list article').filter(has_text='核对交期').get_by_text('同项目',exact=True).click()
    click(pc,'带到手机')
    day=pc.get_by_label('选择出行日期',exact=True)
    body=pc.locator('#toolBody')
    assert day.input_value()=='2098-01-03' and day.locator('option').count()==2
    assert '可选 3 项 · 排除 5 项' in body.inner_text(),body.inner_text()
    assert all(t not in body.inner_text() for t in ['别的项目','别的客户','内部备注','私有备注','次日检查','付款','聊天关联','已结束'])
    click(pc,'全选当天工作')
    assert '已选 2 / 2 项 · 附头像 0 项' in body.inner_text()
    pc.get_by_label('附上头像和代号 · 南店').first.check()
    day.select_option('2098-01-04')
    assert not pc.get_by_text('加密随身简报',exact=True).count()
    assert '已选 0 / 1 项' in body.inner_text()
    day.select_option('2098-01-03')
    click(pc,'全选当天工作')
    click(pc,'清空选择')
    assert not body.locator('input:checked').count()
    click(pc,'全选当天工作')
    pc.get_by_label('附上头像和代号 · 南店').first.check()
    pc.get_by_text('加密随身简报',exact=True).click()
    key=secrets.token_hex(16)
    fill(pc,'导出交接口令',key)
    fill(pc,'重复交接口令',key)
    with pc.expect_download() as doc:click(pc,'下载加密简报')
    data=doc.value.path().read_bytes()
    assert data.startswith(b'JWB2')
    phone.get_by_text('读取随身简报',exact=True).click()
    phone.get_by_label('简报文件',exact=True).set_input_files(dict(name='brief.jwb',mimeType='application/octet-stream',buffer=data))
    fill(phone,'接收交接口令',key)
    click(phone,'解密查看简报')
    phone.wait_for_selector('.pocketBadge canvas[data-photo]')
    text=phone.inner_text('#toolBody')
    assert '核对交期' in text and '核对数量' in text and '南店' in text
    assert all(x not in text for x in ['别的项目','别的客户','内部备注','私有备注','次日检查','订单甲','付款','聊天关联'])
    click(pc,'关闭')
    click(pc,'找人')
    pc.locator('#list').get_by_role('button',name='南店',exact=True).click()
    pc.locator('#profile button').filter(has_text='关联事项').click()
    click(pc,'带到手机')
    assert '别的项目' in body.inner_text() and '别的客户' not in body.inner_text()
    assert not errors,errors
    browser.close()
