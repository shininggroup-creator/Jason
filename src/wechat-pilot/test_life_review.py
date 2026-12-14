"""Exercise both local parsers, batch rejection, evidence, finance and privacy boundaries."""
from pathlib import Path
import copy
import json
import runpy
import shutil
import tempfile

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
processor = runpy.run_path(str(ROOT / 'tools/monthly.py'))
run = processor['run']
sample = json.loads(next(l for l in (ROOT/'docs/03-memory.md').read_text(encoding='utf8').splitlines() if l.startswith('    {')))
def row(i, text, mo='2026-03', **values):
    return dict(dict(sample, time=mo+'-16T12:00:00', seq=i, msg_id=f'm{i}', sender_id='self',
                     direction='self', text=text, chat_id='hiddenAccount', source_id='hiddenSource'), **values)

def make(root):
    a,b = [root / f'wx1-{i:04d}.jsonl' for i in (1,2)]
    def batch(p,rows):
        p.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf8')
    batch(a,[row(1,'我决定推进项目 uniqueSample','2025-12'),
             row(2,'项目验收通过','2026-01'),row(3,'公司项目','2026-01'),
             row(4,'我已收款 AUD 100.10'),row(5,'我已收款 100.10 澳元'),
             row(6,'我已付成本 AUD 12.35'),row(7,'我已收到工资 USD 35'),
             row(8,'报价 AUD 6000'),row(9,'应收 230人民币')])
    for idx,r in enumerate([row(11,'缺号'),row(9,'换编号',msg_id='m99'),
                            row(10,'重复',msg_id='m2'),row(10,'变更类型',chat_type='group'),
                            row(10,'方向错误',direction='other'),row(10,'超限',line=2**53)]):
        batch(b,[r])
        out = root / f'rejected{idx}'
        try:
            run([b,a],out)
        except ValueError:
            assert not out.exists()
        else:
            raise AssertionError(idx)
    protected=root/'private'
    protected.mkdir()
    try:
        run(protected,root/'shouldNotExist')
    except ValueError:
        assert not (root/'shouldNotExist').exists()
    else:
        raise AssertionError('private folder')
    batch(b,[row(10,'我好累，我决定取消项目'),row(11,'我失眠'),
             row(12,'我失眠',direction='other',sender_id='someone'),
             row(13,'我失眠',direction='unknown',sender_id='unknown'),
             row(14,'求报价',chat_type='group',chat_id='GROUP',direction='other',sender_id='someone'),
             row(15,'求报价',direction='other',sender_id='someone'),
             row(16,'项目验收通过',chat_type='group',chat_id='GROUP'),
             row(17,'',kind='image'),row(18,'我失眠验\u200b证码'),
             row(19,'我已退款 AUD 1.01'),row(20,'我已收到货款 100'),row(21,'我买了一个杯子')])
    out = root / 'report'
    stats = run([b,a],out)
    data = json.loads((out/'老C-月度回顾.json').read_text(encoding='utf8'))
    assert stats['私聊消息']==19 and stats['群聊消息']==2
    assert not any(t in p.read_text(encoding='utf8') for p in out.iterdir()
                   for t in ['uniqueSample','hiddenSource','hiddenAccount','someone','我决定取消'])
    month=data[-1][-1]
    for key,n in {'健康自述':1,'商机候选':1,'工作推进':2,'消费选择':1,'压力表达':1}.items():
        assert month[8][data[4].index(key)][0]==n
    assert month[8][data[4].index('健康自述')][1]==[[2,2]]
    assert len(month[9])==7 and sum(r[-1] for r in month[9] if r[2]=='货款')==20020
    src=root/'sample[local]'
    src.mkdir()
    text='【聊天记录摘要】\n消息条数：2\n\n我 2024-06-01 11:15:00\n我决定\n读完这本书\n\n我 2024-06-02 09:00:00\n我跑步'
    (src/'1.txt').write_text(text,encoding='utf-16')
    (src/'2.txt').write_text(text.replace('：2','：3'),encoding='utf8')
    (src/'3.txt').write_text(text,encoding='utf-16')
    stats=run(src,root/'raw')
    txt=json.loads((root/'raw/老C-月度回顾.json').read_text(encoding='utf8'))
    assert stats['未纳入文件']==stats['相同文件跳过']==1
    assert txt[1]=='txt' and txt[-1][0][1]==2
    return data,txt

