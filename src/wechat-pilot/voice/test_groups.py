"""Run with Python and Playwright Chromium. Fixtures only, no network or service."""
import argparse
import re
from pathlib import Path
import shutil

PAGE = Path(__file__).with_name("Choose-Groups.html").resolve()
CATALOG = "老C-群分类清单.csv"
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

    catalog = page.get_by_role("button", name="选择群分类清单")
    review = page.get_by_role("button", name="只看已选")
    close = page.get_by_role("button", name="收起已选")
    next_page = page.get_by_role("button", name="下一页")
    previous = page.get_by_role("button", name="上一页")
    notice = page.locator("#notice")
    info = page.locator("#info")
    rows = page.locator("#list")

    ordinals = rows.locator(".ordinal")
    guide = page.locator("#orderGuide")

    def expect_order(ids, start=1):
        expect(ordinals).to_have_text([f"名单第 {i} 项" for i in range(start, start + len(ids))])
        expect(rows.locator("label span small:first-of-type")).to_have_text(ids)
        expect(page.locator(":checked")).to_have_count(len(ids))
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    def load(data, button=choose, name="sample.csv"):
        with page.expect_file_chooser() as pending:
            button.click()
        pending.value.set_files({"name": name, "mimeType": "text/csv",
                                 "buffer": data.encode() if isinstance(data, str) else data})

    expect(catalog).to_be_visible()
    expect(review).to_be_disabled()
    expect(save).to_be_disabled()
    expect(search).to_be_disabled()
    load(SAMPLE)
    expect(checks).to_have_count(4)
    expect(page.locator(":checked")).to_have_count(0)
    assert "全选" not in page.locator("body").inner_text()
    expect(page.locator("body")).to_contain_text('展会, "春季"')
    # Reverse the click order and leave gaps in the source table.
    checks.nth(2).check()
    checks.nth(1).check()
    expect(ordinals).to_have_count(0)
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
    expect(save).to_be_disabled()
    expect(notice).to_contain_text("1 个已选群")
    review.click()
    expect(checks).to_have_count(2)
    expect(search).to_be_hidden()
    expect_order(["G02@chatroom", "G03"])
    expect(guide).to_contain_text("同一份")
    expect(guide).to_contain_text("旧序号失效")
    with page.expect_download() as pending:
        save.click()
    download = pending.value
    assert download.suggested_filename == "groups.csv"
    assert download.path().read_bytes() == b"conv_id\r\nG02@chatroom\r\nG03\r\n"
    handoff = page.locator("#handoff")
    expect(handoff).to_contain_text("2 个群")
    expect(handoff).to_contain_text("不会替换")
    expect(handoff).to_contain_text("Check-Groups.cmd")
    expect(handoff).to_contain_text("只读盘点")
    expect_order(["G02@chatroom", "G03"])
    if screenshot:
        page.screenshot(path=screenshot.with_name(screenshot.stem + "-review-390.png"), full_page=True)
    assert "G02" not in handoff.inner_text() and "设计" not in handoff.inner_text()
    close.click()
    expect(ordinals).to_have_count(0)
    expect(guide).to_be_hidden()
    expect(search).to_have_value("设计")
    expect(save).to_be_disabled()
    checks.last.uncheck()
    expect(handoff).to_contain_text("选择已变")
    expect(handoff).to_contain_text("旧序号失效")
    expect(summary).to_have_text("已选 1 个群 · 12 条语音")
    reset.click()
    expect(handoff).to_contain_text("不会取消")
    search.fill("")
    expect(page.locator(":checked")).to_have_count(0)
    expect(save).to_be_disabled()
    checks.first.check()
    search.fill("设计")
    load(HEADER + 'G01@chatroom,"<img src=x onerror=alert(1)>",1')
    expect(handoff).to_be_hidden()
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
    # The classification file must have an unambiguous schema and exact name.
    data = ("\ufeff分类,消息数,群名,会话编号,count,其他\r\n"
            '展会,800,设计交流,G01@chatroom,123,"不用,这列"\r\n'
            '外贸,600,设计交流,001,450,"第二\r\n行"\r\n'
            '商务,50,"读书会, ""春季""",甲群,9,未知\r\n')
    for invalid, name in [
            (data, "老C-群分类清单 (1).csv"), (data, "sample.csv"),
            ("group_id,群ID,群名\nA,B,甲", CATALOG),
            ("conv_id,会话编号,群名\nG,G,甲", CATALOG),
            ("conv_id,chat_id,群名\nG,H,甲", CATALOG),
            ("conv_id,convId,群名\nG,H,甲", CATALOG),
            ("conv_id,会话ＩＤ,群名\nG,H,甲", CATALOG),
            ("conv_id,conversation / id,群名\nG,H,甲", CATALOG),
            ("conv_id,群名\nG" + "٤" * 10 + ",甲", CATALOG),
            ("conv_id,群名,群名称\nG,甲,乙", CATALOG),
            ("conv_id,群名,群名\nG,甲,甲", CATALOG),
            ("conv_id,群名,语音数,voice_count\nG,甲,3,4", CATALOG),
            ("群名,其他\n甲,G", CATALOG), ("conv_id,分类\nG,甲", CATALOG),
            ("conv_id,群名\nG,甲\nJ,\"未完成", CATALOG)]:
        load(invalid, catalog, name)
        expect(error).to_be_visible()
        expect(save).to_be_disabled()
        expect(checks).to_have_count(0)

    for alias in ("group_id", "room_id", "群ID", "会话ID", "群代号", "会话代号",
                  "chat_id", "conversation_id", "thread_id", "session_id", "talker_id", "会话ＩＤ"):
        load(f"{alias},群名\nG,甲", catalog, CATALOG)
        expect(checks).to_have_count(1)
        expect(rows).to_contain_text("待盘点")
    page.set_viewport_size({"width": 320, "height": 640})
    load(data, catalog, CATALOG)
    expect(checks).to_have_count(3)
    expect(page.locator(":checked")).to_have_count(0)
    expect(rows).to_contain_text("外贸")
    expect(rows).to_contain_text("待盘点")
    for value in ("800", "450", "不用", "第二"):
        expect(rows).not_to_contain_text(value)
    checks.nth(1).check()
    checks.last.check()
    expect(summary).to_contain_text("待盘点")
    expect(summary).not_to_contain_text("0 条语音")
    expect(save).to_be_enabled()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    search.fill("外贸")
    expect(checks).to_have_count(1)
    expect(checks.first).to_be_checked()
    expect(save).to_be_disabled()
    if screenshot:
        page.screenshot(path=screenshot.with_name(screenshot.stem + "-320.png"), full_page=True)
    review.click()
    expect(checks).to_have_count(2)
    expect(rows).to_contain_text("001")
    expect_order(["001", "甲群"])
    if screenshot:
        page.screenshot(path=screenshot.with_name(screenshot.stem + "-review.png"), full_page=True)
    checks.last.click()
    expect_order(["001"])
    expect(checks).to_have_count(1)
    close.click()
    expect(search).to_have_value("外贸")
    expect(save).to_be_enabled()
    with page.expect_download() as pending:
        save.click()
    assert pending.value.path().read_bytes() == b"conv_id\r\n001\r\n"
    reset.click()
    expect(review).to_be_disabled()

    # Exclude every copy of a repeated key, even when one row has a bad name or width.
    mixed = ("conv_id,群名,语音条数\nA,甲,4\nB,乙,1\nA,丙,3\nB,,2\nC,丁,-1\n"
             "D,戊,7\nE,己,\n=F,庚,4\n G,辛,0\nH,壬,4\nH,癸\n")
    load(mixed, catalog, CATALOG)
    expect(checks).to_have_count(2)
    expect(info).to_contain_text("排除 9 行")
    expect(rows).to_contain_text("待盘点")
    checks.first.check()
    expect(summary).to_have_text("已选 1 个群 · 7 条语音")
    checks.last.check()
    expect(summary).to_contain_text("待盘点")
    review.click()
    load("conv_id,群名\nA,甲\nA,乙", catalog, CATALOG)
    expect(error).to_be_visible()
    expect(info).to_contain_text("排除 2 行")
    expect(checks).to_have_count(0)
    expect(save).to_be_disabled()
    expect(review).to_be_disabled()

    # Every source row stays reachable. Hidden choices cannot be downloaded silently.
    large = "conv_id,群名\n" + "".join(f"G{i},测试群{i}\n" for i in range(2003))
    load(large, catalog, CATALOG)
    expect(info).to_contain_text("2003")
    expect(checks).to_have_count(50)
    expect(previous).to_be_disabled()
    checks.first.check()
    next_page.click()
    expect(save).to_be_disabled()
    expect(rows).to_contain_text("测试群50")
    checks.first.check()
    previous.click()
    expect(checks.first).to_be_checked()
    for pos in range(1, 41):
        next_page.click()
        expect(checks.first).to_have_accessible_name(re.compile(f"测试群{pos * 50}\\b"))
    expect(next_page).to_be_disabled()
    expect(checks).to_have_count(3)
    checks.last.check()
    review.click()
    expect(checks).to_have_count(3)
    expect_order(["G0", "G50", "G2002"])
    with page.expect_download() as pending:
        save.click()
    assert pending.value.path().read_bytes() == b"conv_id\r\nG0\r\nG50\r\nG2002\r\n"
    close.click()
    expect(checks).to_have_count(3)
    expect(save).to_be_disabled()
    reset.click()
    search.fill("测试群2002")
    expect(checks).to_have_count(1)
    expect(checks.first).not_to_be_checked()
    search.fill("")
    # Select across two pages in reverse order. Recheck the identifiers
    # crossing the page boundary when the first and final rows are removed.
    next_page.click()
    checks.nth(1).check()
    checks.first.check()
    previous.click()
    for index in reversed(range(50)):
        checks.nth(index).check()
    review.click()
    expect_order([f"G{i}" for i in range(50)])
    expect(save).to_be_disabled()
    next_page.click()
    expect_order(["G50", "G51"], start=51)
    expect(save).to_be_enabled()
    previous.click()
    checks.first.click()
    expect_order([f"G{i}" for i in range(1, 51)])
    next_page.click()
    expect_order(["G51"], start=51)
    checks.first.click()
    expected = [f"G{i}" for i in range(1, 51)]
    expect_order(expected)
    expect(next_page).to_be_hidden()
    with page.expect_download() as pending:
        save.click()
    assert pending.value.path().read_bytes() == "\r\n".join(["conv_id", *expected, ""]).encode()
    close.click()
    expect(save).to_be_disabled()
    review.click()
    expect_order(expected)
    reset.click()
    expect(ordinals).to_have_count(0)
    expect(review).to_be_disabled()
    expect(save).to_be_disabled()
    load(SAMPLE)
    expect(checks).to_have_count(4)
    expect(page.locator(":checked")).to_have_count(0)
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
    print("PASS: group picker, CSV validation, offline export and 320/390px layouts, classification, pagination, review and CSV numbering")


if __name__ == "__main__":
    main()
