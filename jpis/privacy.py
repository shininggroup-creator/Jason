"""隐私控制：业务数据只能写到私密目录（gitignore 覆盖）或仓库外。"""
from __future__ import annotations

import subprocess
from pathlib import Path

from .config import REPO_ROOT


class PrivacyError(RuntimeError):
    pass


def _git_ignored(p: Path) -> bool:
    try:
        r = subprocess.run(["git", "-C", str(REPO_ROOT), "check-ignore", "-q", str(p)],
                           capture_output=True, timeout=10)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def ensure_private_path(path: str | Path) -> Path:
    """路径在仓库内且不被 gitignore 覆盖 → 拒绝写入（防止业务数据进入公开仓库）。"""
    p = Path(path).resolve()
    if str(p) == ":memory:":
        return p
    try:
        p.relative_to(REPO_ROOT)
    except ValueError:
        return p  # 仓库外
    if not _git_ignored(p):
        raise PrivacyError(f"拒绝写入：{p} 在公开仓库内且未被 .gitignore 排除")
    return p
