"""Synthetic-only HTTPS origin simulation. No online connection, real files, or real clipboard."""
from playwright.sync_api import sync_playwright
import runpy,shutil,http.client
from http.server import ThreadingHTTPServer
from threading import Thread
from pathlib import Path
import urllib.parse
D=Path(__file__).resolve().parent
host='https://wx-synthetic.invalid'
def run(pw,port):
 b=pw.chromium.launch(executable_path=shutil.which('chromium'))
 p=b.new_page(viewport={'width':390,'height':844},is_mobile=True,has_touch=True)
 p.set_default_timeout(5000)
 err=[]
 p.on('pageerror',lambda e:err.append(str(e)[:60]))
 p.on('filechooser',lambda _:err.append('filechooser'))
 p.on('download',lambda _:err.append('download'))
 p.add_init_script("""window.traps=[];for(const name of ['showOpenFilePicker','showDirectoryPicker','showSaveFilePicker'])
 window[name]=()=>{traps.push(name);throw Error('unexpected')};
 Object.defineProperty(navigator,'clipboard',{value:{writeText:async()=>traps.push('clipboard')}});
 """)
 def handle(route):
  req=route.request
  path=urllib.parse.urlparse(req.url).path
  if not req.url.startswith(host+'/') or req.resource_type!='document' or path not in ('/','/demo/') or req.method!='GET':
   err.append(req.resource_type)
   return route.abort()
  c=http.client.HTTPConnection('127.0.0.1',port,timeout=6)
  c.request('GET',path)
  r=c.getresponse()
  route.fulfill(status=r.status,content_type='text/html; charset=utf-8',body=r.read())
  c.close()
 p.route('**/*',handle)
 def tap(t):
  p.get_by_role('button',name=t,exact=True).tap()
 def snap(n):
  p.wait_for_timeout(180)
  assert not p.locator('input[type=file]:visible').count()
  assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
  assert not p.evaluate("traps"), n
 p.goto(host+'/#connect')
 p.wait_for_timeout(540)
 tap('用虚构示例体验')
 p.locator('.deskSingle').wait_for()
 tap('断开并返回')
 snap('entry')
 p.goto(host+'/demo/')
 p.locator('.deskSingle').wait_for()
 assert not p.evaluate('deskLocal()')
 assert p.evaluate('sheetDesk.example')
 snap('brief')
 tap('逐条看称呼和原句')
 p.locator('.sheetReplyOpen').wait_for()
 snap('source')
 tap('拟回复')
 tap('客气')
 assert '您好' in p.locator('.sheetResponse textarea').input_value()
 assert not p.locator('.sheetResponse .responseCopy').is_visible()
 p.locator('.sheetResponse textarea').evaluate("e=>e.scrollIntoView({block:'center'})")
 snap('draft')
 tap('收起草稿')
 tap('下一条原句')
 p.locator('.circleSingle .sheetCell').first.wait_for()
 assert not p.locator('.sheetResponse').count()
 p.locator('#toolClose').tap()
 for name in ['找人','跟进','简报']:
  tap(name);snap(name)
 p.locator('#pause').tap()
 p.locator('#resume').tap()
 tap('用虚构示例体验')
 p.locator('.deskSingle').wait_for()
 p.evaluate("""()=>{
 const t=sheetDesk.files.get('人物');
 t.file=new File(['dummy'],t.file.name);
 if(fromPreview(sheetDesk))throw Error('incorrect file permitted');
 localTablesGuide('recentCircle',{session:sheetDesk});
 if(tool.open)throw Error('stale session opened');
 }""")
 tap('断开并返回')
 assert not p.evaluate('sheetDesk')
 p.goto(host+'/')
 p.locator('.deskSingle').wait_for()
 assert p.evaluate('sheetDesk.example')
 assert not p.evaluate('traps')
 print('events',err)
 assert not err
 b.close()
 print('PASS HTTPS synthetic preview, sample only, next person, tabs, pause, disconnect')
if __name__=='__main__':
 demo=runpy.run_path(str(D/'preview_demo.py'))
 with ThreadingHTTPServer(('127.0.0.1',0),demo['Preview']) as server,sync_playwright() as pw:
  server.demo=demo['build']()
  Thread(target=server.serve_forever,daemon=True).start()
  try:
   run(pw,server.server_port)
  finally:
   server.shutdown()
