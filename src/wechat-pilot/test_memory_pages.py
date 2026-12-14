"""Verify random access over 400k synthetic rows without network or imports."""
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
    query('跨批查记忆')
    p.evaluate("""()=>{
      const transfer=new DataTransfer();
      for(let i=0;i<20;i++){
       const rows=Array.from({length:20000},(_,j)=>JSON.stringify({schema:'wx1',msg_id:'m'+(i*20000+j),chat_id:'c'+(j%3800),chat_type:'direct',sender_id:'p'+(j%3800),direction:'other',time:'2023-08-01T10:20:31',tz:'unknown',seq:j+1,kind:'text',text:'模拟记录'+i+'行'+j,source_id:'s'+String(i).padStart(2,'0'),line:j+1}));
       transfer.items.add(new File([rows.join('\\n')],i+'.jsonl'));
      }
      document.querySelector('#toolBody input[type=file]').files=transfer.files;
    }""")
    click('开始跨批查询')
    p.wait_for_selector('#toolBody:has-text("匹配 400000 条")',timeout=90000)
    panel=p.locator('#toolBody')
    jump=p.get_by_label('跳到第几页')
    def check_page(page):
        start=(page-1)*10
        expected=['模拟记录'+str(i//20000)+'行'+str(i%20000) for i in range(start,start+10)]
        panel.get_by_text(expected[-1],exact=True).wait_for()
        assert panel.locator('article p').all_text_contents()==expected
    check_page(1)
    for page in [20000,20001,40000]:
        jump.fill(str(page))
        jump.press('Enter')
        check_page(page)
    p.evaluate("""()=>{
        const original=Blob.prototype.arrayBuffer
        let release
        const gate=new Promise(resolve=>release=resolve)
        window.finishRead=release
        Blob.prototype.arrayBuffer=async function(){
          const value=await original.call(this)
          await gate
          return value
        }
        window.restoreRead=()=>{Blob.prototype.arrayBuffer=original}
    }""")
    click('上一页')
    p.evaluate('restoreRead()')
    jump.fill('5')
    jump.press('Enter')
    check_page(5)
    p.evaluate('finishRead()')
    p.wait_for_timeout(100)
    check_page(5)
    assert not errors,errors
    print('PASS 400000 records, middle, last, stale page')
    b.close()
