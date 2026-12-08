"""JSON-file learning queue with URL de-duplication, retries and resume.

Statuses: 待办 进行中 已提交 正在处理 待审核 已验证 失败 阻塞
(English aliases: todo in_progress submitted processing review verified failed blocked)

Commands:
  add URL [--title T] [--meta JSON]      add one URL (skipped if its normalised URL exists)
  add-file FILE                          add every URL found in a text/Markdown file
  next [--no-claim]                      claim the next item (status -> 进行中)
  update ID --status S [--task-id X] [--error E] [--note N]
  retry ID | --all                       失败 -> 待办 (attempts+1); over --max-retries -> 阻塞
  resume                                 list unfinished items; items with a task_id must be
                                         status-checked (not resubmitted)
  stats                                  counts by status
  list [--status S]

The queue file is written atomically (temp file + os.replace). Default path comes from
--queue or env JIB_QUEUE_FILE (default: ./learning_queue.json).

CLI: python3 -m tools.jib.learning_queue --queue q.json add https://example.com/a
"""

import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import datetime as dt
import json
import os
import re
import sys
import tempfile
import uuid
from contextlib import contextmanager
from typing import List, Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from tools.jib.zh_cli import zh_json

try:  # optional, POSIX only
    import fcntl  # type: ignore
except ImportError:  # pragma: no cover
    fcntl = None

STATUSES = ["待办", "进行中", "已提交", "正在处理", "待审核", "已验证", "失败", "阻塞"]
ALIASES = {"todo": "待办", "in_progress": "进行中", "submitted": "已提交", "processing": "正在处理",
           "review": "待审核", "verified": "已验证", "failed": "失败", "blocked": "阻塞"}
UNFINISHED = {"进行中", "已提交", "正在处理"}
TRACKING_PARAMS = re.compile(r"^(utm_[a-z_]+|gclid|fbclid|mc_cid|mc_eid|spm)$", re.I)
NON_RETRYABLE = re.compile(r"(404|not found|页面未找到|403|forbidden|安全验证|captcha|反爬|anti-?bot|410|gone)", re.I)
RETRYABLE = re.compile(r"(5\d\d|bad gateway|gateway|timeout|timed out|超时|rate.?limit|限流|429|qps|temporar)", re.I)


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def normalize_url(url: str) -> str:
    """Normalise for de-duplication: https, lowercase host, no default port, no
    utm_*/gclid/fbclid params, no fragment, no trailing slash."""
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    if scheme == "http":
        scheme = "https"
    host = (parts.hostname or "").lower()
    port = parts.port
    netloc = host if port in (None, 80, 443) else "%s:%d" % (host, port)
    if parts.username:
        netloc = "%s@%s" % (parts.username, netloc)
    path = parts.path or ""
    while len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    if path == "/":
        path = ""
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                       if not TRACKING_PARAMS.match(k)])
    return urlunsplit((scheme, netloc, path, query, ""))


def canon_status(s: str) -> str:
    s2 = ALIASES.get(s.lower(), s) if s else s
    if s2 not in STATUSES:
        raise ValueError("未知状态 %r；可用：%s" % (s, ", ".join(STATUSES)))
    return s2


def classify_error(error: str) -> str:
    """'retryable' | 'non_retryable' | 'unknown'."""
    if not error:
        return "unknown"
    if NON_RETRYABLE.search(error):
        return "non_retryable"
    if RETRYABLE.search(error):
        return "retryable"
    return "unknown"


