"""调度：Australia/Melbourne 时区（zoneinfo 自动处理夏令时）、到期判断、重复运行防护、失败后断点续跑。

调度表只决定“何时该跑”；实际触发由部署环境（Claude Code 定时任务、cron、launchd）调用 `python3 -m jpis.cli tick`。
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .config import TZ
from .db import now_utc

MEL = ZoneInfo(TZ)
STALE_RUNNING = timedelta(hours=2)


@dataclass(frozen=True)
class Job:
    name: str
    hour: int
    minute: int
    weekday: int | None = None   # 0=周一 … 6=周日
    monthday: int | None = None


JOBS = [
    Job("collect", 7, 0),
    Job("score", 7, 30),
    Job("daily_report", 8, 0),
    Job("weekly_report", 8, 30, weekday=6),
    Job("monthly_model", 6, 0, monthday=1),
]


def local(dt_utc: datetime) -> datetime:
    return dt_utc.astimezone(MEL)


def scheduled_for(job: Job, d) -> datetime | None:
    """某个墨尔本本地日期上该任务的计划时刻（带时区）；当天不需要运行返回 None。"""
    if job.weekday is not None and d.weekday() != job.weekday:
        return None
    if job.monthday is not None and d.day != job.monthday:
        return None
    return datetime(d.year, d.month, d.day, job.hour, job.minute, tzinfo=MEL)


def next_run(job: Job, after_utc: datetime) -> datetime:
    d = local(after_utc).date()
    for i in range(0, 40):
        t = scheduled_for(job, d + timedelta(days=i))
        if t and t.astimezone(timezone.utc) > after_utc:
            return t
    raise RuntimeError("找不到下次运行时间")


def run_key(job: Job, now_utc_dt: datetime) -> str | None:
    """当前时刻已到期的运行键（墨尔本本地日期）；未到期返回 None。"""
    d = local(now_utc_dt).date()
    t = scheduled_for(job, d)
    if t is None or now_utc_dt < t.astimezone(timezone.utc):
        return None
    return f"{job.name}:{d.isoformat()}"


def claim(c: sqlite3.Connection, job_name: str, key: str, now: datetime | None = None) -> int | None:
    """尝试占用一次运行。已成功 → None；正在运行且未超时 → None（防重复）；失败或超时 → 允许重跑（断点续跑）。"""
    now = now or datetime.now(timezone.utc)
    r = c.execute("SELECT * FROM job_runs WHERE job=? AND run_key=?", (job_name, key)).fetchone()
    if r is not None:
        if r["status"] in ("ok", "skipped"):
            return None
        if r["status"] == "running" and now - datetime.fromisoformat(r["started_at"]) < STALE_RUNNING:
            return None
        c.execute("UPDATE job_runs SET run_key=NULL, status=CASE status WHEN 'running' THEN 'abandoned' ELSE status END, "
                  "detail=COALESCE(detail,'') || ' [已被重跑接替]' WHERE run_id=?", (r["run_id"],))
    try:
        cur = c.execute("INSERT INTO job_runs(job, run_key, started_at, status) VALUES(?,?,?,?)",
                        (job_name, key, now.isoformat(timespec="seconds"), "running"))
    except sqlite3.IntegrityError:
        return None  # 并发进程已抢先占用
    c.commit()
    return cur.lastrowid


def finish(c: sqlite3.Connection, run_id: int, status: str, records: int = 0, detail: str | None = None, error: str | None = None):
    c.execute("UPDATE job_runs SET finished_at=?, status=?, records=?, detail=?, error=? WHERE run_id=?",
              (now_utc(), status, records, detail, error, run_id))
    c.commit()


def step_done(c: sqlite3.Connection, job_name: str, key: str) -> bool:
    return c.execute("SELECT 1 FROM job_runs WHERE job=? AND run_key=? AND status='ok'", (job_name, key)).fetchone() is not None


def failures_since(c: sqlite3.Connection, since_iso: str) -> list[sqlite3.Row]:
    return c.execute("SELECT * FROM job_runs WHERE status='failed' AND started_at>=? ORDER BY run_id", (since_iso,)).fetchall()