with tempfile.TemporaryDirectory() as tmp:
    data,txt=make(Path(tmp))

with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':800})
    p.set_default_timeout(5000)
    errors=[]
    requests=[]
    p.route('**/*',lambda r:r.fulfill(path=ROOT/'Secretary.html',content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:requests.append(r.url))
    preview='https://pilot.test/'
    local='http://127.0.0.1:8787/'
    p.goto(preview+'#month-review')
    panel=p.locator('#toolBody')
    panel.get_by_text('仅支持本机',exact=False).wait_for()
    assert not panel.locator('input[type=file]').count()
    p.goto(local+'#month-review')
    field=p.get_by_label('选择老C-月度回顾.json')
    field.wait_for()
    def load(doc):
        field.set_input_files(dict(name='local.json',mimeType='application/json',buffer=json.dumps(doc).encode()))
    def show(s):
        panel.get_by_text(s,exact=False).first.wait_for(state='attached')
    load(data)
    show('上月缺记录')
    assert not field.input_value()
    assert p.locator('.lifeBars button').count()==12
    assert p.locator('.lifeBars button:disabled').count()==9
    p.get_by_label('趋势主题').select_option(label='健康自述')
    show('WX1 0002 第 2 行')
    for w in [320,375,430,820,1260]:
        p.set_viewport_size({'width':w,'height':820})
        assert p.locator('#tool').evaluate('(d)=>d.scrollWidth<=d.clientWidth'),w
    def finance():
        panel.locator('summary').filter(has_text='收支复核').click()
    finance()
    checks=panel.locator('input[type=checkbox]')
    assert checks.count()==5
    assert '同月同类同额' in panel.inner_text()
    show('收入未知')
    show('2 条同额待核')
    show('2025 年 · 有记录 1 个月')
    assert '货款 200.20' not in panel.inner_text()
    checks.nth(0).check()
    show('经营收支差未知')
    checks.nth(2).check()
    checks.nth(3).check()
    checks.nth(4).check()
    show('经营收支差 86.74')
    show('工资单列 35.00')
    assert '工资单列 135' not in panel.inner_text()
    p.get_by_label('回顾月份').select_option('2026-01')
    p.get_by_label('趋势主题').select_option(label='工作推进')
    show('比上月多 1 条')
    p.get_by_label('回顾月份').select_option('2026-03')
    finance()
    assert checks.nth(0).is_checked() and not checks.nth(1).is_checked()
    p.evaluate('pauseScreen()')
    show('本次回顾已清除')
    assert not checks.count()
    p.click('#resume')
    broken=copy.deepcopy(data)
    broken[-1][-1][9][0][2]='fakeTitle'
    load(broken)
    show('摘要格式')
    assert 'fakeTitle' not in panel.inner_text()
    for index in range(4):
        broken=copy.deepcopy(data)
        if index==0:broken[-1][0][0]='2025-13'
        if index==1:broken[-1][-1][9][1][1]=broken[-1][-1][9][0][1]
        if index==2:broken[3][2]+=1
        if index==3:broken[4][0]='unknown'
        assert not p.evaluate("x=>{try{validateLifeReport(x);return true}catch{return false}}",broken)
    full=copy.deepcopy(data)
    for m in full[-1][:2]:
        full[3][2]+=20
        m[2]+=20
        m[4]+=20
    load(full)
    show('上月缺记录')
    p.get_by_label('回顾月份').select_option('2026-01')
    show('占本人可分析文字 9.1% · 上月 4.8%')
    load(txt)
    show('范围不全')
    p.get_by_label('趋势主题').select_option(label='运动习惯')
    show('TXT C000001 第 8 行')
    p.click('#toolClose')
    p.fill('section input','月度回顾')
    p.press('section input','Enter')
    field.wait_for()
    assert not panel.locator('.lifeStats').count()
    assert not errors,errors
    assert requests==[preview,local],requests
    b.close()
print('PASS monthly review, local-only boundaries, two inputs, conflicts, currency isolation and shield')
