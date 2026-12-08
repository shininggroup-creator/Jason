"""官方数据适配器：ABS（大墨尔本独立屋中位价与成交量、RPPI、CPI、维州失业率）与 RBA 现金利率。
复用 tools/mel_property/fetch_public 的取数函数。"""
from __future__ import annotations

import sqlite3
from typing import Iterable

from tools.mel_property import fetch_public as fp

from .base import Adapter, write_series


class _ABS(Adapter):
    name = ""

    def fetch(self) -> Iterable[dict]:
        return fp.fetch_abs(self.name)


class ABSResDwell(_ABS):
    source_id, name = "abs_res_dwell", "res_dwell"

    def store(self, c, rows) -> int:
        n = 0
        med = {r["period"]: r["value"] for r in rows if r["measure"] == "3"}
        cnt = {r["period"]: r["value"] for r in rows if r["measure"] == "1"}
        for p, v in med.items():
            # 千澳元 → 澳元；成交量少（初值季度）时降低可信度
            conf = 0.9 if cnt.get(p, 0) >= 12000 else 0.6
            n += write_series(c, "historical_prices", {"region": "Greater Melbourne", "dwelling_type": "house",
                              "series_type": "median", "freq": "Q"}, p, v * 1000, source_id=self.source_id,
                              confidence=conf, extra={"n_sales": int(cnt[p]) if p in cnt else None}) != "unchanged"
        c.commit()
        return n


class ABSRPPI(_ABS):
    source_id, name = "abs_rppi", "rppi"

    def store(self, c, rows) -> int:
        n = sum(write_series(c, "historical_prices", {"region": "Greater Melbourne", "dwelling_type": "house",
                "series_type": "index", "freq": "Q"}, r["period"], r["value"], source_id=self.source_id, confidence=0.95) != "unchanged"
                for r in rows)
        c.commit()
        return n


class ABSCPI(_ABS):
    source_id, name = "abs_cpi", "cpi"

    def store(self, c, rows) -> int:
        n = sum(write_series(c, "economic_indicators", {"indicator": "cpi", "region": "Melbourne", "freq": "Q"},
                r["period"], r["value"], source_id=self.source_id, confidence=0.95, extra={"unit": "index"}) != "unchanged" for r in rows)
        c.commit()
        return n


class ABSUnemp(_ABS):
    source_id, name = "abs_lf", "unemp_vic"

    def store(self, c, rows) -> int:
        n = sum(write_series(c, "economic_indicators", {"indicator": "unemployment_rate", "region": "VIC", "freq": "M"},
                r["period"], r["value"], source_id=self.source_id, confidence=0.95, extra={"unit": "%"}) != "unchanged" for r in rows)
        c.commit()
        return n


class RBACash(Adapter):
    source_id = "rba_f11"

    def fetch(self):
        return [{"period": k, "value": v} for k, v in fp.fetch_cash_rate().items()]

    def store(self, c, rows) -> int:
        n = sum(write_series(c, "economic_indicators", {"indicator": "cash_rate", "region": "AU", "freq": "M"},
                r["period"], r["value"], source_id=self.source_id, confidence=0.95, extra={"unit": "%"}) != "unchanged" for r in rows)
        c.commit()
        return n


ALL = [ABSResDwell, ABSRPPI, ABSCPI, ABSUnemp, RBACash]
