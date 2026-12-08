"""维州公立学校学区（DataVic，教育部 School Zones，CC BY 4.0）。只给出学区归属，不给学校好坏评价。

数据文件需先下载到私密缓存目录（`download`），之后离线查询。
"""
from __future__ import annotations

import json
import urllib.request
import zipfile
from pathlib import Path

from .. import geo

ZONES_2027_URL = "https://content.vic.gov.au/sites/default/files/2026-10/dv419_DataVic_School_Zones_2027_MAR26_0.zip"
LAYERS = {"primary": "Primary_Integrated_2027.geojson", "year7": "Secondary_Integrated_Year7_2027.geojson"}


def download(cache_dir: Path, url: str = ZONES_2027_URL) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    p = cache_dir / "schoolzones2027.zip"
    if not p.exists():
        req = urllib.request.Request(url, headers={"User-Agent": "JPIS/0.1"})
        with urllib.request.urlopen(req, timeout=120) as r:
            p.write_bytes(r.read())
    return p


class SchoolZones:
    def __init__(self, zip_path: Path | None = None, layers: dict | None = None):
        """layers：{"primary": geojson dict, ...}；测试时直接传入。"""
        self.layers = layers or {}
        if zip_path:
            z = zipfile.ZipFile(zip_path)
            for k, name in LAYERS.items():
                self.layers[k] = json.loads(z.read(name))

    def lookup(self, lat: float, lon: float) -> dict:
        out = {}
        for k, gj in self.layers.items():
            out[k] = [f["properties"].get("School_Name") for f in gj["features"] if f.get("geometry") and geo.contains(f["geometry"], lon, lat)]
        return out
