"""每套房 12 项必查（JPIS-WATER-001 第四节）。缺失或未提供证据的项一律 unknown，不默认合法或安全。

房源记录 `checks` 字段：{"W01": {"status": "ok"|"issue"|"unknown", "note": str, "source": url}, ...}
"""
from __future__ import annotations

import os

CHECKLIST_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                              "config", "qld_water_checklist.json")

ITEMS = [
    ("W01", "listing", "真实挂牌状态"),
    ("W02", "basics", "价格、土地及建筑信息"),
    ("W03", "comps", "可比历史成交"),
    ("W04", "boundary", "地块实际边界（是否真正直通水面）"),
    ("W05", "flood", "洪水及风暴潮风险"),
    ("W06", "approval", "私人码头和浮桥审批"),
    ("W07", "water_rights", "水域使用权及相关许可"),
    ("W08", "navigation", "航道、水深、潮汐、桥梁净高"),
    ("W09", "wall", "护岸墙及码头维护责任"),
    ("W10", "repair_cost", "水岸设施修复及潜在成本"),
    ("W11", "title_planning", "产权限制及规划覆盖层"),
    ("W12", "low_price", "低挂牌价格是否由隐藏风险解释"),
]
IDS = [i for i, _, _ in ITEMS]
NAME = {i: n for i, _, n in ITEMS}
VALID = {"ok", "issue", "unknown"}

# 模型 A（常规住宅分析）只看这些项；其余是水岸专项，用来比较两个模型发现风险的差异
MODEL_A_ITEMS = {"W01", "W02", "W03", "W05", "W11", "W12"}

# 转成侦察大脑 gaps 清单（格式同 config/recon_domain_checklists.json）
RECON_CHECKLIST = {"checklists": {"qld_waterfront": {"title": "昆州水岸住宅", "items": [
    {"id": "W04", "kw": "边界|地籍|DCDB|lot|boundary", "risk": "地块边界是否到水面（中间是否隔着公共保留地）"},
    {"id": "W05", "kw": "洪水|风暴潮|storm tide|flood", "risk": "洪水及风暴潮"},
    {"id": "W06", "kw": "审批|tidal works|批准|approval", "risk": "码头 / 浮桥审批"},
    {"id": "W07", "kw": "水域使用权|海床|许可|allocation|lease", "risk": "水域与州有海床使用权"},
    {"id": "W08", "kw": "水深|潮汐|桥|净高|航道|draft|bridge", "risk": "航道、水深、潮汐、桥梁净高"},
    {"id": "W09", "kw": "护岸墙|revetment|维护责任", "risk": "护岸墙和码头维护责任"},
    {"id": "W10", "kw": "修复|更换|维修成本|repair", "risk": "水岸设施修复成本"},
    {"id": "W11", "kw": "产权|地役权|规划|覆盖层|overlay|easement", "risk": "产权限制与规划覆盖层"},
]}}}


def normalize(checks: dict | None) -> dict:
    """补齐 12 项；未提供、状态非法或 ok 但无来源的项降为 unknown（不凭空认定）。"""
    out = {}
    checks = checks or {}
    for i in IDS:
        c = dict(checks.get(i) or {})
        st = c.get("status")
        if st not in VALID:
            st = "unknown"
        if st == "ok" and not c.get("source"):
            st = "unknown"
            c["note"] = (c.get("note") or "") + "（无来源，降为未知）"
        out[i] = {"status": st, "note": c.get("note", ""), "source": c.get("source", "")}
    return out


def summary(checks: dict, items=None) -> dict:
    items = set(items or IDS)
    n = normalize(checks)
    s = {"ok": [], "issue": [], "unknown": []}
    for i in IDS:
        if i in items:
            s[n[i]["status"]].append(i)
    s["coverage"] = round(len(s["ok"] + s["issue"]) / max(len(items), 1), 2)
    return s


RECON_KW = {it["id"]: it["kw"].split("|")[0] for it in RECON_CHECKLIST["checklists"]["qld_waterfront"]["items"]}
