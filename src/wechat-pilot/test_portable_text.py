"""Text envelopes permit Windows or Unix line endings, never altered payloads."""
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
    p.evaluate(r"""async()=>{
      const bytes=Uint8Array.from({length:259},(_,i)=>i%256);
      bytes.set(encoder.encode('JWB1'));
      const file=portableMessage(bytes,'test.txt'),original=await file.text();
      const crlf=original.replace('\n','\r\n');
      for(const text of [original,crlf,crlf+'\r\n',original+'\n','\ufeff'+crlf+'\r\n']){
        const result=readMessageBytes(encoder.encode(text),bytes.length);
        if(result.length!==bytes.length||result.some((v,i)=>v!==bytes[i]))throw Error('changed');
      }
      for(const text of [crlf+'\r\n\r\n',original+' ',crlf+'\r',crlf+'x',crlf.slice(0,-3),crlf.replace('\r\n','\n\n'),original.slice(0,48)+'\n'+original.slice(48)]){
        let failed=false;
        try{readMessageBytes(encoder.encode(text),bytes.length)}catch{failed=true}
        if(!failed)throw Error('accepted malformed container');
      }
    }""")
    assert not errors,errors
    b.close()
