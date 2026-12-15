"""Offline recovery checks. Run from the pilot root with a synthetic four-table batch."""
from pathlib import Path
import runpy
import shutil

from playwright.sync_api import sync_playwright

DROP = runpy.run_path(str(Path(__file__).with_name('check_entry_drop.py')))
TABLES = DROP['TABLES']
NAMES = list(TABLES)
PRIVATE = 'DO_NOT_SHOW_383'


def exercise(page):
    entry = page.locator('#deskWelcome')
    entry.locator('.entryDrop').wait_for()
    page.context.set_offline(True)
    page.evaluate(DROP['MOCK'], [TABLES, False])
    page.evaluate("""()=>{
      window.writes=[];
      navigator.clipboard.writeText=async text=>{
        if(window.denyCopy)throw new DOMException('DO_NOT_SHOW_383','NotAllowedError');
        writes.push(text);
      };
    }""")
    picker = entry.locator('.deskPicker input')
    status = entry.locator('.deskChooseStatus')
    repair = entry.locator('.deskTrouble .deskRepair')
    copy = repair.get_by_role('button', name='复制文件名', exact=True).first
    errors = []

    def failed(label, reason, missing=()):
        page.wait_for_function("!!document.querySelector('#deskWelcome input[type=file]:enabled')")
        assert not page.evaluate('!!sheetDesk') and not page.locator('.deskProofMini').count()
        assert page.evaluate('dropTest.clean() && !automaticAccess.length && !writes.length')
        snap = page.evaluate('dropTest.snapshot()')
        assert not snap['files'] and not snap['bytes'] and not snap['faults'], label
        text = status.inner_text() + entry.locator('.deskTrouble').inner_text()
        if reason not in text or not all(NAMES[i] in text for i in missing):
            errors.append(label + ' missing diagnosis')
        if missing and not repair.is_visible():
            errors.append(label + ' missing recovery')
        if label == 'denied':
            assert '缺少' not in text and not copy.is_visible() and len(snap['asked']) == 1
        if label == 'missing':
            assert sorted(snap['asked']) == sorted(NAMES)
        print(label, 'reads', len(snap['bytes']), 'recovery', repair.is_visible(), flush=True)

    page.evaluate("""names=>{
      window.folderCalls=[];
      window.showDirectoryPicker=async opts=>{
        if(opts.mode!=='read')automaticAccess.push('write');
        return {
          kind:'directory',
          async getFileHandle(name, flags) {
            folderCalls.push(name);
            if(flags.create!==false)automaticAccess.push('create');
            if([names[0],names[2]].includes(name))
              throw new DOMException('DO_NOT_SHOW_383','NotFoundError');
            return {kind:'file',name,getFile(){automaticAccess.push('open')}};
          }
        };
      };
    }""", NAMES)
    entry.get_by_role('button', name='选择整理文件夹', exact=True).click()
    failed('folder-picker', '缺少', [0, 2])
    assert sorted(page.evaluate('folderCalls')) == sorted(NAMES)

    files = DROP['PAYLOAD']
    other = dict(name=PRIVATE+'.csv', mimeType='text/csv', buffer=b'never read')
    for label, batch, reason, missing in [
        ('partial', files[:2], '缺少', [2, 3]),
        ('repeated', [files[0], files[0], *files[2:]], '重复', [1]),
        ('extra-file', [*files, other], '其他', []),
    ]:
        picker.set_input_files(batch)
        failed(label, reason, missing)
    # No WebKit entry API. Accept metadata from either files or handles.
    for flavor in ('files', 'handles'):
        for size in (1, 2, 3, 5):
            names = NAMES[:size] if size < 5 else [*NAMES, PRIVATE+'.csv']
            page.evaluate("""([names,flavor])=>{
              const data={items:names.map(name=>({kind:'file',type:'text/csv',
                ...(flavor==='files'?
                 {getAsFile:()=>new File(['never read'],name)}:
                 {getAsFileSystemHandle:async()=>({name,kind:'file',getFile(){automaticAccess.push('open')}})})
               })),types:['Files']};
              const e=new Event('drop',{bubbles:true,cancelable:true});
              Object.defineProperty(e,'dataTransfer',{value:data});
              document.querySelector('#deskWelcome .entryDrop').dispatchEvent(e);
              if(!e.defaultPrevented)automaticAccess.push('navigate');
            }""", [names, flavor])
            failed(flavor+'-only-'+str(size), '缺少' if size < 5 else '其他', range(size, 4))
    for mode, reason, missing in [
        ('few', '缺少', [0]), ('duplicate', '重复', [2]),
        ('wrong-name', '其他', [3]), ('denied', '授权', []),
        ('missing', '缺少', [0, 2]),
    ]:
        page.evaluate('m=>dropTest.drag(m)', mode)
        failed(mode, reason, missing)
    assert not errors, errors
    for width in (320, 390, 1360):
        page.set_viewport_size({'width': width, 'height': 844})
        assert page.evaluate("""()=>[document.documentElement,...document.querySelectorAll(
          '#deskWelcome,.entryPanel,.deskChooseStatus,.deskRepair,.deskRepair *')]
          .every(e=>!e.clientWidth||e.scrollWidth<=e.clientWidth+1)"""), width
        assert copy.is_visible()
    copy.click()
    assert page.evaluate('writes') == [NAMES[0]]
    page.evaluate('window.denyCopy=true')
    copy.click()
    assert page.evaluate('getSelection().toString()') == NAMES[0]
    assert page.evaluate('writes') == [NAMES[0]]
    assert PRIVATE not in entry.inner_text()

    page.evaluate("""()=>{
      navigator.clipboard.writeText=()=>new Promise((_,reject)=>{
        window.failLate=()=>reject(new DOMException('DO_NOT_SHOW_383','NotAllowedError'));
      });
    }""")
    copy.click()
    page.wait_for_function("typeof window.failLate==='function'")
    page.evaluate("dropTest.drag('denied')")
    page.wait_for_function("!!document.querySelector('#deskWelcome input[type=file]:enabled')")
    denied = status.inner_text()
    page.evaluate("window.failLate()")
    assert not repair.count() and '授权' in denied and NAMES[0] not in denied
    assert status.inner_text() == denied and page.evaluate('dropTest.clean()')
    assert not page.evaluate('!!sheetDesk')
    picker.set_input_files(files)
    proof = page.locator('#localDesk .deskProofMini')
    proof.wait_for()
    assert '已读 5 行' in proof.inner_text() and not repair.count()
    page.get_by_role('button', name='断开并返回', exact=True).click()
    picker.wait_for(state='attached')
    assert not repair.count() and status.inner_text() == ''
    assert page.evaluate('dropTest.clean() && !automaticAccess.length && !dropTest.faults.length')


def main():
    events = []
    with DROP['origin'](False) as url, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which('chromium'))
        try:
            page = browser.new_page(service_workers='block', accept_downloads=False)
            page.set_default_timeout(4000)
            page.add_init_script(script=DROP['GUARD'])
            page.on('pageerror', lambda _: events.append('pageerror'))
            page.on('download', lambda _: events.append('download'))
            page.on('websocket', lambda _: events.append('websocket'))

            def guard(route):
                if route.request.url == url and route.request.is_navigation_request():
                    route.continue_()
                else:
                    events.append(route.request.resource_type)
                    route.abort()

            page.route('**/*', guard)
            page.goto(url + '#connect')
            exercise(page)
        finally:
            browser.close()
    assert not events, events
    print('PASS missing, duplicate, extra, denied, clipboard, retry, disconnect, 320/390/1360')


if __name__ == '__main__':
    main()
