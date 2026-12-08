"""私密数据持久化：SQLite 一致性备份 → 文本快照（适合 Git 增量）、完整性校验、恢复、单一写入锁、体积控制。

只放通用代码；真实数据快照写到私有仓库（路径由调用方给出），不进公开仓库。
- 备份用 sqlite3 在线备份 API（一致性快照），不直接复制正在写入的数据库文件。
- 快照是排序后的 SQL 文本：每天只有新增/改动的行产生 Git 差异，仓库增长慢。
- manifest.json 记录每张表行数和 sha256；恢复后逐表核对，不一致即报错。
"""
from __future__ import annotations

import contextlib
import fcntl
import gzip
import hashlib
import json
import os
import socket
import sqlite3
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

SNAP_NAME = "jpis.sql.gz"
MANIFEST = "manifest.json"
LEASE_HOURS = 3
MAX_REPO_MB = 500  # 超过即在日报中报警


def _counts(c: sqlite3.Connection) -> dict:
    names = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    return {n: c.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0] for n in names}


def _dump_lines(c: sqlite3.Connection):
    # iterdump 输出顺序由表名和 rowid 决定，同样数据得到同样文本
    yield from c.iterdump()


def backup(db_path: str | Path, dest_dir: str | Path) -> dict:
    """生成一致性快照：dest_dir/jpis.sql.gz + manifest.json。返回 manifest。"""
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(str(db_path))
    with tempfile.TemporaryDirectory() as td:
        snap = sqlite3.connect(str(Path(td) / "snap.sqlite"))
        src.backup(snap)  # 在线备份：读取期间的一致性视图
        src.close()
        ok = snap.execute("PRAGMA integrity_check").fetchone()[0]
        if ok != "ok":
            raise RuntimeError(f"数据库完整性检查失败：{ok}")
        counts = _counts(snap)
        text = "\n".join(_dump_lines(snap)) + "\n"
        snap.close()
    raw = text.encode("utf-8")
    out = dest / SNAP_NAME
    tmp = out.with_suffix(".tmp")
    # mtime=0：同样内容得到同样字节，避免无意义的 Git 改动
    with open(tmp, "wb") as f, gzip.GzipFile(fileobj=f, mode="wb", mtime=0) as g:
        g.write(raw)
    os.replace(tmp, out)
    man = {"created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "tables": counts,
           "sql_sha256": hashlib.sha256(raw).hexdigest(), "gz_bytes": out.stat().st_size, "sql_bytes": len(raw)}
    (dest / MANIFEST).write_text(json.dumps(man, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    return man


def restore(src_dir: str | Path, db_path: str | Path, *, overwrite: bool = False) -> dict:
    """从快照恢复数据库并逐表核对行数和校验和。目标已存在且未允许覆盖时报错。"""
    src = Path(src_dir)
    man = json.loads((src / MANIFEST).read_text(encoding="utf-8"))
    raw = gzip.decompress((src / SNAP_NAME).read_bytes())
    if hashlib.sha256(raw).hexdigest() != man["sql_sha256"]:
        raise RuntimeError("快照校验和不符，文件可能损坏")
    target = Path(db_path)
    if target.exists() and not overwrite:
        raise FileExistsError(f"{target} 已存在；确认后用 overwrite=True")
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".restoring")
    tmp.unlink(missing_ok=True)
    c = sqlite3.connect(str(tmp))
    c.executescript(raw.decode("utf-8"))
    got = _counts(c)
    c.close()
    if got != man["tables"]:
        diff = {k: (man["tables"].get(k), got.get(k)) for k in set(got) | set(man["tables"]) if got.get(k) != man["tables"].get(k)}
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"恢复后行数不符：{diff}")
    os.replace(tmp, target)
    return {"restored": str(target), "tables": got, "snapshot_created_at": man["created_at"]}


def verify(src_dir: str | Path) -> dict:
    """把快照恢复到临时文件验证能用，不碰正式数据库。"""
    with tempfile.TemporaryDirectory() as td:
        r = restore(src_dir, Path(td) / "verify.sqlite")
    return {"ok": True, "tables": r["tables"], "snapshot_created_at": r["snapshot_created_at"]}


# ---------- 单一写入锁 ----------
@contextlib.contextmanager
def writer_lock(lease_path: str | Path, who: str, now: datetime | None = None):
    """同一时刻只允许一个写入任务。
    本机用 fcntl 排他锁；租约文件记录写入者和时间，跨会话时随私有仓库同步，
    未过期（<3 小时）的他人租约会让本次写入直接放弃（不等待、不抢占）。"""
    p = Path(lease_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    now = now or datetime.now(timezone.utc)
    fd = os.open(str(p) + ".lock", os.O_CREAT | os.O_RDWR)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("另一个写入任务正在本机运行") from None
        if p.exists():
            cur = json.loads(p.read_text(encoding="utf-8") or "{}")
            since = datetime.fromisoformat(cur.get("since", "1970-01-01T00:00:00+00:00"))
            if cur.get("who") not in (None, who) and cur.get("active") and now - since < timedelta(hours=LEASE_HOURS):
                raise RuntimeError(f"写入租约被 {cur['who']} 持有（{cur['since']} 起），本次不写入")
        p.write_text(json.dumps({"who": who, "host": socket.gethostname(), "since": now.isoformat(timespec="seconds"),
                                 "active": True}, ensure_ascii=False), encoding="utf-8")
        yield
    finally:
        if p.exists():
            try:
                cur = json.loads(p.read_text(encoding="utf-8"))
                if cur.get("who") == who:
                    cur["active"] = False
                    cur["released"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                    p.write_text(json.dumps(cur, ensure_ascii=False), encoding="utf-8")
            except (OSError, ValueError):
                pass
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


# ---------- 体积控制 ----------
def dir_size_mb(path: str | Path) -> float:
    return round(sum(f.stat().st_size for f in Path(path).rglob("*") if f.is_file()) / 1e6, 2)


def size_report(repo: str | Path) -> dict:
    git = dir_size_mb(Path(repo) / ".git") if (Path(repo) / ".git").exists() else 0.0
    work = dir_size_mb(repo) - git
    return {"worktree_mb": round(work, 2), "git_mb": git, "warn": git + work > MAX_REPO_MB}
