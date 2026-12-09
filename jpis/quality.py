"""数据质量（JPIS-DATA-QUALITY-004）：
- 可比成交跨房源去重：同一笔成交被多份价格说明引用时只算一个样本，并记录被引用次数；
- 可比成交独立交叉验证：中介挑选的样本与独立数据（Cotality 郊区中位价模型、其他中介的价格说明）对照；
- 原始文件留档：房源链接、价格说明 PDF（含哈希）、采集日期；
- 产权、共有土地、业主委员会费用、实际可用面积、建筑信息检查（初判，以 Section 32 和产权查询为准）；
- 投资机会标签与证据清单。
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from pathlib import Path

from .adapters import vicmap
from .db import now_utc

DOC_SCHEMA = """CREATE TABLE IF NOT EXISTS listing_documents(
  id INTEGER PRIMARY KEY AUTOINCREMENT, property_id TEXT NOT NULL, kind TEXT NOT NULL, url TEXT, local_path TEXT, sha256 TEXT,
  doc_date TEXT, source_id TEXT NOT NULL, collected_at TEXT NOT NULL, valid_from TEXT, confidence REAL, version INTEGER NOT NULL DEFAULT 1,
  UNIQUE(property_id, kind, sha256));"""


def ensure(c: sqlite3.Connection) -> None:
    c.executescript(DOC_SCHEMA)


# ---------- 原始文件留档 ----------
def save_document(c, pid: str, kind: str, url: str | None, path: str | Path | None, doc_date: str | None = None,
                  source_id: str = "agency_soi") -> bool:
    ensure(c)
    sha = (hashlib.sha256(Path(path).read_bytes()).hexdigest() if path and Path(path).exists()
           else hashlib.sha256(f"url:{url}".encode()).hexdigest())  # 无本地文件时按链接去重
    cur = c.execute("""INSERT OR IGNORE INTO listing_documents(property_id,kind,url,local_path,sha256,doc_date,source_id,collected_at,valid_from,confidence)
                       VALUES(?,?,?,?,?,?,?,?,?,?)""", (pid, kind, url, str(path) if path else None, sha, doc_date, source_id, now_utc(), doc_date, 0.9))
    c.commit()
    return cur.rowcount == 1


# ---------- 可比成交去重 ----------
def sale_key(address: str, sold_date: str, price: float) -> str:
    a = re.sub(r"\b(VIC|VICTORIA)\b", " ", address.upper().replace(",", " "))
    a = re.sub(r"\b3\d{3}\b", " ", a)
    return f"{vicmap.ezi_prefix(a)}|{sold_date}|{int(price)}"


def dedup_sales(c: sqlite3.Connection) -> dict:
    rows = c.execute("SELECT id, address, sold_date, price FROM sold_properties WHERE price IS NOT NULL AND sold_date IS NOT NULL ORDER BY id").fetchall()
    keep: dict[str, int] = {}
    merged = 0
    for r in rows:
        k = sale_key(r["address"], r["sold_date"], r["price"])
        if k in keep:
            # 指向保留记录；同一房源若已引用保留记录，则删掉重复链接
            for cs in c.execute("SELECT id, subject_property_id FROM comparable_sales WHERE sold_id=?", (r["id"],)).fetchall():
                if c.execute("SELECT 1 FROM comparable_sales WHERE sold_id=? AND subject_property_id=?", (keep[k], cs["subject_property_id"])).fetchone():
                    c.execute("DELETE FROM comparable_sales WHERE id=?", (cs["id"],))
                else:
                    c.execute("UPDATE comparable_sales SET sold_id=? WHERE id=?", (keep[k], cs["id"]))
            c.execute("DELETE FROM sold_properties WHERE id=?", (r["id"],))
            merged += 1
        else:
            keep[k] = r["id"]
    c.commit()
    total = c.execute("SELECT COUNT(*) FROM sold_properties").fetchone()[0]
    multi = c.execute("""SELECT COUNT(*) FROM (SELECT sold_id FROM comparable_sales GROUP BY sold_id HAVING COUNT(DISTINCT subject_property_id) > 1)""").fetchone()[0]
    links = c.execute("SELECT COUNT(*) FROM comparable_sales").fetchone()[0]
    return {"before": len(rows), "merged_duplicates": merged, "unique_sales": total, "cited_by_multiple": multi, "links": links}


def comp_citations(c, pid: str) -> list[dict]:
    """该房源的可比成交，以及每笔成交被几份价格说明、几家中介引用（多家中介独立引用 = 更可信）。"""
    return [dict(r) for r in c.execute("""
        SELECT s.id, s.address, s.sold_date, s.price, s.land_sqm, cs.adjusted_price,
               (SELECT COUNT(DISTINCT cs2.subject_property_id) FROM comparable_sales cs2 WHERE cs2.sold_id=s.id) AS cited,
               (SELECT COUNT(DISTINCT l.agency) FROM comparable_sales cs3 JOIN listings l ON l.property_id=cs3.subject_property_id
                 WHERE cs3.sold_id=s.id) AS agencies
        FROM comparable_sales cs JOIN sold_properties s ON s.id=cs.sold_id WHERE cs.subject_property_id=?""", (pid,))]


def cross_validate(comps: dict | None, model_expected: float | None, citations: list[dict] | None = None) -> dict:
    """中介可比成交 vs 独立模型（Cotality 郊区中位价 + 地块面积）。偏差 ≤10% 视为一致。"""
    if not comps:
        return {"status": "无中介可比成交", "independent": False}
    out = {"agent_comps": comps["expected"], "model": model_expected, "n": comps["n"]}
    multi = sum(1 for x in citations or [] if (x.get("agencies") or 0) >= 2)
    out["multi_agency_cited"] = multi
    if not model_expected:
        out.update(status="无法独立核对", independent=False)
        return out
    dev = (comps["expected"] / model_expected - 1) * 100
    out["deviation_pct"] = round(dev, 1)
    if abs(dev) <= 10:
        out.update(status="与独立模型一致", independent=True)
    elif dev > 10:
        out.update(status="中介可比成交明显高于独立模型（可能挑选了高价样本，或此房地段优于郊区平均）", independent=False)
    else:
        out.update(status="中介可比成交明显低于独立模型（可能指导价被压低，或此房有缺陷）", independent=False)
    out["note"] = "独立模型来自 Cotality 郊区中位价，不是逐套成交；Domain API 或 VG 成交数据接入后再做逐套核对"
    return out


# ---------- 产权、共有土地、业主委员会、可用面积、建筑 ----------
OC_PAT = re.compile(r"owners?\s*corporation|body\s*corporate|strata|common\s*property|o\.?c\.?\s*fees?", re.I)


def title_checks(prop_type: str, parcel_info: dict | None, shape: dict | None, listed_land: float | None,
                 soi_subject: dict | None = None, doc_text: str | None = None) -> list[dict]:
    """返回检查项：item / status（已核 / 待核 / 风险）/ detail。全部是初判，以 Section 32 和产权查询为准。"""
    out = []
    plan = (parcel_info or {}).get("plan_number") or ""
    commons = (parcel_info or {}).get("common_property", False)
    if plan.startswith("PS") and commons:
        out.append({"item": "产权类型", "status": "风险", "detail": f"分割图 {plan} 上有共有财产（common property），须查业主委员会规则和费用"})
    elif plan.startswith("PS") and prop_type in ("townhouse", "apartment"):
        out.append({"item": "产权类型", "status": "待核", "detail": f"地块在分割图 {plan} 上（联排常见），未查到共有财产地块；须看 Section 32 确认业主委员会和费用"})
    elif plan and (parcel_info or {}).get("parcels", 1) > 1:
        out.append({"item": "产权类型", "status": "待核", "detail": f"由 {parcel_info['parcels']} 个地块组成（{'、'.join(parcel_info.get('spi') or [])}），须确认全部在同一产权证内出售"})
    elif plan:
        out.append({"item": "产权类型", "status": "待核", "detail": f"地块图号 {plan}，看起来是独立地块（初判）；须查产权证（Register Search）"})
    else:
        out.append({"item": "产权类型", "status": "待核", "detail": "未取到地块图号；须查产权证"})
    oc = bool(doc_text and OC_PAT.search(doc_text))
    if oc:
        out.append({"item": "业主委员会费用", "status": "风险", "detail": "价格说明或房源页提到业主委员会（Owners Corporation）：须查年费、维修基金和规则"})
    else:
        out.append({"item": "业主委员会费用", "status": "待核" if prop_type != "house" else "已核",
                    "detail": "未见业主委员会字样" + ("（联排、公寓仍须向中介索取 OC 证明）" if prop_type != "house" else "（独立屋通常没有）")})
    if shape and listed_land:
        diff = (shape["area_sqm"] - listed_land) / listed_land * 100
        st = "已核" if abs(diff) <= 5 else ("待核" if abs(diff) <= 15 else "风险")
        out.append({"item": "实际可用面积", "status": st,
                    "detail": f"政府地块 {shape['area_sqm']} m²（挂牌 {listed_land:.0f}，差 {diff:+.0f}%），约 {shape['width_m']}×{shape['depth_m']} 米，"
                              f"紧凑度 {shape['compactness']}；地役权、排水管道走向须看 Section 32"})
    else:
        out.append({"item": "实际可用面积", "status": "待核", "detail": "缺政府地块或挂牌面积"})
    if soi_subject and (soi_subject.get("building_type") or soi_subject.get("floor_sqm")):
        out.append({"item": "建筑", "status": "待核",
                    "detail": f"{soi_subject.get('building_type') or '类型不详'}，室内 {soi_subject.get('floor_sqm') or '—'} m²；房龄、结构、白蚁、石棉须专业验房"})
    else:
        out.append({"item": "建筑", "status": "待核", "detail": "无建筑资料；须专业验房（结构、白蚁、石棉、屋顶、排水）"})
    return out


def parcel_info(property_pfi: str, fetch=None) -> dict | None:
    kw = {"fetch": fetch} if fetch else {}
    links = vicmap.wfs("parcel_property", f"property_pfi='{property_pfi}'", "parcel_pfi", 10, **kw)
    if not links:
        return None
    pfis = [f["properties"]["parcel_pfi"] for f in links]
    ids = ",".join(f"'{p}'" for p in pfis)
    ps = vicmap.wfs("v_parcel_mp", f"parcel_pfi IN ({ids})", "parcel_pfi,parcel_spi,parcel_plan_number,parcel_lot_number,parcel_desc_type", 10, **kw)
    plans = [p["properties"] for p in ps]
    return {"parcels": len(pfis), "plan_number": (plans[0].get("parcel_plan_number") if plans else None),
            "spi": [p.get("parcel_spi") for p in plans],
            "common_property": any(str(p.get("parcel_lot_number") or "").upper().startswith("CM") or "CM" in str(p.get("parcel_spi") or "")
                                   for p in plans)}


# ---------- 投资机会标签与证据清单 ----------
def opportunity_tags(a: dict, price_drop_pct: float | None = None) -> list[str]:
    tags = []
    pr = a.get("prices") or {}
    cv = a.get("cross_check") or {}
    if pr.get("comps_value") and pr.get("suggested_max") and pr["comps_value"] >= pr["suggested_max"] * 1.08 and cv.get("independent"):
        tags.append("真实成交价值明显高于建议买入价")
    land = a.get("land") or {}
    nb = a.get("neighbour") or {}
    if land.get("ppsqm_rel") and land["ppsqm_rel"] <= 0.8 and (nb.get("gap_pct") or 0) >= 10 and (a.get("land_sqm") or 0) >= 600:
        tags.append("同样价格买到更好的地段和土地")
    if price_drop_pct and price_drop_pct >= 3 and a.get("ratio") and a["ratio"] <= 1.0:
        tags.append(f"降价 {price_drop_pct:.0f}% 后性价比明显提高")
    if (a.get("cagr_base") or 0) >= 4.5 and a.get("ratio") and a["ratio"] <= 1.0:
        tags.append("长期涨幅好且当前价格合理")
    if a.get("class") == "B" and a.get("ratio") and a["ratio"] <= 1.0:
        tags.append("增长潜力未被价格充分反映（增长依据待核实）")
    return tags


def evidence(a: dict, soi_date: str | None, today: str) -> dict:
    items = []
    cv = a.get("cross_check") or {}
    comps = (a.get("fair") or {}).get("comps")
    items.append(("可比成交", "有" if comps else "无", f"{comps['n']} 笔（中介挑选）" if comps else "无"))
    items.append(("独立核对", "通过" if cv.get("independent") else "未通过", cv.get("status", "—")))
    ex = a.get("extra") or {}
    items.append(("政府规划", "已查" if ex.get("zones") else "未查",
                  ("山火易发区，须查 BAL" if ex.get("bushfire_prone") else "未发现洪水、山火相关规划限制（不代表没有灾害风险）")))
    sp = (ex.get("parcel") or {}).get("spatial") if ex.get("zones") else None
    if ex.get("zones"):
        if sp is None:
            items.append(("地块范围核查", "待核", "未取得地块边界：规划结果只代表地址点"))
        else:
            hits = [f"{r['code']}{'相接' if r['relation'] == 'touch' else '部分重叠' if r['relation'] == 'overlap' else '附近'}"
                    for r in sp.get("relations", []) if (r["layer"] == "plan_zone" and re.match(r"IN[0-9]?Z", r["code"]) and r["relation"] != "point_in")
                    or (r["layer"] != "plan_zone" and r["relation"] == "overlap")]
            full = (sp.get("meta") or {}).get("complete", True)
            items.append(("地块范围核查", "需人工复核" if hits else ("未见漏报" if full else "待核"),
                          "、".join(hits) or ("地块范围内外未发现地址点漏报的风险" if full else "查询结果不完整（要素被截断或几何缺失），不能说明无风险")))
    fresh = None
    if soi_date:
        from datetime import date
        fresh = (date.fromisoformat(today) - date.fromisoformat(soi_date)).days
    items.append(("价格说明时效", "新" if fresh is not None and fresh <= 60 else "旧或缺", f"{fresh} 天前" if fresh is not None else "无日期"))
    chk = a.get("checks") or []
    risky = [x["item"] for x in chk if x["status"] == "风险"]
    items.append(("产权/面积/建筑", "有风险" if risky else "待核", "、".join(risky) or "全部待 Section 32 和验房"))
    good = sum(1 for _, s, _ in items if s in ("有", "通过", "已查", "新"))
    level = "较充分" if good >= 4 else ("部分" if good >= 2 else "不足")
    return {"level": level, "items": items}


# ---------- JPIS-RANKING-006：价格说明状态、可比成交质量、A/B 榜 ----------
SOI_STATUS = ("有可比成交", "中介注明无可比成交", "PDF解析失败", "尚未获取价格说明", "可比成交质量不足")


def soi_status(c, pid: str, valid_n: int, raw_n: int, text_of=None) -> str:
    """区分五种状态。PDF 乱码不能当成没有成交记录。"""
    doc = c.execute("SELECT local_path FROM listing_documents WHERE property_id=? AND kind='soi' ORDER BY id DESC LIMIT 1", (pid,)).fetchone()
    if not doc:
        return "尚未获取价格说明"
    if raw_n > 0:
        return "有可比成交" if valid_n >= 2 else "可比成交质量不足"
    text = ""
    path = doc["local_path"] if hasattr(doc, "keys") else doc[0]
    try:
        text = text_of(path) if text_of else (soi_pdf_text(path) if path and Path(path).exists() else "")
    except Exception:  # noqa: BLE001
        text = ""
    letters = sum(ch.isalpha() for ch in text)
    if not text.strip() or letters < 0.3 * len(text.strip()) or "Comparable" not in text:
        return "PDF解析失败"
    seg = text[text.find("Comparable property 1"):] if "Comparable property 1" in text else text[text.find("Comparable"):]
    if re.search(r"Address\s+N/?A", seg) or "no comparable" in seg.lower():
        return "中介注明无可比成交"
    return "PDF解析失败"


def soi_pdf_text(path) -> str:
    from .adapters import soi as _S
    return _S.pdf_text(path)


def comp_quality(c, pid: str, subject_land: float | None, today: str, max_age_days: int = 183) -> dict:
    """可比成交有效性：时效（6 个月内，按价格说明法定口径）+ 相似度（土地面积在 0.6–1.67 倍内）。只数有效的。"""
    from datetime import date
    rows = c.execute("""SELECT s.address, s.sold_date, s.price, s.land_sqm, cs.adjusted_price FROM comparable_sales cs
                        JOIN sold_properties s ON s.id=cs.sold_id WHERE cs.subject_property_id=?""", (pid,)).fetchall()
    t = date.fromisoformat(today)
    valid, why = [], []
    for r in rows:
        age = (t - date.fromisoformat(r["sold_date"])).days if r["sold_date"] else None
        ratio = (r["land_sqm"] / subject_land) if (r["land_sqm"] and subject_land) else None
        bad = []
        if age is None or age > max_age_days:
            bad.append("超过 6 个月" if age else "无成交日期")
        if ratio is None:
            bad.append("缺土地面积")
        elif not (0.6 <= ratio <= 1.67):
            bad.append(f"土地相差过大（{ratio:.1f} 倍）")
        (why if bad else valid).append(r if not bad else f"{r['address']}：{'、'.join(bad)}")
    return {"raw_n": len(rows), "valid_n": len(valid), "excluded": why,
            "valid_prices": [r["adjusted_price"] for r in valid if r["adjusted_price"]]}


def confidence_label(a: dict) -> str:
    ev = a.get("evidence_meta") or {}
    vn = ev.get("valid_n", 0)
    geo = bool((a.get("extra") or {}).get("zones"))
    indep = (a.get("cross_check") or {}).get("independent")
    if vn >= 5 and geo and indep:
        return "高"
    if vn >= 2 and geo:
        return "中"
    return "低"


def a_list_ok(a: dict) -> tuple[bool, list[str]]:
    """A 榜门槛：≥2 笔有效可比成交、政府规划/灾害初查完成、土地面积核实、房屋基本信息已知、未被否决。返回 (是否入选, 缺的项)。"""
    miss = []
    ev = a.get("evidence_meta") or {}
    if ev.get("valid_n", 0) < 2:
        miss.append(f"有效可比成交 {ev.get('valid_n', 0)} 笔（{ev.get('soi_status', '—')}）")
    if not (a.get("extra") or {}).get("zones"):
        miss.append("政府规划和灾害风险未查")
    land = next((x for x in (a.get("checks") or []) if x["item"] == "实际可用面积"), None)
    if not land or land["status"] == "风险" or "缺政府地块" in land["detail"]:
        miss.append("土地面积未核实或与挂牌不符")
    if not ev.get("beds") and a.get("prop_type") == "house":
        miss.append("房屋基本信息（房间数/面积）缺")
    if a.get("prop_type") == "townhouse":
        t = next((x for x in (a.get("checks") or []) if x["item"] == "产权类型"), None)
        if t and t["status"] == "风险":
            miss.append("分层产权/共有财产待核")
    if (a.get("score") or {}).get("status") == "否决":
        miss.append("有否决项")
    return (not miss, miss)


def b_list_ok(a: dict) -> bool:
    """B 榜（潜在捡漏）：指导价明显低于模型（预计成交/模型 ≤0.9）或土地性价比突出（≥0.7），且升值潜力不差（≥0.5）。"""
    s = a.get("subscores") or {}
    mexp = (a.get("fair") or {}).get("model")
    pr = a.get("prices") or {}
    cheap = bool(mexp and pr.get("expected_sale") and pr["expected_sale"] / mexp <= 0.9)
    return (cheap or (s.get("land_value") or 0) >= 0.7) and (s.get("growth_potential") or 0) >= 0.5
