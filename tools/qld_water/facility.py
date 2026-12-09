"""私人码头 / 浮桥三态判定：存在、合法、实际可用，三者分开，不得互相推出。

输入（房源记录的 `facility` 字段，全部可缺省）：
  frontage:  "direct" | "across_road" | "none" | None       后院是否直接临水
  access:    "private" | "shared" | "public" | "none" | None 泊位类型（广告或核实）
  exists:    "advertised" | "verified" | "absent" | None     码头 / 浮桥是否存在（广告 ≠ 核实）
  legal:     "approval_found" | "no_record" | "unknown" | None 审批记录（tidal works 等）
  usable:    "verified" | "limited" | "unknown" | None        船舶实际可用（水深、潮汐、桥梁净高）
  water_view: bool                                           只有水景

输出标签（互斥，按证据强度从低到高）：
  water_view_only        水景房：不临水或只是看到水
  waterfront_no_mooring  临水但无码头 / 浮桥
  public_mooring_access  只有公共码头使用权
  shared_mooring         共用浮桥（社区、楼盘或邻居共用）
  private_advertised     私人浮桥仅见于广告，未核实
  private_exists         实地 / 影像 / 官方资料核实存在，合法性未知
  private_legal          找到审批记录，可用性未核实
  private_legal_usable   存在 + 合法 + 通航条件核实
  unknown                资料不足
"""
from __future__ import annotations

LABELS_ZH = {
    "water_view_only": "水景房（非临水）",
    "waterfront_no_mooring": "临水无码头",
    "public_mooring_access": "仅公共码头使用权",
    "shared_mooring": "共用浮桥",
    "private_advertised": "私人浮桥（仅广告，未核实）",
    "private_exists": "私人浮桥（存在已核实，合法未知）",
    "private_legal": "私人浮桥（合法已核实，可用未知）",
    "private_legal_usable": "私人浮桥（存在、合法、可用均核实）",
    "unknown": "未知",
}


def classify(f: dict | None) -> dict:
    """返回 {label, label_zh, exists, legal, usable, gaps}。gaps 列出还没核实的项。"""
    f = f or {}
    frontage, access = f.get("frontage"), f.get("access")
    exists, legal, usable = f.get("exists"), f.get("legal") or "unknown", f.get("usable") or "unknown"
    gaps = []
    if frontage is None:
        gaps.append("后院是否直接临水未核实（须看地块边界）")
    if frontage in ("none", "across_road") or (f.get("water_view") and frontage != "direct"):
        label = "water_view_only"
    elif access == "public":
        label = "public_mooring_access"
    elif access == "shared":
        label = "shared_mooring"
    elif exists == "absent" or access == "none":
        label = "waterfront_no_mooring"
    elif exists == "advertised":
        label = "private_advertised"
    elif exists == "verified":
        if legal == "approval_found" and usable == "verified":
            label = "private_legal_usable"
        elif legal == "approval_found":
            label = "private_legal"
        else:
            label = "private_exists"
    else:
        label = "unknown"
    if label.startswith("private") or label == "shared_mooring":
        if exists != "verified":
            gaps.append("码头存在仅凭广告")
        if legal != "approval_found":
            gaps.append("码头审批记录未找到（不得默认合法）")
        if usable != "verified":
            gaps.append("通航条件（水深、潮汐、桥梁净高）未核实（不得默认可用）")
    return {"label": label, "label_zh": LABELS_ZH[label], "exists": exists or "unknown", "legal": legal,
            "usable": usable, "gaps": gaps}


def from_listing_text(text: str) -> dict:
    """从广告文字粗分类（只给出 exists=advertised，不能给出合法或可用）。"""
    t = (text or "").lower()
    f: dict = {}
    if any(k in t for k in ("shared pontoon", "communal pontoon", "shared jetty")):
        f.update(access="shared", exists="advertised")
    elif any(k in t for k in ("pontoon", "jetty", "private mooring", "boat lift")):
        f.update(access="private", exists="advertised")
    if any(k in t for k in ("waterfront", "quay line", "quayline", "canal front", "water frontage", "deep water")):
        f["frontage"] = "direct"
    elif "water view" in t:
        f["water_view"] = True
    return f
