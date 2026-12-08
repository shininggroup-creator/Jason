"""Test isolation checks: private storage, integrity, seen-question registry, corpus leak scan."""
import json
import os
import stat
import subprocess
from typing import Dict, Iterable, List, Optional

from ..core.bench_engine import contamination_overlap
from .freeze import sha256_file


class IsolationViolation(RuntimeError):
    pass


def check_private_storage(path: str, repo_root: str) -> List[str]:
    """Bank files must live outside the git repo, be non-group/other readable, and not be tracked."""
    problems = []
    ap, rr = os.path.realpath(path), os.path.realpath(repo_root)
    if ap == rr or ap.startswith(rr + os.sep):
        problems.append("题库位于仓库目录内：%s" % path)
    if os.path.exists(path):
        mode = os.stat(path).st_mode
        if mode & (stat.S_IRWXG | stat.S_IRWXO):
            problems.append("权限过宽（%o），组/其他用户可访问" % (mode & 0o777))
        d = os.path.dirname(ap)
        dm = os.stat(d).st_mode
        if dm & (stat.S_IRWXG | stat.S_IRWXO):
            problems.append("所在目录权限过宽（%o）" % (dm & 0o777))
    else:
        problems.append("文件不存在：%s" % path)
    try:
        out = subprocess.run(["git", "-C", rr, "ls-files", "--error-unmatch", ap],
                             capture_output=True, text=True)
        if out.returncode == 0:
            problems.append("文件被 git 跟踪")
    except FileNotFoundError:
        pass
    return problems


def verify_hashes(files: Dict[str, str]) -> List[str]:
    return ["%s 哈希不符" % p for p, h in files.items() if sha256_file(p) != h]


class SeenRegistry:
    """Questions that any answerer/grader/developer has seen. Re-tests must use unseen parallel items."""

    def __init__(self, path: str):
        self.path = path
        self.seen = set(json.load(open(path))) if os.path.exists(path) else set()

    def assert_unseen(self, qids: Iterable[str], allow_practice: bool = False) -> None:
        dup = sorted(set(qids) & self.seen)
        if dup and not allow_practice:
            raise IsolationViolation("%d 道题已被看过（如 %s），不能作为盲测题；请用平行题" % (len(dup), dup[:3]))

    def mark(self, qids: Iterable[str]) -> None:
        self.seen |= set(qids)
        with open(self.path, "w") as f:
            json.dump(sorted(self.seen), f)


def scan_corpus_for_leaks(docs: Iterable[dict], keys: List[dict], n: int = 6,
                          threshold: float = 0.3) -> List[dict]:
    """Check every retrievable document (KB, skills, reference material) against each key's
    reference answer and anchors. Returns hits above threshold (should be empty)."""
    prot = []
    for k in keys:
        text = "\n".join([str(k.get("reference_answer") or "")] + [a.get("desc", "") for a in k.get("anchors", [])])
        if text.strip():
            prot.append((k["qid"], text))
    hits = []
    for d in docs:
        content = str(d.get("content") or "")
        if not content:
            continue
        for qid, text in prot:
            ov = contamination_overlap(content, text, n=n)
            if ov > threshold:
                hits.append({"doc": d.get("id") or d.get("title"), "qid": qid, "overlap": round(ov, 3)})
    return hits
