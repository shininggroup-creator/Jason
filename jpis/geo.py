"""纯 Python 几何工具（不依赖 shapely）：点在多边形内、地块面积、形状紧凑度、近似临街宽度与进深。坐标为经纬度（GDA2020）。"""
from __future__ import annotations

import math

R = 6_371_008.8


def _xy(ring, lat0):
    k = math.cos(math.radians(lat0))
    return [(math.radians(x) * R * k, math.radians(y) * R) for x, y in ring]


def _ring_contains(ring, x, y) -> bool:
    inside = False
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-15) + x1:
            inside = not inside
    return inside


def _polys(geom):
    if geom["type"] == "Polygon":
        return [geom["coordinates"]]
    if geom["type"] == "MultiPolygon":
        return geom["coordinates"]
    return []


def contains(geom: dict, lon: float, lat: float) -> bool:
    for poly in _polys(geom):
        if _ring_contains(poly[0], lon, lat) and not any(_ring_contains(h, lon, lat) for h in poly[1:]):
            return True
    return False


def _area(pts):
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]))) / 2


def _perim(pts):
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:] + pts[:1]))


def shape(geom: dict) -> dict | None:
    """地块面积（m²）、紧凑度（1 = 圆；矩形 2:1 约 0.70；狭长或不规则更低）、最小外接矩形的短边与长边（近似临街宽和进深）。"""
    polys = _polys(geom)
    if not polys:
        return None
    lat0 = polys[0][0][0][1]
    area = perim = 0.0
    pts_all = []
    for poly in polys:
        outer = _xy(poly[0], lat0)
        if outer and outer[0] == outer[-1]:
            outer = outer[:-1]
        area += _area(outer) - sum(_area(_xy(h, lat0)) for h in poly[1:])
        perim += _perim(outer)
        pts_all += outer
    best = None
    for (x1, y1), (x2, y2) in zip(pts_all, pts_all[1:] + pts_all[:1]):  # 旋转卡尺近似：按每条边方向求外接矩形
        a = math.atan2(y2 - y1, x2 - x1)
        c, s = math.cos(a), math.sin(a)
        us = [x * c + y * s for x, y in pts_all]
        vs = [-x * s + y * c for x, y in pts_all]
        w, h = max(us) - min(us), max(vs) - min(vs)
        if best is None or w * h < best[0]:
            best = (w * h, min(w, h), max(w, h))
    return {"area_sqm": round(area), "compactness": round(4 * math.pi * area / perim ** 2, 2) if perim else None,
            "width_m": round(best[1], 1) if best else None, "depth_m": round(best[2], 1) if best else None,
            "rect_fill": round(area / best[0], 2) if best and best[0] else None, "parts": len(polys)}


# ---- 地块与规划面的空间关系（LIVE-013）----
TOUCH_TOL_M = 1.0   # 地籍与规划图层的数字化误差容差；只用于判定“相接”，不是风险距离阈值


def _local(geom, lon0, lat0):
    k = math.cos(math.radians(lat0))
    f = lambda p: ((math.radians(p[0] - lon0)) * R * k, (math.radians(p[1] - lat0)) * R)
    return [[[f(p) for p in ring] for ring in poly] for poly in _polys(geom)]


def _in(polys, x, y) -> bool:
    return any(_ring_contains(p[0], x, y) and not any(_ring_contains(h, x, y) for h in p[1:]) for p in polys)


def _seg_dist(p, a, b) -> float:
    (px, py), (ax, ay), (bx, by) = p, a, b
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / ((dx * dx + dy * dy) or 1e-15)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def _edges(polys):
    for poly in polys:
        for ring in poly:
            for a, b in zip(ring, ring[1:]):
                yield a, b


