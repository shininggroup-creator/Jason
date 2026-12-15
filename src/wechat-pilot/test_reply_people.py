"""Oldest unanswered contact, photo, isolation, progress and paging."""
import json
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('chromium'))
    p=b.new_page()
    p.set_default_timeout(4000)
    url='https://pilot.test/'
    errors=[]
    p.route(url,lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda r:errors.append(r.url) if r.url!=url else None)
    p.on('dialog',lambda d:d.accept())
    p.goto(url)
    p.wait_for_selector('#status:not(:empty)')
    p.set_viewport_size({'width':320,'height':800})
    p.evaluate("""()=>{
      const data=Array.from({length:26},(_,i)=>['2026-02-02 08:00','乙店'+i,'对方','能否安排发货？']);
      data.push(['2026-02-01 07:00','甲店','对方','订单A 有现货吗？'],['2026-02-03 07:00','甲店','对方','订单B 含运费吗？']);
      initialize(data,false);
      const c=document.createElement('canvas');c.width=c.height=112;
      profiles.set('甲店',{group:'客户',salutation:'小甲',note:'不应出现',photo:encodePhoto(c)});
      select(3);
    }""")
    def click(t):
        p.get_by_role('button',name=t,exact=True).click()
    click('按人核对 · 27 位')
    cards=p.locator('.replyDirectory .identityChoice')
    assert cards.count()==24 and '甲店' in cards.first.inner_text()
    cards.first.locator('canvas[data-photo]').wait_for()
    assert '不应出现' not in p.inner_text('#toolBody')
    click('更多待回复联系人')
    assert cards.count()==27
    p.get_by_label('查找待回复联系人').fill('小甲')
    assert cards.count()==1 and p.evaluate('tool.scrollWidth<=tool.clientWidth')
    click('核对 甲店')
    assert p.locator('#list article').count()==2 and '订单A' in p.locator('#list article').first.inner_text()
    assert '乙店' not in p.inner_text('#list')
    for _ in range(2):
        p.locator('#list article').first.get_by_role('button',name='标为处理完').click()
    p.wait_for_selector('#profile:has-text("已核对完毕")')
    assert not p.locator('#list article').count()
    p.locator('.nextReply').click()
    assert p.locator('#list article').count()==1
    click('全部待回复')
    assert p.locator('#list article').count()==26
    assert not errors,errors
    b.close()
