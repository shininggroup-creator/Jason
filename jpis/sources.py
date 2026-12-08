"""数据来源登记。access 取值：api / file / manual / agency_page / blocked。blocked 的来源不会被采集。"""
from __future__ import annotations

import sqlite3

from .db import now_utc

DEFAULT_SOURCES = [
    ("abs_res_dwell", "ABS Residential Dwellings (RES_DWELL)", "official", "https://data.api.abs.gov.au", "api", "官方开放接口", "A"),
    ("abs_rppi", "ABS Residential Property Price Index", "official", "https://data.api.abs.gov.au", "api", "官方；2021Q4 停更", "A"),
    ("abs_cpi", "ABS CPI Melbourne", "official", "https://data.api.abs.gov.au", "api", "官方开放接口", "A"),
    ("abs_lf", "ABS Labour Force Victoria", "official", "https://data.api.abs.gov.au", "api", "官方开放接口", "A"),
    ("rba_f11", "RBA F1.1 Cash Rate", "official", "https://www.rba.gov.au/statistics/tables/", "api", "公开 CSV", "A"),
    ("vg_vpsr", "Valuer-General Victoria – Victorian Property Sales Report", "official", "https://www.land.vic.gov.au", "manual",
     "网站有 Cloudflare 人机验证：只接受 Jason 手动下载的文件导入，不自动抓取", "A"),
    ("datavic", "Victorian Government Open Data (CKAN)", "official", "https://discover.data.vic.gov.au", "api", "目录接口", "A"),
    ("domain_api", "Domain Developer API", "commercial", "https://developer.domain.com.au", "api",
     "需 Jason 注册密钥；未授权前停用", "B"),
    ("rea", "realestate.com.au", "commercial", "https://www.realestate.com.au", "blocked",
     "robots.txt 禁止 Claude 等 AI 爬虫：不访问", "B"),
    ("domain_web", "domain.com.au 网页", "commercial", "https://www.domain.com.au", "blocked", "对自动访问返回 403：不访问", "B"),
    ("agency_pages", "中介官网公开房源页", "agency", None, "agency_page", "逐站遵守 robots.txt 与限速", "B"),
    ("vicmap_wfs", "Vicmap 开放数据 WFS（地址、规划分区与叠加层、山火易发区、地块）", "official",
     "https://opendata.maps.vic.gov.au/geoserver/wfs", "api", "CC BY 4.0；限速 1 秒一次", "A"),
    ("school_zones", "维州教育部公立学校学区 2027（DataVic）", "official", "https://discover.data.vic.gov.au", "file", "CC BY 4.0；下载到私密缓存", "A"),
    ("agency_soi", "中介法定价格说明（Statement of Information / Property Price Statement）", "agency", None, "agency_page",
     "维州法定公开文件；可比成交由卖方中介挑选，置信度 0.7", "B"),
    ("manual_import", "人工 / CSV / Excel 导入", "manual", None, "file", "导入时须注明原始出处", "C"),
    ("cotality_public", "Cotality 公开月报与转载", "commercial", "https://www.cotality.com/au", "manual", "商业数据；转载页不计为独立来源", "B"),
]


def seed(c: sqlite3.Connection) -> None:
    for s in DEFAULT_SOURCES:
        c.execute("""INSERT OR IGNORE INTO source_registry(source_id,name,kind,url,access,terms_note,reliability,enabled,created_at)
                     VALUES(?,?,?,?,?,?,?,?,?)""", (*s, 0 if s[4] == "blocked" or s[0] == "domain_api" else 1, now_utc()))
    c.commit()


def get(c: sqlite3.Connection, source_id: str) -> sqlite3.Row:
    r = c.execute("SELECT * FROM source_registry WHERE source_id=?", (source_id,)).fetchone()
    if r is None:
        raise KeyError(f"来源未登记：{source_id}（先在 source_registry 登记再写入数据）")
    return r


def mark(c: sqlite3.Connection, source_id: str, ok: bool, error: str | None = None) -> None:
    col = "last_success" if ok else "last_failure"
    c.execute(f"UPDATE source_registry SET {col}=?, last_error=? WHERE source_id=?", (now_utc(), None if ok else error, source_id))
    c.commit()
