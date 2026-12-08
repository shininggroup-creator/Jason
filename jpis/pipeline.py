"""每日流水线：采集（各来源独立）→ 评分（第三阶段接入）→ 日报。由 scheduler 决定是否到期，支持断点续跑。"""
from __future__ import annotations

import sqlite3
import traceback
from datetime import datetime, timezone

from . import report, scheduler as S, sources
from .adapters import official
from .adapters.base import run_adapter


def collect(c: sqlite3.Connection) -> dict:
    results = [run_adapter(c, A()) for A in official.ALL]
    return {r.source_id: (r.status, r.records, r.error) for r in results}


def tick(c: sqlite3.Connection, cfg, now: datetime | None = None, *, collect_fn=None, report_fn=None) -> dict:
    """运行所有已到期且尚未成功的任务。返回每个任务的处理结果。"""
    now = now or datetime.now(timezone.utc)
    sources.seed(c)
    done: dict = {}
    order = ["collect", "score", "daily_report", "weekly_report", "monthly_model"]
    jobs = {j.name: j for j in S.JOBS}
    for name in order:
        key = S.run_key(jobs[name], now)
        if key is None:
            done[name] = "not_due"
            continue
        rid = S.claim(c, name, key, now)
        if rid is None:
            done[name] = "already_done_or_running"
            continue
        try:
            if name == "collect":
                res = (collect_fn or collect)(c)
                failed = [k for k, v in res.items() if v[0] == "failed"]
                S.finish(c, rid, "partial" if failed and len(failed) < len(res) else ("failed" if failed else "ok"),
                         sum(v[1] for v in res.values()), detail=str(res), error=",".join(failed) or None)
                # 部分来源失败不阻止后续任务；collect 记为 partial，不重跑已成功的来源
                if failed and len(failed) < len(res):
                    c.execute("UPDATE job_runs SET status='ok', detail=detail || ' [partial]' WHERE run_id=?", (rid,))
                    c.commit()
                done[name] = res
            elif name == "score":
                S.finish(c, rid, "skipped", detail="评分引擎第三阶段接入")
                done[name] = "skipped"
            elif name == "daily_report":
                path = (report_fn or report.write_daily)(c, cfg, S.local(now).date().isoformat())
                S.finish(c, rid, "ok", 1, detail=str(path))
                done[name] = str(path)
            else:
                S.finish(c, rid, "skipped", detail="后续阶段实现")
                done[name] = "skipped"
        except Exception as e:  # noqa: BLE001 — 记录失败，交由下次 tick 重跑
            S.finish(c, rid, "failed", error=f"{type(e).__name__}: {e}", detail=traceback.format_exc(limit=3))
            done[name] = f"failed: {e}"
    return done
