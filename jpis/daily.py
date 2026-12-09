"""每日确定性流水线（不调用 AI）：采集 → 筛选入库 → 价格说明下载与导入 → 政府数据补充 → 估值排名 → 与昨日比较 → 日报。

私人参数（预算、郊区数据、相邻区映射）由调用方传入；本模块不含任何私人数据。
每一步独立记录成功/失败，一步失败不阻止后续步骤，最终状态写入 status 字典。
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
import traceback
import urllib.parse
import urllib.request
from pathlib import Path

from . import diff, enrich, quality as Q, value as V
from .adapters import agency, soi as SOI

SOI_HOSTS = {"images.listonce.com.au", "images2.barryplant.com.au", "assets.boxdice.com.au"}
UA = "JPIS-personal-research/1.0 (respects robots.txt)"


class Steps:
    """记录每一步结果；失败不抛出，留给日报和提醒。"""

    def __init__(self):
        self.items: list[dict] = []

    def run(self, name: str, fn, *a, **kw):
        t0 = time.time()
        try:
            res = fn(*a, **kw)
            self.items.append({"step": name, "status": "ok", "secs": round(time.time() - t0, 1), "detail": _short(res)})
            return res
        except Exception as e:  # noqa: BLE001 — 每步隔离
            self.items.append({"step": name, "status": "failed", "secs": round(time.time() - t0, 1),
                               "error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-1500:]})
            return None

    @property
    def failed(self) -> list[dict]:
        return [x for x in self.items if x["status"] == "failed"]


def _short(res):
    if isinstance(res, tuple):
        return {"items": len(res[0]) if res and isinstance(res[0], list) else len(res)}
    if isinstance(res, dict) and len(res) > 12:
        return {"items": len(res)}
    if isinstance(res, dict):
        return {k: (v if not isinstance(v, (list, dict)) else (len(v) if isinstance(v, list) else _short(v))) for k, v in list(res.items())[:12]}
    if isinstance(res, list):
        return len(res)
    return res


# ---------- 采集与入库 ----------
def collect(c: sqlite3.Connection, cache_dir: Path, suburbs: set[str] | None, day: str, budget_high: float,
            max_pages: int = 300, agencies=None) -> dict:
    from .adapters import files
    res = agency.discover(agencies, suburbs, max_pages=max_pages, cache_path=cache_dir / "agency_cache.json")
    recs = res["records"]
    sale = [r for r in recs if (r.get("status") or "for_sale") in ("for_sale", "under_offer", "auction")]
    sold = [r for r in recs if r.get("status") == "sold"]
    keep, drop = agency.budget_filter(sale, budget_high)
    all_tsv = agency.write_tsv(recs, cache_dir / f"discover-{day}.tsv")
    keep_tsv = agency.write_tsv(keep + sold, cache_dir / f"discover-keep-{day}.tsv")
    imp = files.import_listings(c, keep_tsv, platform="agency", source_id="agency_pages", day=day, complete=False)
    stats = {k: {kk: vv for kk, vv in v.items() if kk != "errors"} | {"errors": v.get("errors", [])[:5]} for k, v in res["stats"].items()}
    return {"records": len(recs), "for_sale": len(sale), "sold_seen": len(sold), "kept": len(keep), "dropped": len(drop),
            "stats": stats, "import": imp, "tsv": str(all_tsv), "keep_tsv": str(keep_tsv),
            "field_coverage": agency.coverage(keep)}


# ---------- 价格说明 ----------
def _soi_urls(cache_dir: Path, day: str) -> dict[str, str]:
    import csv
    p = cache_dir / f"discover-keep-{day}.tsv"
    if not p.exists():
        return {}
    with p.open(encoding="utf-8") as fh:
        return {r["address"]: r["soi_url"] for r in csv.DictReader(fh, delimiter="\t") if r.get("soi_url")}


def fetch_sois(c: sqlite3.Connection, cache_dir: Path, day: str, limit: int = 120, delay: float = 2.5, fetch=None) -> dict:
    """下载新房源的价格说明 PDF（只限三个中介文件域名），导入可比成交并留档。已留档（同链接）的跳过。"""
    from .listings import property_id
    out = {"downloaded": 0, "imported": 0, "skipped": 0, "failed": []}
    soi_dir = cache_dir / "soi"
    soi_dir.mkdir(parents=True, exist_ok=True)
    Q.ensure(c)
    for addr, url in list(_soi_urls(cache_dir, day).items()):
        if out["downloaded"] >= limit:
            break
        pid = property_id(addr)
        if c.execute("SELECT 1 FROM listing_documents WHERE property_id=? AND kind='soi' AND url=?", (pid, url)).fetchone():
            out["skipped"] += 1
            continue
        host = urllib.parse.urlparse(url).hostname or ""
        if host not in SOI_HOSTS:
            out["failed"].append(f"{addr}：域名不在允许列表 {host}")
            continue
        try:
            data = fetch(url) if fetch else urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=40).read()
            if not data.startswith(b"%PDF"):
                raise ValueError("不是 PDF")
            f = soi_dir / (hashlib.sha256(url.encode()).hexdigest()[:16] + ".pdf")
            f.write_bytes(data)
            out["downloaded"] += 1
            row = c.execute("SELECT land_sqm FROM properties WHERE property_id=?", (pid,)).fetchone()
            text = SOI.pdf_text(f)
            enrich.import_soi(c, pid, f, url, row["land_sqm"] if row else None, text)
            d = SOI.parse(text)
            Q.save_document(c, pid, "soi", url, f, d.get("date_prepared") or day)
            letters = sum(ch.isalpha() for ch in text)
            if letters < 0.3 * max(1, len(text.strip())) or "Comparable" not in text:
                out["failed"].append(f"{addr}：价格说明 PDF 文字无法读取（字体编码），可比成交未导入")
            out["imported"] += 1
        except Exception as e:  # noqa: BLE001
            out["failed"].append(f"{addr}：{type(e).__name__}: {e}")
        if not fetch:
            time.sleep(delay)
    return out


# ---------- 政府数据补充（只补没查过的） ----------
def enrich_new(c: sqlite3.Connection, cache_dir: Path, limit: int = 150, only_ids: set | None = None) -> dict:
    from . import listings as L
    from .adapters import schools
    zones = schools.SchoolZones(schools.download(cache_dir))
    done = {r[0] for r in c.execute("SELECT DISTINCT property_id FROM property_geo")}
    n = {"ok": 0, "other": 0, "already": 0}
    for p in L.active_properties(c):
        if only_ids is not None and p["property_id"] not in only_ids:
            continue
        if p["property_id"] in done:
            n["already"] += 1
            continue
        if n["ok"] + n["other"] >= limit:
            break
        r = enrich.enrich_property(c, p["property_id"], p["address"], p.get("land_sqm"), zones)
        n["ok" if r["status"] == "ok" else "other"] += 1
    return n


def enrich_ranked(c: sqlite3.Connection, cache_dir: Path, analyses: list[dict], budget: float, top: int = 100, limit: int = 150,
                  townhouse_top: int = 30) -> dict:
    """按排名先后补政府数据：独立屋排名前 top、联排排名前 townhouse_top（联排单独排名）里还没查过的先查。"""
    ranked = [a for a in V.rank(analyses) if V.eligible(a, budget)]
    order = [a["property_id"] for a in ranked if a["prop_type"] != "townhouse"][:top]
    order += [a["property_id"] for a in ranked if a["prop_type"] == "townhouse"][:townhouse_top]
    done = {r[0] for r in c.execute("SELECT DISTINCT property_id FROM property_geo")}
    todo = [p for p in order if p not in done][:limit]
    r = enrich_new(c, cache_dir, limit=len(todo), only_ids=set(todo)) if todo else {"ok": 0, "other": 0, "already": len(order)}
    r["top_checked"] = sum(1 for p in order if p in done) + r.get("ok", 0)
    r["top"] = len(order)
    return r


def parcel_cache(c: sqlite3.Connection, cache_dir: Path) -> dict:
    p = cache_dir / "parcel_info.json"
    cache = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    for r in c.execute("SELECT property_id, property_pfi FROM property_geo WHERE property_pfi IS NOT NULL GROUP BY property_id"):
        if r["property_id"] in cache:
            continue
        try:
            cache[r["property_id"]] = Q.parcel_info(r["property_pfi"])
        except Exception:  # noqa: BLE001
            cache[r["property_id"]] = None
    p.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    return cache


# ---------- 估值排名 ----------
def _price_drop_pct(c, pid) -> float | None:
    rows = c.execute("SELECT guide_high FROM listing_history WHERE property_id=? AND guide_high IS NOT NULL ORDER BY observed_at", (pid,)).fetchall()
    if len(rows) < 2:
        return None
    first, last = rows[0][0], rows[-1][0]
    return round((first - last) / first * 100, 1) if last < first else None


def analyze_all(c: sqlite3.Connection, sub_of, neighbour_of, budget: float, finance: dict, parcels: dict,
                today: str, max_guide: float) -> tuple[list[dict], dict]:
    """对所有在售、在预算带、郊区有数据的独立屋/联排做分析。返回 (分析结果, 跳过原因计数)。"""
    from tools.mel_property.listings_db import parse_guide
    from . import listings as L
    props = L.active_properties(c)
    skip: dict[str, int] = {}
    cand = []
    for p in props:
        pt = (p.get("prop_type") or "house").lower()
        lo, hi = parse_guide(p.get("guide_text") or "")
        why = None
        if pt not in ("house", "townhouse"):
            why = f"类型 {pt}"
        elif hi is None and lo is None:
            why = "无价格"
        elif (lo or hi) > max_guide:
            why = "超预算"
        elif not p.get("land_sqm"):
            why = "无土地面积"
        elif sub_of(p.get("suburb")) is None:
            why = "郊区无研究数据"
        if why:
            skip[why] = skip.get(why, 0) + 1
            continue
        cand.append((p, pt, lo, hi))
    lands = sorted(float(p["land_sqm"]) for p, *_ in cand) or [0]
    out = []
    for p, pt, lo, hi in cand:
        pid = p["property_id"]
        land = float(p["land_sqm"])
        rec = {"address": p["address"], "suburb": p["suburb"], "guide_text": p.get("guide_text"), "sale_method": p.get("sale_method") or "",
               "land_sqm": land, "lo": lo, "hi": hi, "land_pct": sum(v < land for v in lands) / len(lands)}
        g = c.execute("SELECT parcel_json FROM property_geo WHERE property_id=? ORDER BY version DESC LIMIT 1", (pid,)).fetchone()
        shp = json.loads(g["parcel_json"]) if g and g["parcel_json"] not in (None, "null") else None
        chk = Q.title_checks(pt, parcels.get(pid), shp, land)
        cq = Q.comp_quality(c, pid, land, today)
        comps = SOI.comps_estimate(cq["valid_prices"]) if cq["valid_prices"] else None  # 只用有效（相似、6 个月内）的成交
        a = V.analyze(rec, sub_of(p["suburb"]), neighbour_of(p["suburb"]), enrich.vetoes_for(c, pid), finance=finance,
                      budget=budget, comps=comps, extra=enrich.geo_extra(c, pid), prop_type=pt,
                      citations=Q.comp_citations(c, pid), checks=chk, price_drop_pct=_price_drop_pct(c, pid))
        a["property_id"] = pid
        a["sale_status"] = p.get("status") or "unknown"
        a["evidence_meta"] = {"raw_n": cq["raw_n"], "valid_n": cq["valid_n"], "excluded": cq["excluded"][:3],
                              "soi_status": Q.soi_status(c, pid, cq["valid_n"], cq["raw_n"]), "beds": p.get("beds"),
                              "building_sqm": p.get("building_sqm")}
        V.finalize_prices(a)
        a["url"] = (p.get("urls") or [None])[0]
        out.append(a)
    return out, skip


def coverage_lines(col: dict | None, steps: Steps, skip: dict, n_ranked: int, target_suburbs: int | None,
                   max_pages: int = 300) -> list[str]:
    L = []
    if col:
        L.append(f"- 搜索范围：{target_suburbs or '全部'} 个目标郊区，四家中介官网（Jellis Craig、Barry Plant、Fletchers、Buxton）。")
        for k, v in col["stats"].items():
            errs = v.get("errors") or []
            L.append(f"- {k}：" + "，".join(f"{kk} {vv}" for kk, vv in v.items() if kk != "errors" and not isinstance(vv, (list, dict)))
                     + (f"；错误示例：{'；'.join(map(str, errs[:2]))}" if errs else ""))
        L.append(f"- 本次房源记录 {col['records']} 条：在售 {col['for_sale']}，看到已售 {col['sold_seen']}；预算和类型筛选后保留 {col['kept']}，去掉 {col['dropped']}。")
    else:
        L.append("- **今天采集失败或未运行**，以下排名基于上一次成功的数据。")
    ok = sum(1 for x in steps.items if x["status"] == "ok")
    L.append(f"- 数据更新成功率：{ok}/{len(steps.items)} 步成功" + (f"；失败：{'、'.join(x['step'] for x in steps.failed)}" if steps.failed else "") + "。")
    L.append(f"- 进入估值排名 {n_ranked} 套；未评：" + ("，".join(f"{k} {v}" for k, v in skip.items()) or "无") + "。")
    L += ["- **未覆盖**：realestate.com.au、domain.com.au（网站禁止抓取；Domain API 待 Jason 注册）；其他中介品牌（Ray White、Biggin & Scott、Harcourts、Noel Jones、Woodards 等）；目标郊区以外的地区。",
          f"- 采集是增量的（每家每天最多 {max_pages} 个详情页），不是全市场完整清单。"]
    return L


def watch_status(analyses: list[dict], budget: float) -> dict:
    """今天在库但因销售状态进观察名单的房源 {property_id: 状态}，供日报区分“转入观察”和“市场下架”。"""
    return {a["property_id"]: a.get("sale_status") or "unknown" for a in V.watch_list(analyses, budget) if a.get("property_id")}


def rank_ids(analyses: list[dict], budget: float) -> list[dict]:
    """供次日比较保存的精简排名。"""
    keep = ("property_id", "address", "prop_type", "prices", "tags", "class", "ratio", "url", "a_list", "b_list", "confidence_label", "sale_status")
    return [{k: a.get(k) for k in keep} | {"score_mid": a.get("mid")}
            for a in V.rank(analyses) if V.eligible(a, budget)]
