"""适配器框架：每个数据源独立运行、失败隔离、重试、限速、运行记录、增量写入（带版本）。"""
from __future__ import annotations

import json
import sqlite3
import time
import traceback
from dataclasses import dataclass, field
from typing import Callable, Iterable

from .. import sources
from ..db import now_utc


class SourceBlocked(RuntimeError):
    """来源被禁用或属于禁止访问（robots、人机验证、未授权）。"""


@dataclass
class Result:
    source_id: str
    status: str               # ok / failed / skipped
    records: int = 0
    error: str | None = None
    notes: list[str] = field(default_factory=list)


class RateLimiter:
    def __init__(self, min_interval_s: float, clock=time.monotonic, sleep=time.sleep):
        self.min = min_interval_s
        self.clock, self.sleep = clock, sleep
        self.last = None

    def wait(self):
        if self.last is not None:
            gap = self.clock() - self.last
            if gap < self.min:
                self.sleep(self.min - gap)
        self.last = self.clock()


class Adapter:
    source_id: str = ""
    max_retries: int = 2
    backoff_s: float = 2.0

    def fetch(self) -> Iterable[dict]:
        raise NotImplementedError

    def store(self, c: sqlite3.Connection, rows: Iterable[dict]) -> int:
        raise NotImplementedError


def run_adapter(c: sqlite3.Connection, ad: Adapter, sleep: Callable[[float], None] = time.sleep) -> Result:
    """运行单个适配器；任何异常都被记录并返回 failed，不向上抛出（保证其他来源继续运行）。"""
    start = now_utc()
    cur = c.execute("INSERT INTO job_runs(job, started_at, status) VALUES(?,?,?)", (f"collect:{ad.source_id}", start, "running"))
    run_id = cur.lastrowid
    c.commit()
    res = Result(ad.source_id, "failed")
    try:
        src = sources.get(c, ad.source_id)
        if src["access"] == "blocked" or not src["enabled"]:
            raise SourceBlocked(f"{ad.source_id} 已禁用或禁止访问：{src['terms_note']}")
        last_err = None
        for attempt in range(ad.max_retries + 1):
            try:
                rows = list(ad.fetch())
                break
            except SourceBlocked:
                raise
            except Exception as e:  # noqa: BLE001 — 网络错误等可重试
                last_err = e
                if attempt < ad.max_retries:
                    sleep(ad.backoff_s * (2 ** attempt))
        else:
            raise last_err  # type: ignore[misc]
        n = ad.store(c, rows)
        res = Result(ad.source_id, "ok", n)
        sources.mark(c, ad.source_id, True)
    except SourceBlocked as e:
        res = Result(ad.source_id, "skipped", 0, str(e))
    except Exception as e:  # noqa: BLE001
        res = Result(ad.source_id, "failed", 0, f"{type(e).__name__}: {e}")
        try:
            sources.mark(c, ad.source_id, False, res.error)
        except KeyError:
            pass
        res.notes.append(traceback.format_exc(limit=3))
    c.execute("UPDATE job_runs SET finished_at=?, status=?, records=?, error=? WHERE run_id=?",
              (now_utc(), res.status, res.records, res.error, run_id))
    c.commit()
    return res


def write_series(c: sqlite3.Connection, table: str, key_cols: dict, period: str, value: float, *,
                 source_id: str, valid_from: str | None = None, confidence: float | None = None, extra: dict | None = None) -> str:
    """增量写入时间序列：同期同值 → 跳过；同期不同值（官方修订）→ 新增版本，旧版本保留。返回 inserted / revised / unchanged。"""
    assert table in ("historical_prices", "economic_indicators")
    where = " AND ".join(f"{k}=?" for k in key_cols) + " AND period=? AND source_id=?"
    params = [*key_cols.values(), period, source_id]
    last = c.execute(f"SELECT value, version FROM {table} WHERE {where} ORDER BY version DESC LIMIT 1", params).fetchone()
    if last and abs(last["value"] - value) < 1e-9:
        return "unchanged"
    version = (last["version"] + 1) if last else 1
    cols = {**key_cols, "period": period, "value": value, "source_id": source_id, "collected_at": now_utc(),
            "valid_from": valid_from, "confidence": confidence, "version": version, **(extra or {})}
    c.execute(f"INSERT INTO {table}({','.join(cols)}) VALUES({','.join('?' * len(cols))})", list(cols.values()))
    return "revised" if last else "inserted"


def latest_series(c: sqlite3.Connection, table: str, key_cols: dict) -> dict[str, float]:
    """取每期最新版本。"""
    where = " AND ".join(f"{k}=?" for k in key_cols)
    rows = c.execute(f"""SELECT period, value FROM {table} t WHERE {where} AND version =
        (SELECT MAX(version) FROM {table} u WHERE u.period=t.period AND u.source_id=t.source_id AND
         {' AND '.join(f'u.{k}=t.{k}' for k in key_cols)}) ORDER BY period""", list(key_cols.values())).fetchall()
    return {r["period"]: r["value"] for r in rows}


def dumps(o) -> str:
    return json.dumps(o, ensure_ascii=False, sort_keys=True)