class LearningQueue:
    def __init__(self, path: str, max_retries: int = 3):
        self.path = path
        self.max_retries = max_retries
        self.data = {"version": 1, "items": []}
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as fh:
                self.data = json.load(fh)

    # -- persistence -------------------------------------------------------
    def save(self) -> None:
        d = os.path.dirname(os.path.abspath(self.path)) or "."
        fd, tmp = tempfile.mkstemp(prefix=".queue-", suffix=".tmp", dir=d)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(self.data, fh, ensure_ascii=False, indent=2)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    @property
    def items(self) -> List[dict]:
        return self.data["items"]

    def get(self, item_id: str) -> dict:
        for it in self.items:
            if it["id"] == item_id:
                return it
        raise KeyError(item_id)

    def find_url(self, url: str) -> Optional[dict]:
        n = normalize_url(url)
        return next((it for it in self.items if it["norm_url"] == n), None)

    # -- operations --------------------------------------------------------
    def add(self, url: str, title: str = "", meta: Optional[dict] = None) -> (dict, bool):
        existing = self.find_url(url)
        if existing:
            return existing, False
        it = {"id": uuid.uuid4().hex[:12], "url": url.strip(), "norm_url": normalize_url(url),
              "title": title, "status": "待办", "attempts": 0, "task_id": None, "error": None,
              "created_at": now(), "updated_at": now(), "meta": meta or {},
              "history": [{"at": now(), "status": "待办", "note": "added"}]}
        self.items.append(it)
        return it, True

    def _set(self, it: dict, status: str, note: str = "") -> None:
        it["status"] = status
        it["updated_at"] = now()
        it["history"].append({"at": it["updated_at"], "status": status, "note": note})

    def next(self, claim: bool = True) -> Optional[dict]:
        # resume first: claimed but never submitted (no task_id) -> safe to redo
        cand = next((it for it in self.items if it["status"] == "进行中" and not it.get("task_id")), None)
        if cand is None:
            cand = next((it for it in self.items if it["status"] == "待办"), None)
        if cand and claim and cand["status"] != "进行中":
            self._set(cand, "进行中", "claimed")
        return cand

    def update(self, item_id: str, status: Optional[str] = None, task_id: Optional[str] = None,
               error: Optional[str] = None, note: str = "") -> dict:
        it = self.get(item_id)
        if task_id is not None:
            it["task_id"] = task_id
        if error is not None:
            it["error"] = error
            it["error_class"] = classify_error(error)
        if status:
            self._set(it, canon_status(status), note)
        else:
            it["updated_at"] = now()
        return it

    def retry(self, item_id: str, force: bool = False) -> dict:
        it = self.get(item_id)
        if it["status"] not in ("失败", "阻塞") and not force:
            raise ValueError("only 失败 items can be retried (current: %s)" % it["status"])
        if it.get("error_class") == "non_retryable" and not force:
            self._set(it, "阻塞", "non-retryable error: %s" % it.get("error"))
            return it
        if it["attempts"] >= self.max_retries:
            self._set(it, "阻塞", "max retries (%d) reached" % self.max_retries)
            return it
        it["attempts"] += 1
        it["task_id"] = None
        self._set(it, "待办", "retry %d/%d" % (it["attempts"], self.max_retries))
        return it

    def retry_all(self) -> List[dict]:
        return [self.retry(it["id"]) for it in list(self.items) if it["status"] == "失败"]

    def resume(self) -> dict:
        check = [it for it in self.items if it["status"] in ("已提交", "正在处理")
                 or (it["status"] == "进行中" and it.get("task_id"))]
        redo = [it for it in self.items if it["status"] == "进行中" and not it.get("task_id")]
        todo = [it for it in self.items if it["status"] == "待办"]
        return {"check_status_first": check, "safe_to_redo": redo, "todo": todo}

    def stats(self) -> dict:
        counts = {s: 0 for s in STATUSES}
        for it in self.items:
            counts[it["status"]] = counts.get(it["status"], 0) + 1
        return {"total": len(self.items), "by_status": counts,
                "attempts_total": sum(it["attempts"] for it in self.items)}


@contextmanager
def locked(path: str):
    """Advisory lock on <path>.lock (no-op where fcntl is unavailable)."""
    if fcntl is None:
        yield
        return
    with open(path + ".lock", "w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lf, fcntl.LOCK_UN)


URL_IN_TEXT = re.compile(r"https?://[^\s<>\]\)）】|\"'`]+")


def _brief(it: Optional[dict]) -> Optional[dict]:
    if it is None:
        return None
    return {k: it.get(k) for k in ("id", "url", "title", "status", "attempts", "task_id", "error")}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="JSON 学习队列")
    ap.add_argument("--queue", default=os.environ.get("JIB_QUEUE_FILE", "learning_queue.json"), help="队列文件")
    ap.add_argument("--max-retries", type=int, default=3, help="最多重试次数")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add", help="添加条目"); a.add_argument("url", help="网址"); a.add_argument("--title", default="", help="标题"); a.add_argument("--meta")
    af = sub.add_parser("add-file", help="从文件批量添加"); af.add_argument("file", help="文件")
    n = sub.add_parser("next", help="取下一条"); n.add_argument("--no-claim", action="store_true", help="只查看，不领取")
    u = sub.add_parser("update", help="更新条目"); u.add_argument("id", help="条目编号"); u.add_argument("--status", help="状态"); u.add_argument("--task-id")
    u.add_argument("--error", help="错误信息"); u.add_argument("--note", default="", help="备注")
    r = sub.add_parser("retry", help="重试失败条目"); r.add_argument("id", nargs="?", help="条目编号"); r.add_argument("--all", action="store_true", help="全部")
    r.add_argument("--force", action="store_true", help="强制执行")
    sub.add_parser("resume", help="恢复中断的任务"); sub.add_parser("stats", help="统计")
    ls = sub.add_parser("list", help="列出条目"); ls.add_argument("--status", help="状态")
    args = ap.parse_args(argv)

    with locked(args.queue):
        q = LearningQueue(args.queue, args.max_retries)
        out = None
        changed = True
        if args.cmd == "add":
            it, new = q.add(args.url, args.title, json.loads(args.meta) if args.meta else None)
            out = {"added": new, "item": _brief(it)}
            changed = new
        elif args.cmd == "add-file":
            with open(args.file, "r", encoding="utf-8") as fh:
                urls = URL_IN_TEXT.findall(fh.read())
            added = skipped = 0
            for url in urls:
                _, new = q.add(url.rstrip(".,;，。；"))
                added += new
                skipped += (not new)
            out = {"found": len(urls), "added": added, "skipped_duplicates": skipped}
        elif args.cmd == "next":
            out = _brief(q.next(claim=not args.no_claim))
            changed = not args.no_claim
        elif args.cmd == "update":
            out = _brief(q.update(args.id, args.status, args.task_id, args.error, args.note))
        elif args.cmd == "retry":
            if args.all:
                out = [_brief(i) for i in q.retry_all()]
            else:
                out = _brief(q.retry(args.id, args.force))
        elif args.cmd == "resume":
            out = {k: [_brief(i) for i in v] for k, v in q.resume().items()}
            changed = False
        elif args.cmd == "stats":
            out = q.stats()
            changed = False
        elif args.cmd == "list":
            st = canon_status(args.status) if args.status else None
            out = [_brief(i) for i in q.items if st is None or i["status"] == st]
            changed = False
        if changed:
            q.save()
    print(zh_json(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
