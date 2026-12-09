"""维州政府开放数据（Vicmap，CC BY 4.0）：地址定位、规划分区、规划叠加层、山火易发区、地块轮廓。

只读公开 WFS 接口，不需要密钥；限速 1 秒一次。叠加层到风险的映射是筛选规则，最终以 Section 32 和律师意见为准。
"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request

from .. import geo
from .base import RateLimiter

WFS = "https://opendata.maps.vic.gov.au/geoserver/wfs"
UA = "JPIS/0.1 (private property research; respects rate limits)"
_rl = RateLimiter(1.0)

# 叠加层代码前缀 → (风险类型, 严重程度, 中文说明)
OVERLAY_RISK = {
    "FO": ("flood", "veto", "洪泛通道叠加层（Floodway）"),
    "RFO": ("flood", "veto", "乡村洪泛通道叠加层"),
    "LSIO": ("flood", "verify", "土地易淹叠加层（LSIO）：须查淹水深度、地面标高与保险"),
    "SBO": ("flood", "verify", "特殊建筑叠加层（地表排水易淹）：须查排水与保险"),
    "BMO": ("bushfire", "verify", "山火管理叠加层：加建、重建成本高，保险可能更贵"),
    "WMO": ("bushfire", "verify", "野火管理叠加层（旧代码）"),
    "EAO": ("contamination", "verify", "环境审计叠加层：可能有土壤污染，敏感用途须先审计"),
    "HO": ("planning", "verify", "文物保护叠加层：拆建、改外观受限"),
    "VPO": ("planning", "info", "植被保护叠加层：砍树须许可"),
    "SLO": ("planning", "info", "重要景观叠加层"),
    "ESO": ("planning", "info", "环境重要性叠加层"),
    "NCO": ("planning", "info", "邻里特色叠加层：建筑形式受限"),
    "DDO": ("planning", "info", "设计开发叠加层：高度、退界等限制"),
    "DPO": ("planning", "info", "开发规划叠加层"),
    "PAO": ("planning", "verify", "公共征地叠加层：可能被政府征用部分土地"),
    "SCO": ("planning", "info", "特定控制叠加层"),
    "PO": ("planning", "info", "停车叠加层"),
    "DCPO": ("planning", "info", "开发捐款叠加层"),
    "IPO": ("planning", "info", "附带规划叠加层"),
    "AEO": ("noise", "verify", "机场环境（噪音）叠加层"),
    "MAEO": ("noise", "verify", "墨尔本机场环境叠加层（噪音）"),
    "BAO": ("planning", "info", "建筑缓冲叠加层"),
}
ZONE_NOTE = {
    "NRZ": "邻里住宅区：通常最多 2 栋、限高 9 米，细分潜力有限，但街区稳定",
    "GRZ": "普通住宅区：可做 2–3 栋联排，细分潜力中等",
    "RGZ": "住宅增长区：允许较高密度，周边可能建公寓",
    "MUZ": "混合用途区",
    "TZ": "城镇区",
    "LDRZ": "低密度住宅区",
    "UGZ": "城市增长区",
    "ACZ": "活动中心区：附近可能有高密度开发",
}


def _fetch(url: str, timeout: int = 40) -> dict:
    _rl.wait()
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def wfs(layer: str, cql: str, props: str | None = None, count: int = 50, fetch=_fetch) -> list[dict]:
    q = {"service": "WFS", "version": "2.0.0", "request": "GetFeature", "outputFormat": "application/json",
         "typeNames": f"open-data-platform:{layer}", "count": count, "CQL_FILTER": cql}
    if props:
        q["propertyName"] = props
    return fetch(WFS + "?" + urllib.parse.urlencode(q)).get("features", [])


ABBR = {"st": "street", "rd": "road", "ave": "avenue", "av": "avenue", "ct": "court", "cres": "crescent", "cr": "crescent",
        "gr": "grove", "gve": "grove", "cl": "close", "dr": "drive", "pde": "parade", "pl": "place", "tce": "terrace", "hwy": "highway"}


def ezi_prefix(address: str) -> str:
    """'138 Wilson St, Cheltenham' → '138 WILSON STREET CHELTENHAM'（Vicmap ezi_address 前缀，不含邮编）。"""
    a = re.sub(r"\s+", " ", address.replace(",", " ")).strip()
    words = [ABBR.get(w.lower().rstrip("."), w) for w in a.split(" ")]
    return " ".join(words).upper().replace("'", "''")


def geocode(address: str, fetch=_fetch) -> dict | None:
    pre = ezi_prefix(address)
    feats = wfs("address", f"ezi_address LIKE '{pre} %' OR ezi_address = '{pre}'", "ezi_address,property_pfi,geom", 5, fetch)
    if not feats:
        return None
    f = feats[0]
    lon, lat = f["geometry"]["coordinates"][:2]
    return {"lat": lat, "lon": lon, "property_pfi": f["properties"].get("property_pfi"), "ezi": f["properties"]["ezi_address"],
            "matches": len(feats)}


def planning(lat: float, lon: float, fetch=_fetch) -> dict:
    pt = f"INTERSECTS(geom,POINT({lat} {lon}))"
    zones = [f["properties"] for f in wfs("plan_zone", pt, "zone_code,zone_description,lga", 10, fetch)]
    ovs = [f["properties"] for f in wfs("plan_overlay", pt, "zone_code,zone_description,lga", 50, fetch)]
    bpa = wfs("bushfire_prone_area", pt, "lga_name", 1, fetch)
    return {"zones": zones, "overlays": ovs, "bushfire_prone": bool(bpa)}


def parcel_feature(property_pfi: str, fetch=_fetch) -> dict | None:
    feats = wfs("v_property_mp", f"prop_pfi='{property_pfi}'", "prop_pfi,prop_property_type,geom", 5, fetch)
    return feats[0] if feats else None


def parcel(property_pfi: str, fetch=_fetch, feature: dict | None = None) -> dict | None:
    f = feature or parcel_feature(property_pfi, fetch)
    if not f:
        return None
    feats = [f]
    s = geo.shape(feats[0]["geometry"])
    if s:
        s["property_type_code"] = feats[0]["properties"].get("prop_property_type")
    return s


def risks_from(plan: dict, shp: dict | None = None, listed_land: float | None = None) -> list[dict]:
    """把规划与地块信息转成风险条目（veto / verify / info）。"""
    out = []
    for o in plan.get("overlays", []):
        code = o.get("zone_code") or ""
        base = re.match(r"[A-Z]+", code)
        key = base.group(0) if base else code
        rt, sev, note = OVERLAY_RISK.get(key, ("planning", "info", "其他叠加层"))
        out.append({"risk_type": rt, "severity": sev, "detail": f"{code} {note}（{o.get('zone_description', '')}）"})
    if plan.get("bushfire_prone"):
        out.append({"risk_type": "bushfire", "severity": "verify", "detail": "位于山火易发区（BPA）：新建/加建须按 BAL 标准，保险可能更贵"})
    for z in plan.get("zones", []):
        code = z.get("zone_code") or ""
        key = re.match(r"[A-Z]+", code)
        key = key.group(0) if key else code
        if key in ("IN1Z", "IN2Z", "IN3Z", "INZ") or code.startswith("IN"):
            out.append({"risk_type": "planning", "severity": "verify", "detail": f"地址落在工业区 {code}"})
        else:
            out.append({"risk_type": "zone", "severity": "info", "detail": f"{code} {ZONE_NOTE.get(key, z.get('zone_description', ''))}"})
    if shp:
        if shp.get("compactness") is not None and shp["compactness"] < 0.45:
            out.append({"risk_type": "lot_shape", "severity": "info",
                        "detail": f"地块形状不规则或狭长（紧凑度 {shp['compactness']}，约 {shp['width_m']}×{shp['depth_m']} 米），实际可用面积可能偏小"})
        if listed_land and shp.get("area_sqm") and abs(shp["area_sqm"] - listed_land) / listed_land > 0.15:
            out.append({"risk_type": "land_area", "severity": "verify",
                        "detail": f"政府地块面积约 {shp['area_sqm']} m²，与挂牌 {listed_land:.0f} m² 相差超过 15%（可能是多块产权、共用车道或数据差异）"})
    return out


# ---- 地块范围空间核查（LIVE-013）----
SPATIAL_LAYERS = ("plan_zone", "plan_overlay", "bushfire_prone_area")
QUERY_PAD_DEG = 0.0004   # 查询范围：地块外接框四周各扩约 35–45 米；只决定取哪些面，不是风险判定阈值


def spatial(parcel_geom: dict | None, lat: float, lon: float, pfi: str | None = None, fetch=_fetch) -> dict | None:
    """按完整地块（而不是地址点）查询规划分区、叠加层和山火易发区，并区分 point_in / overlap / touch / near。
    取不到地块边界时返回 None：调用方不得据地址点结果宣称整个地块无风险。"""
    from datetime import datetime, timezone
    if not parcel_geom or not geo._polys(parcel_geom):
        return None
    pts = [p for poly in geo._polys(parcel_geom) for p in poly[0]]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    d = QUERY_PAD_DEG
    box = (min(ys) - d, min(xs) - d, max(ys) + d, max(xs) + d)
    bbox = f"BBOX(geom,{box[0]},{box[1]},{box[2]},{box[3]})"   # EPSG:4326，纬度在前
    rel, truncated = [], []
    for layer in SPATIAL_LAYERS:
        props = "zone_code,zone_description,geom" if layer != "bushfire_prone_area" else "geom"
        feats = wfs(layer, bbox, props, 60, fetch)
        if len(feats) >= 60:
            truncated.append(layer)
        for f in feats:
            code = (f.get("properties") or {}).get("zone_code") or ("BPA" if layer == "bushfire_prone_area" else "?")
            r = geo.relation(parcel_geom, f["geometry"], lon, lat) if f.get("geometry") else {"relation": "unknown", "overlap_pct": None, "distance_m": None}
            rel.append({"layer": layer, "code": code, "description": (f.get("properties") or {}).get("zone_description"), **r})
    rank = {"point_in": 0, "overlap": 1, "touch": 2, "near": 3, "unknown": 4}
    best = {}
    for r in rel:                                    # 同一图层同一代码可能拆成多个面：保留最强关系
        k = (r["layer"], r["code"])
        if k not in best or (rank[r["relation"]], r.get("distance_m") or 0) < (rank[best[k]["relation"]], best[k].get("distance_m") or 0):
            best[k] = r
    return {"relations": sorted(best.values(), key=lambda r: (r["layer"], rank[r["relation"]], r["code"])),
            "meta": {"source": "Vicmap opendata WFS (opendata.maps.vic.gov.au)", "layers": list(SPATIAL_LAYERS),
                     "pfi": pfi, "crs": "EPSG:4326", "datum_note": "Vicmap 原始基准为 GDA2020，经纬度按 EPSG:4326 读取（差异约 1–2 米，在相接容差内）", "query_bbox": box, "address_point": [lat, lon],
                     "queried_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "data_version": "WFS 未提供图层更新日期", "touch_tolerance_m": geo.TOUCH_TOL_M,
                     "truncated_layers": truncated, "complete": not truncated and all(r["relation"] != "unknown" for r in rel)}}


def _is_industrial(code: str) -> bool:
    return bool(re.match(r"IN[0-9]?Z", code or ""))


def spatial_risks(sp: dict | None) -> list[dict]:
    """把地块范围核查转成“人工复核”提示（severity=info：不进否决、不扣分）。只报地址点查询漏掉的情况。"""
    if sp is None:
        return [{"risk_type": "spatial", "severity": "info",
                 "detail": "【待核实】地块边界未取得：规划结果只代表地址点，不能说明整个地块无风险"}]
    out = []
    for r in sp["relations"]:
        code, rel = r["code"], r["relation"]
        if r["layer"] == "plan_zone" and _is_industrial(code) and rel != "point_in":
            where = {"overlap": (f"部分地块（约 {r['overlap_pct']}%）位于工业区 {code}" if r.get("overlap_pct") is not None else f"部分地块（比例很小，未测出）位于工业区 {code}"),
                     "touch": f"地块边界与工业区 {code} 相接",
                     "near": f"工业区 {code} 在地块外约 {r['distance_m']} 米，不接触"}[rel]
            out.append({"risk_type": "spatial", "severity": "info",
                        "detail": f"【需人工复核】{where}；须实地核实相邻用途和作业时间。工业区邻接不等于噪音、污染或贬值，影响需独立证据"})
        elif r["layer"] in ("plan_overlay", "bushfire_prone_area") and rel == "overlap":
            key = re.match(r"[A-Z]+", code)
            note = OVERLAY_RISK.get(key.group(0) if key else code, (None, None, "山火易发区" if code == "BPA" else "规划叠加层"))[2]
            out.append({"risk_type": "spatial", "severity": "info",
                        "detail": f"【需人工复核】部分地块（{'约 ' + str(r['overlap_pct']) + '%' if r.get('overlap_pct') is not None else '比例很小，未测出'}）位于 {code}（{note}），地址点不在其中，原查询未报"})
    return out
