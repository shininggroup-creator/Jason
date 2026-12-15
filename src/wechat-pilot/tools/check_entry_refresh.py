from playwright.sync_api import sync_playwright
from pathlib import Path
import runpy,sys,shutil
drop=runpy.run_path(str(Path(__file__).parent/'check_entry_drop.py'))
baseline='--baseline' in sys.argv
record=[]
with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path=shutil.which('chromium'))
 p=browser.new_page(viewport={'width':390,'height':844})
 p.set_default_timeout(4000)
 p.on('pageerror',lambda e:record.append('pageerror'))
 url='http://127.0.0.1:8765/'
 def route(req):
  if req.request.url==url and req.request.resource_type=='document':
   req.fulfill(status=200,content_type='text/html; charset=utf-8',body=Path('Secretary.html').read_bytes())
  else:
   record.append(req.request.resource_type)
   req.abort()
 p.route('**/*',route)
 p.goto(url+'#connect')
 p.locator('#deskWelcome .entryDrop').wait_for()
 p.locator('.deskSetup .deskQuick,.deskSetup .deskResume~details:visible').first.wait_for()
 p.context.set_offline(True)
 p.evaluate("""()=>{
 window.getCount=0;
 window.showOpenFilePicker=()=>new Promise(resolve=>{
   window.late=()=>resolve(Object.values(localSheetNames).map(name=>({kind:'file',name,getFile(){getCount++;return new File(['invalid'],name)}})));
 });
 }""")
 p.get_by_text('下次快速连接',exact=True).first.click()
 p.get_by_role('button',name='选择并记住四表',exact=True).click()
 p.get_by_role('button',name='取消读取',exact=True).click()
 p.evaluate('window.late()')
 p.wait_for_timeout(130)
 calls=p.evaluate('window.getCount')
 print('getFile calls after cancel',calls,flush=True)
 assert not p.evaluate('sheetDesk')
 fixtures=[dict(x) for x in drop['PAYLOAD']]
 fixtures[-1]['buffer']=fixtures[-1]['buffer'].replace(b',1,private,',b',?,private,').replace(b',0,private,',b',?,private,')
 p.locator('#deskWelcome input[type=file]').set_input_files(fixtures)
 proof=p.locator('.deskProofMini')
 proof.locator('summary').click()
 text=proof.inner_text()
 print('missing direction',p.evaluate('sheetDesk.data.rowChecks.direct.noSide'),'warning', '方向待核 4 行' in text,flush=True)
 assert p.evaluate('sheetDesk.data.rowChecks.direct.noSide')==4
 if not baseline:
  assert not calls and '方向待核 4 行' in text and '发言方向' in text
  assert proof.evaluate('e=>e.classList.contains("pending")')
  assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
 else:
  assert calls==4 and '方向待核 4 行' not in text
 assert not record
 browser.close()
