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
