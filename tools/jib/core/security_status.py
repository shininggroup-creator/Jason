"""Deployment safety status (JIB-RECON-SECURITY-001).

python3 -m tools.jib.core.security_status [--config PATH] [--settings .claude/settings.json]

Says "安全网关已启用" ONLY when every check passes; otherwise it lists the blockers and states that the
system must not be described as safely deployed. Read-only: it never edits settings or the knowledge base.
"""
import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import json
import os
import sys
from typing import Optional

from .config import ConfigError, load_config

HOOK_MODULE = "tools.jib.core.claude_hook"


def _hook_registered(settings_path: str) -> bool:
    try:
        data = json.load(open(settings_path, encoding="utf-8"))
    except (OSError, ValueError):
        return False
    for entry in (data.get("hooks") or {}).get("PreToolUse") or []:
        m = str(entry.get("matcher", "")).lower()
        cmds = " ".join(str(h.get("command", "")) for h in entry.get("hooks") or [])
        if HOOK_MODULE in cmds and "getnote" in m and "bash" in m:
            return True
    return False


def check(config_path: Optional[str] = None, settings_path: str = ".claude/settings.json") -> dict:
    blockers = []
    try:
        cfg = load_config(config_path)
    except ConfigError as e:
        cfg = None
        blockers.append("网关配置不可用：%s" % e)
    if cfg is not None:
        if cfg.review_floor not in ("second_reviewed", "deployed"):
            blockers.append("正式知识审核门槛低于 second_reviewed")
        if cfg.below_floor_policy != "reject":
            blockers.append("低于门槛的知识没有设为拒绝（below_floor_policy 应为 reject）")
        if not cfg.review_ledger or not cfg.review_ledger_sha256:
            blockers.append("未配置可信审核台账（review_ledger 和 review_ledger_sha256）")
        else:
            from .gateway import Registry
            try:
                Registry.from_ledger(cfg.review_ledger, cfg.review_ledger_sha256)
            except (ConfigError, ValueError) as e:
                blockers.append("审核台账不可用：%s" % e)
        if not cfg.require_version_match:
            blockers.append("未开启版本校验（require_version_match 应为 true）")
        if not cfg.learning_safe_mode:
            blockers.append("learning_safe_mode 已关闭，正式知识库可被修改")
    if not _hook_registered(settings_path):
        blockers.append("未在 %s 注册 PreToolUse Hook（matcher 须覆盖得到大脑工具和 Bash）" % settings_path)
    return {"enabled": not blockers, "blockers": blockers}


def render(r: dict) -> str:
    if r["enabled"]:
        return "安全网关已启用：配置、可信审核台账、版本校验和 Hook 均已就位。\n"
    lines = ["安全网关未启用：不得宣称已安全部署。", "", "阻断项："] + ["- " + b for b in r["blockers"]]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="security_status", description="检查安全网关是否已完整启用（只读）")
    ap.add_argument("--config", help="网关配置文件（默认读环境变量 JIB_GATEWAY_CONFIG 或 ~/.jib/gateway.json）")
    ap.add_argument("--settings", default=".claude/settings.json", help="Claude Code 设置文件")
    a = ap.parse_args(argv)
    r = check(a.config, a.settings)
    sys.stdout.write(render(r))
    return 0 if r["enabled"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
