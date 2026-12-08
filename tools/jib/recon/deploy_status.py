"""侦察大脑部署状态（JIB-RECON-DEPLOY-001）。只读，不调用任何外部接口。

python3 -m tools.jib.recon.deploy_status [--settings .claude/settings.json] [--config PATH]

输出：版本、已启用能力（逐项核对 CLI 子命令确实存在）、候选卡状态、知识接口状态。
知识接口只有在 security_status 四个阶段（配置、Hook 实际运行、正式检索网关、Jason 授权）全部通过时才报告为“可开启”；否则保持关闭，
侦察工具以独立工具模式运行，不受影响。
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import tools.jib.zh_cli  # noqa: F401

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
DEPLOY = os.path.join(ROOT, "config", "recon_deploy_v1.json")


S_ZH = {"config": "配置检查", "hook_runtime": "Hook 实际运行", "gateway": "正式检索网关", "approval": "Jason 授权"}


def _cli_commands() -> set:
    from tools.jib.recon.cli import build_parser
    for act in build_parser()._actions:
        if isinstance(act, argparse._SubParsersAction):
            return set(act.choices)
    return set()


def status(settings_path: str = None, config_path: str = None) -> dict:
    with open(DEPLOY, encoding="utf-8") as fh:
        dep = json.load(fh)
    cmds = _cli_commands()
    caps = [dict(c, enabled=c["cli"] in cmds) for c in dep["capabilities"]]
    from tools.jib.core import security_status as S
    sec = S.check(config_path, settings_path or os.path.join(ROOT, ".claude", "settings.json"), probe=True)
    blockers = []
    if dep.get("certified"):
        blockers.append("部署文件把 V1.0 标成已认证：与试运行状态不符")
    if dep["candidates"].get("auto_load") or dep["candidates"].get("auto_promote"):
        blockers.append("候选卡被设为自动加载或自动升级")
    return {"name": dep["name"], "version": dep["version"], "status": dep["status"], "certified": dep["certified"],
            "run_mode": dep["run_mode"], "capabilities": caps, "candidates": dep["candidates"],
            "knowledge_interface_open": bool(sec["enabled"]), "security": sec, "blockers": blockers}


def render(st: dict) -> str:
    L = ["%s V%s（%s，未通过全面能力认证）" % (st["name"], st["version"], st["status"]), "", "已启用能力："]
    for c in st["capabilities"]:
        L.append("  %s %s（cli %s）" % ("✓" if c["enabled"] else "✗", c["zh"], c["cli"]))
    L.append("")
    L.append("候选卡：保持候选，不自动加载、不自动升级")
    stg = st["security"].get("stages") or {}
    L.append("安全验收：" + "；".join("%s %s" % (S_ZH.get(k, k), "通过" if v["ok"] else "未通过") for k, v in stg.items()))
    if st["knowledge_interface_open"]:
        L.append("得到大脑知识接口：安全验收通过，可按只读方式开启")
    else:
        L.append("得到大脑知识接口：关闭（安全验收未通过）。侦察工具以独立工具模式运行，不受影响。")
        for b in st["security"]["blockers"]:
            L.append("  - " + b)
    for b in st["blockers"]:
        L.append("部署异常：" + b)
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="deploy_status", description="侦察大脑部署状态（只读）")
    ap.add_argument("--settings", help="Claude Code 设置文件（默认仓库 .claude/settings.json）")
    ap.add_argument("--config", help="网关配置（默认 JIB_GATEWAY_CONFIG 或 ~/.jib/gateway.json）")
    ap.add_argument("--json", action="store_true", help="以 JSON 输出")
    a = ap.parse_args(argv)
    st = status(a.settings, a.config)
    sys.stdout.write(json.dumps(st, ensure_ascii=False, indent=1) + "\n" if a.json else render(st))
    return 1 if st["blockers"] or not all(c["enabled"] for c in st["capabilities"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
