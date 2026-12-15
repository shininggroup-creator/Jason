"""Run with Python and Playwright Chromium. Fixtures only, no network or service."""
import argparse
from pathlib import Path
import shutil

PAGE = Path(__file__).with_name("Choose-Groups.html").resolve()
HEADER = "conv_id,name,count\r\n"
SAMPLE = ("\ufeff" + HEADER + 'G01@chatroom,设计交流,18\r\n'
          'G02@chatroom,设计交流,7\r\nG03,"展会, ""春季""",12\r\n'
          'G04,读书会,6\r\n')


def exercise(page, screenshot):
    from playwright.sync_api import expect

    # Also runs in managed browsers that disable navigation to file URLs.
    html = PAGE.read_text(encoding="utf-8")
    for word in ("localStorage", "sessionStorage", "indexedDB", "document.cookie",
                 "fetch(", "sendBeacon", "XMLHttpRequest", "innerHTML"):
        assert word not in html
    assert "default-src 'none'" in html and "connect-src 'none'" in html
    page.set_content(html)
    choose = page.get_by_role("button", name="选择候选表")
    save = page.get_by_role("button", name="下载 groups.csv")
    reset = page.get_by_role("button", name="清空选择")
    search = page.get_by_role("searchbox")
    checks = page.get_by_role("checkbox")
    summary = page.locator("#summary")
    error = page.get_by_role("alert")

    def load(data):
        with page.expect_file_chooser() as pending:
            choose.click()
        pending.value.set_files({"name": "sample.csv", "mimeType": "text/csv",
                                 "buffer": data.encode() if isinstance(data, str) else data})

    expect(save).to_be_disabled()
    expect(search).to_be_disabled()
    load(SAMPLE)
    expect(checks).to_have_count(4)
    expect(page.locator(":checked")).to_have_count(0)
    assert "全选" not in page.locator("body").inner_text()
    expect(page.locator("body")).to_contain_text('展会, "春季"')
    checks.nth(1).check()
    checks.nth(2).check()
    expect(summary).to_have_text("已选 2 个群 · 19 条语音")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    if screenshot:
        page.screenshot(path=screenshot, full_page=True)
    search.fill("G01")
    expect(checks).to_have_count(0)
    search.fill("设计")
    expect(checks).to_have_count(2)
    expect(checks.first).not_to_be_checked()
    expect(checks.last).to_be_checked()
    with page.expect_download() as pending:
        save.click()
    download = pending.value
    assert download.suggested_filename == "groups.csv"
    assert download.path().read_bytes() == b"conv_id\r\nG02@chatroom\r\nG03\r\n"
    checks.last.uncheck()
    expect(summary).to_have_text("已选 1 个群 · 12 条语音")
    reset.click()
    search.fill("")
    expect(page.locator(":checked")).to_have_count(0)
    expect(save).to_be_disabled()
    checks.first.check()
    search.fill("设计")
    load(HEADER + 'G01@chatroom,"<img src=x onerror=alert(1)>",1')
    expect(checks).to_have_count(1)
    expect(page.locator("body")).to_contain_text("<img src=x onerror=alert(1)>")
    expect(page.locator("img")).to_have_count(0)
    expect(search).to_have_value("")
    expect(save).to_be_disabled()
    checks.first.check()

    bad = ["g,甲,1\ng,乙,2", 'g,"甲,3', 'g,"甲"x,1', 'g,甲",1', "g,,1", "g,甲",
           "g,甲,1,", "g,甲,-1", "g,甲,1.2", "g,甲,99999999999999999", "g,甲,1\n\n",
           ",甲,2", "g,甲,1\nh,乙,NaN", " g,甲,1", "g\u200b,甲,1"]
    bad += ["unknown,甲,1", "G/01,甲,1", "G@01,甲,1", "令牌,甲,1", "G" * 101 + ",甲,1"]
    bad += [f"{prefix}g,甲,1" for prefix in ("=", "+", "-", "@", "\t", "＝", " =")]
    for data in ["", HEADER, "name,conv_id,count\n甲,G,1", b"conv_id,name,count\nG,\xff,1",
                 HEADER + "".join(f"G{i},{'甲' * 180},1\n" for i in range(4000)),
                 HEADER + "".join(f"G{i},甲,1\n" for i in range(5001)),
                 *(HEADER + row for row in bad)]:
        load(data)
        expect(error).to_be_visible()
        expect(checks).to_have_count(0)
        expect(save).to_be_disabled()
        expect(summary).to_have_text("已选 0 个群 · 0 条语音")

    # A slow previous read must never override the replacement file.
    page.evaluate("""() => {
        const read = File.prototype.arrayBuffer;
        File.prototype.arrayBuffer = function () {
            File.prototype.arrayBuffer = read;
            return new Promise(resolve => window.finish = () => read.call(this).then(resolve));
        };
    }""")
    load(SAMPLE)
    page.wait_for_function("typeof finish === 'function'")
    load(HEADER + "G5,新表,2")
    expect(checks).to_have_count(1)
    checks.first.check()
    page.evaluate("() => finish()")
    expect(summary).to_have_text("已选 1 个群 · 2 条语音")
    assert not page.context.cookies()
    page.goto("about:blank")
    page.set_content(html)
    expect(checks).to_have_count(0)
    expect(save).to_be_disabled()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--screenshot", type=Path)
    args = parser.parse_args()
    assert PAGE.is_file(), "Missing offline group chooser"
    from playwright.sync_api import sync_playwright

    issues = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        context = browser.new_context(offline=True, viewport={"width": 390, "height": 844})
        context.on("request", lambda req: issues.append(req.url))
        page = context.new_page()
        page.on("console", lambda msg: issues.append(msg.text))
        page.on("pageerror", lambda err: issues.append(str(err)))
        page.set_default_timeout(2500)
        exercise(page, args.screenshot)
        browser.close()
    assert not issues, issues
    print("PASS: group picker, CSV validation, offline export and 390px layout")


if __name__ == "__main__":
    main()
