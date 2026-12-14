"""English opt-outs and call-only preferences in the contact workflow."""
import json
from datetime import datetime
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page(viewport={'width':320,'height':860},timezone_id='Australia/Brisbane')
    p.set_default_timeout(3500)
    url='https://pilot.test/'
    errors=[]
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('dialog',lambda d:d.accept())
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    def click(title):
        p.get_by_role('button',name=title,exact=True).click()
    p.clock.set_fixed_time(datetime.fromisoformat('2027-01-08T12:00:00+10:00'))
    def query(q):
        p.fill('section input',q)
        p.press('section input','Enter')
    stops=["Please don’t contact me again.","STOP","Unsubscribe me, please!",
           "Please remove me from your mailing list.","No thanks, please stop messaging us.",
           "Don't send me any more offers","No further contact.","I no longer wish to be contacted.",
           "暂停联系我","Please take me off your list","Kindly opt-out"]
    others=["Reply STOP to unsubscribe","STOP delivery","How do I unsubscribe?","Do not contact my supplier",
            "Don't call me, text is fine","I said please don't contact me","stopwatch","unsubscribe button",
            "Please email me the quote","No more contact lenses in stock"]
    data=[['2026-12-01 09:00','商户'+str(i),'对方',s] for i,s in enumerate(stops+others)]
    data.extend([['2026-12-01 09:30','发出','我','STOP'],['2027-01-08 08:00','最近','对方','谢谢'],['2026-12-02 08:00','商户1','对方','Thank you']])
    p.evaluate("""d=>{initialize(d,false);for(const name of contacts.keys())
      profiles.set(name,{group:'客户',interval:7,note:''});render()}""",data)
    assert set(p.evaluate('Array.from(contactHolds.keys())'))=={'商户'+str(i) for i in range(len(stops))}
    query('回访分级')
    cards=p.locator('#list article button').all_text_contents()
    assert '发出' in cards and '最近' not in cards
    assert not set(cards).intersection({'商户'+str(i) for i in range(len(stops))})
    query('查人 商户15')
    assert '不接电话' in p.inner_text('#profile')
    query('查人 商户1')
    assert '来信含退订' in p.inner_text('#profile')
    assert '起草回复' not in p.text_content('#list')
    assert not errors,errors
    b.close()
