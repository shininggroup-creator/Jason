"""Standard freeze: the scoring rules used in a run must match the frozen, reviewed version.

freeze record (JSON): {"standard_version", "standard_file", "standard_sha256",
                       "rules_file", "rules_sha256", "review_status", "frozen_at", "frozen_by"}
Engine calls ``load_frozen_rules`` at start; any hash mismatch raises FreezeError, so rules
cannot be edited mid-test without a new reviewed freeze record.
"""
import datetime as _dt
import hashlib
import json
import os
from typing import Optional

REVIEWED = ("claude_reviewed_draft", "approved")


class FreezeError(RuntimeError):
    pass


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def make_freeze(standard_file: str, rules_file: str, version: str, review_status: str,
                frozen_by: str, root: str = ".") -> dict:
    if review_status not in REVIEWED:
        raise FreezeError("只有审核过的标准可以冻结（review_status=%s）" % review_status)
    return {"standard_version": version,
            "standard_file": standard_file, "standard_sha256": sha256_file(os.path.join(root, standard_file)),
            "rules_file": rules_file, "rules_sha256": sha256_file(os.path.join(root, rules_file)),
            "review_status": review_status, "frozen_by": frozen_by,
            "frozen_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")}


def _find_root(start: str) -> str:
    d = start
    while True:
        if os.path.exists(os.path.join(d, "AGENTS.md")) or os.path.isdir(os.path.join(d, ".git")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return start
        d = parent


def load_frozen_rules(freeze_path: str, root: Optional[str] = None) -> dict:
    root = root or _find_root(os.path.dirname(os.path.abspath(freeze_path)))
    rec = json.load(open(freeze_path, encoding="utf-8"))
    if rec.get("review_status") not in REVIEWED:
        raise FreezeError("冻结记录的审核状态无效：%s" % rec.get("review_status"))
    for kf, kh in (("standard_file", "standard_sha256"), ("rules_file", "rules_sha256")):
        p = os.path.join(root, rec[kf])
        got = sha256_file(p)
        if got != rec[kh]:
            raise FreezeError("%s 与冻结哈希不一致（%s… ≠ %s…），评分规则已被修改，拒绝运行"
                              % (rec[kf], got[:12], rec[kh][:12]))
    rules = json.load(open(os.path.join(root, rec["rules_file"]), encoding="utf-8"))
    rules["_freeze"] = {k: rec[k] for k in ("standard_version", "standard_sha256", "rules_sha256", "review_status")}
    return rules
