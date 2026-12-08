"""导入维州总监（Valuer-General Victoria）Victorian Property Sales Report 郊区时间序列（xlsx）。

land.vic.gov.au 对自动化访问有 Cloudflare 人机验证，本工具不下载、不绕过；
请 Jason 在浏览器下载以下文件放到 data/mel_property/cache/ 后运行：
  - houses-by-suburb-2015-2025.xlsx（另可加 2013-2023、2014-2024 以及更早年份文件）
  - 季度文件 median-house-*.xls 需先另存为 xlsx
用法：python3 -m tools.mel_property.vg_import data/mel_property/cache/houses-by-suburb-2015-2025.xlsx
输出：data/mel_property/public/vg_house_suburb_annual.csv（suburb, year, median, n_sales 若有）
解析是容错的：自动寻找含年份的表头行，第一列文字为郊区名；格式不符时报错而不是猜测。
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path


def parse(path: str) -> list[dict]:
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    out = []
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        hdr_i, years = None, {}
        for i, r in enumerate(rows[:30]):
            ys = {j: int(str(c)[:4]) for j, c in enumerate(r) if c is not None and re.fullmatch(r"(19|20)\d{2}(\.0)?|((19|20)\d{2}\D.*)", str(c).strip())}
            if len(ys) >= 3:
                hdr_i, years = i, ys
                break
        if hdr_i is None:
            continue
        for r in rows[hdr_i + 1:]:
            if not r or not isinstance(r[0], str) or not r[0].strip():
                continue
            name = r[0].strip().title()
            if name.lower().startswith(("group total", "victoria", "metropolitan", "country", "source", "note")):
                continue
            for j, y in years.items():
                v = r[j] if j < len(r) else None
                if isinstance(v, (int, float)) and v > 1000:
                    out.append({"suburb": name, "year": y, "median": float(v), "sheet": ws.title})
    if not out:
        raise ValueError(f"未能识别 {path} 的格式，请检查表头")
    return out


def main(argv=None) -> int:
    argv = argv or sys.argv[1:]
    rows = []
    for p in argv:
        rows += parse(p)
    # 同一郊区同一年份多文件重复时，以较新文件为准（命令行后给的覆盖前面的）
    dedup = {(r["suburb"], r["year"]): r for r in rows}
    out = Path("data/mel_property/public/vg_house_suburb_annual.csv")
    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["suburb", "year", "median", "sheet"])
        w.writeheader()
        w.writerows(sorted(dedup.values(), key=lambda r: (r["suburb"], r["year"])))
    print(f"写入 {out}：{len(dedup)} 行，{len({k[0] for k in dedup})} 个郊区")
    return 0


if __name__ == "__main__":
    sys.exit(main())