def _clip_edges(polys, box):
    """只保留与 box=(x0,y0,x1,y1) 相交的边：大面（几万个顶点）只算地块附近的部分。"""
    return [(c, d) for c, d in _edges(polys) if not (max(c[0], d[0]) < box[0] or min(c[0], d[0]) > box[2]
                                                       or max(c[1], d[1]) < box[1] or min(c[1], d[1]) > box[3])]


def _bdist(p, edges) -> float:
    return min((_seg_dist(p, a, b) for a, b in edges), default=float("inf"))


def _penetrates(P, F, box, step: float = 0.5) -> bool:
    """网格没采到点时补判：沿 F 的边每 step 米取点，落在地块内且离地块边界超过 TOUCH_TOL_M → 真实重叠
    （窄条横穿）；地块顶点落在 F 内且离 F 边界超过 TOUCH_TOL_M 同理（小块重叠）。边界数字化误差不会被当成重叠。"""
    pe, fe = list(_edges(P)), _clip_edges(F, box)
    for a, b in fe:
        n = max(1, int(math.dist(a, b) / step))
        for i in range(n + 1):
            q = (a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)
            if box[0] <= q[0] <= box[2] and box[1] <= q[1] <= box[3] and _in(P, *q) and _bdist(q, pe) > TOUCH_TOL_M:
                return True
    return any(_in(F, *q) and _bdist(q, fe) > TOUCH_TOL_M for poly in P for q in poly[0])


def _min_dist(pa, pb, box=None) -> float:
    ea = list(_edges(pa))
    eb = _clip_edges(pb, box) if box else list(_edges(pb))
    best = float("inf")
    for a, b in ea:
        for c, d in eb:
            best = min(best, _seg_dist(a, c, d), _seg_dist(b, c, d), _seg_dist(c, a, b), _seg_dist(d, a, b))
    return best


def relation(parcel: dict, feature: dict, lon: float, lat: float, samples: int = 1600) -> dict:
    """地块与一个规划面的关系：point_in（地址点在面内）/ overlap（地块部分在面内，地址点不在）/
    touch（不重叠，边界相距 ≤ TOUCH_TOL_M）/ near（不接触，给出最近距离）。overlap_pct 为地块面积落在面内的比例（网格采样）。"""
    P, F = _local(parcel, lon, lat), _local(feature, lon, lat)
    pts = [q for poly in P for q in poly[0]]
    if not pts or not F:
        return {"relation": "unknown", "overlap_pct": None, "distance_m": None}
    x0, x1 = min(q[0] for q in pts), max(q[0] for q in pts)
    y0, y1 = min(q[1] for q in pts), max(q[1] for q in pts)
    step = max(0.3, math.sqrt((x1 - x0) * (y1 - y0) / samples))
    inside = hit = 0
    y = y0 + step / 2
    while y < y1:
        x = x0 + step / 2
        while x < x1:
            if _in(P, x, y):
                inside += 1
                hit += _in(F, x, y)
            x += step
        y += step
    pct = round(100 * hit / inside, 1) if inside else 0.0
    if _in(F, 0.0, 0.0):
        return {"relation": "point_in", "overlap_pct": pct, "distance_m": 0.0}
    area = inside * step * step
    if pct >= 1.0 and hit * step * step >= 5.0:      # 至少 1% 且 5 m²，避免边界误差当成重叠
        return {"relation": "overlap", "overlap_pct": pct, "distance_m": 0.0}
    box = (x0 - 300, y0 - 300, x1 + 300, y1 + 300)
    if not hit and _penetrates(P, F, (x0, y0, x1, y1)):
        return {"relation": "overlap", "overlap_pct": None, "distance_m": 0.0, "parcel_area_m2": round(area),
                "note": "重叠面积小于采样精度（窄条横穿或小块重叠），比例未测出"}
    d = 0.0 if hit else _min_dist(P, F, box)
    return {"relation": "touch" if d <= TOUCH_TOL_M else "near", "overlap_pct": pct, "distance_m": round(d, 1),
            "parcel_area_m2": round(area)}
