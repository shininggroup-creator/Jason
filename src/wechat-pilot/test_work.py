"""Exercise a purchase order from a message, an interruption and a handoff."""
import csv
import io
import secrets
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

def run():
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=shutil.which('chromium'))
        c=browser.new_context(timezone_id="Australia/Brisbane")
        p=c.new_page()
        p.set_default_timeout(3500)
        errs=[]
        dialogs=[]
        def accept(d):
            dialogs.append(d.message)
            d.accept()
        p.on('dialog',accept)
        p.on('pageerror',lambda err: errs.append(str(err)))
        p.on('request',lambda r: errs.append(r.url) if r.url!='https://pilot.test/' else None)
        p.route("https://pilot.test/",lambda r:r.fulfill(path=Path(__file__).with_name('Secretary.html'),content_type='text/html'))
        def load():
            p.goto("https://pilot.test/")
            p.wait_for_selector('#status:not(:empty)')
        def query(q):
            p.fill('section input',q)
            p.press('section input','Enter')
        def save():
            p.click('#workForm button[type=submit]')
            p.wait_for_selector('#editWork',state='hidden')
        load()
        p.set_viewport_size(dict(width=375,height=820))
        query("我的承诺")
        p.click(".actions summary")
        p.click(".actions button:last-child")
        p.select_option("#language","English")
        assert "confirm" in p.input_value("#draft")
        p.fill("#draft","保证明天发货")
        assert '承诺' in p.inner_text('#draftCheck')
        p.click("#closeDraft")
        p.click(".actions button:first-of-type")
        assert p.input_value("#startAt")=='2026-12-12T09:00'
        assert p.input_value("#party")=='林岚'
        assert p.evaluate('document.querySelector("#editWork").scrollWidth<=document.querySelector("#editWork").clientWidth')
        p.fill("#project","蓝盒")
        p.fill("#subject","=样本,蓝盒")
        p.fill("#workNote","需要确认新包装数量")
        p.fill("#startAt","2027-01-31T09:00")
        p.fill("#endAt","2027-01-31T08:30")
        p.click('#workForm button[type=submit]')
        assert "晚于" in p.inner_text('#workWarning')
        p.fill("#endAt","2027-01-31T10:00")
        p.select_option("#repeatCycle","每月")
        save()
        assert "蓝盒" in p.inner_text("#list")
        p.click("#list summary")
        assert "原消息" in p.inner_text("#list")
        for label in ['导出表格','导出日历']:
            with p.expect_download() as dl:p.get_by_text(label,exact=True).click()
            text=dl.value.path().read_bytes().decode("utf-8-sig")
            if label=='导出表格':
                assert list(csv.reader(io.StringIO(text)))[1][0]=="'=样本,蓝盒"
            else:
                assert 'DTSTART:20270130T230000Z' in text
                assert 'SUMMARY:=样本\\,蓝盒' in text
                assert '新包装' not in text
        p.click('#newWork')
        p.fill('#subject','电话')
        p.fill("#startAt","2027-01-31T09:30")
        save()
        assert any('重叠' in d for d in dialogs)
        query('查项目 蓝盒')
        p.get_by_text("完成事项",exact=True).click()
        assert "2027-02-28" in p.inner_text("#list")
        p.click("#storage summary")
        p.click("#save")
        p.wait_for_selector("#source:text('自动保存')")
        load()
        query("查项目 蓝盒")
        assert p.locator('article').count()==1
        p.get_by_label('事项状态',exact=True).select_option('全部状态')
        assert p.locator('article').count()==2
        p.click("#vault summary")
        secret=secrets.token_urlsafe(20)
        p.fill('#pass',secret)
        p.fill('#repeat',secret)
        with p.expect_download() as dl:p.click('#export')
        payload=dl.value.path().read_bytes()
        p.click('#demo')
        p.locator('#bundle').set_input_files(dict(name="check.jsa",mimeType="application/octet-stream",buffer=payload))
        p.fill('#pass',secret)
        p.click('#recover')
        p.wait_for_selector("#vaultHint:text('已在临时视图')")
        query('查项目 蓝盒')
        assert '2027-02-28' in p.inner_text('#list')
        assert not errs,errs
        print('PASS: draft safety, linked case, overlap, CSV neutralization, timezone ICS, recurring date, reload, backup, 375px')
if __name__=='__main__':
    run()
