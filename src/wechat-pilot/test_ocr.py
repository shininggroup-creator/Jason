"""Synthetic delivery slip through an opt-in, loopback-only OCR engine."""
import threading
import shutil
import urllib.request as http
import urllib.error
from playwright.sync_api import sync_playwright
from serve import DOWNLOAD, Viewer, configure_ocr, ThreadingHTTPServer

server = ThreadingHTTPServer(("127.0.0.1", 0), Viewer)
threading.Thread(target=server.serve_forever, daemon=True).start()
url = "http://127.0.0.1:%d" % server.server_port

def reject(code, origin=url, **extra):
    headers = {"Origin": origin, "Content-Type": "application/octet-stream", **extra}
    try:
        http.urlopen(http.Request(url+"/ocr", data=b"x", headers=headers))
        raise AssertionError("Unexpected OCR access")
    except urllib.error.HTTPError as error:
        assert error.code == code

reject(404)
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=shutil.which("chromium"))
    page=browser.new_page(viewport={"width":375,"height":820})
    page.set_default_timeout(5000)
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    def start():
        page.goto(url)
        page.click("#kit summary")
        page.click("#ocrTool")
    start()
    assert not page.locator("#toolBody input[type=file]").count()
    note=page.locator("#toolBody textarea")
    next_button=page.get_by_text("核对后建立事项",exact=True)
    for bad in ["", "验证码", "字"*601]:
        note.fill(bad)
        next_button.click()
        assert "移除敏感" in page.inner_text("#toolBody")
    note.fill("备件到货\n核实箱数")
    next_button.click()
    assert page.input_value("#subject")=="备件到货"
    configure_ocr(server)
    if getattr(server,"ocr",None):
        reject(403,"https://other.invalid")
        reject(404,Host="other.invalid")
        reject(400,**{"X-Width":"100","X-Height":"100"})
        assert b"data-ocr=" not in http.urlopen(url+"/"+DOWNLOAD).read()
        start()
        picker=page.locator("#toolBody input[type=file]")
        scan=page.get_by_text("本机识别",exact=True)
        picker.set_input_files(dict(name="broken.png",mimeType="image/png",buffer=b"bad"))
        page.wait_for_selector("#toolBody:has-text('图片无法打开')")
        assert scan.is_disabled()
        slip=browser.new_page(viewport={"width":730,"height":170})
        slip.set_content('<div style="padding:16px;font:46px Arial">DELIVERY<br>12 BOXES</div>')
        picker.set_input_files(dict(name="slip.png",mimeType="image/png",buffer=slip.screenshot()))
        page.wait_for_selector("#toolBody canvas:visible")
        assert not note.input_value()
        scan.click()
        page.wait_for_selector("#toolBody textarea:not([readonly])",timeout=26000)
        if "eng" in server.languages:
            assert "DELIVERY" in note.input_value() and "12 BOXES" in note.input_value()
            note.fill("送货单\n12 箱")
            next_button.click()
            assert page.input_value("#category")=="交货" and page.input_value("#workNote")=="送货单\n12 箱"
            page.click("#workForm button[type=submit]")
            page.wait_for_selector("#editWork",state="hidden")
            print("PASS English raster OCR, correction and delivery task")
        else:
            print("SKIP English accuracy, language missing")
    else:
        print("SKIP actual OCR, engine unavailable")
    assert not errors,errors
    browser.close()
server.shutdown()
server.server_close()
print("PASS explicit selection, local-only boundary and manual fallback")
