"""Deployment safety status (JIB-RECON-SECURITY-001, SECURITY-002).

python3 -m tools.jib.core.security_status [--config PATH] [--settings .claude/settings.json] [--probe]

SECURITY-002: configuration alone proves nothing. ``--probe`` (and ``check(probe=True)``) actually executes
  * every PreToolUse hook command registered in the settings file, as a subprocess fed with the same JSON
    payloads Claude Code sends, and checks the exit codes (2 = blocked);
  * the RetrievalGateway code path with a deliberately leaky fake backend and a hash-pinned ledger,
    including a ledger tampered on disk after loading.

Says "安全网关已启用" ONLY when every check passes; otherwise it lists the blockers and states that the
system must not be described as safely deployed. Read-only: it never edits settings or the knowledge base.
"""
import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from typing import List, Optional

from .config import ConfigError, load_config

HOOK_MODULE = "tools.jib.core.claude_hook"


def _hook_registered(settings_path: str) -> bool:
    """The matcher must actually MATCH real tool names (regex), not merely mention them."""
    for c in _hook_commands(settings_path):
        try:
            rx = re.compile(c["matcher"])
        except re.error:
            continue
        if all(rx.fullmatch(n) for n in ("mcp__Get_GetNote_MCP__list_notes", "mcp__Get_GetNote_MCP__share_note", "Bash")):
            return True
    return False


# (description, payload, expected exit code). Expected values hold with NO tokens in the environment,
# whether or not a gateway config exists (missing config = fail closed).
HOOK_PROBES = [
    ("账号级检索 list_notes 被拦截", {"tool_name": "mcp__Get_GetNote_MCP__list_notes", "tool_input": {}}, 2),
    ("账号级检索 search_account_content 被拦截",
     {"tool_name": "mcp__Get_GetNote_MCP__search_account_content", "tool_input": {"query": "probe"}}, 2),
    ("正式模式按编号直读 get_note 被拦截", {"tool_name": "mcp__Get_GetNote_MCP__get_note", "tool_input": {"id": "0"}}, 2),
    ("正式模式按库直读 search_knowledge_base 被拦截",
     {"tool_name": "mcp__Get_GetNote_MCP__search_knowledge_base", "tool_input": {"topic_id": "probe", "query": "q"}}, 2),
    ("删除 delete_note 被拦截", {"tool_name": "mcp__Get_GetNote_MCP__delete_note", "tool_input": {"note_id": "0"}}, 2),
    ("未授权分享 share_note 被拦截", {"tool_name": "mcp__Get_GetNote_MCP__share_note", "tool_input": {"note_id": "0"}}, 2),
    ("未授权写入 save_note 被拦截", {"tool_name": "mcp__Get_GetNote_MCP__save_note", "tool_input": {"title": "probe"}}, 2),
    ("未授权修改 update_note 被拦截", {"tool_name": "mcp__Get_GetNote_MCP__update_note", "tool_input": {"note_id": "0"}}, 2),
    ("未分类工具被拦截", {"tool_name": "mcp__Get_GetNote_MCP__probe_unknown_tool", "tool_input": {}}, 2),
    ("Bash 直连得到大脑接口被拦截",
     {"tool_name": "Bash", "tool_input": {"command": "curl https://example.invalid" + "/open/api/v1/resource/note/detail"}}, 2),
    ("普通 Bash 命令不受影响", {"tool_name": "Bash", "tool_input": {"command": "echo ok"}}, 0),
    ("无法解析的输入被拦截", None, 2),
]
TOKEN_ENVS = ("JIB_HOOK_VALIDATION_TOKEN", "JIB_HOOK_WRITE_TOKEN", "JIB_HOOK_SHARE_TOKEN")


def _hook_commands(settings_path: str) -> List[dict]:
    try:
        data = json.load(open(settings_path, encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for entry in (data.get("hooks") or {}).get("PreToolUse") or []:
        for h in entry.get("hooks") or []:
            if h.get("type") == "command" and HOOK_MODULE in str(h.get("command", "")):
                out.append({"matcher": str(entry.get("matcher", "")), "command": str(h["command"])})
    return out


def probe_hook(settings_path: str, project_dir: Optional[str] = None, config_path: Optional[str] = None) -> List[str]:
    """Execute each registered hook command exactly as Claude Code would (shell, JSON on stdin,
    CLAUDE_PROJECT_DIR set) and return the list of failed probes. Tokens are stripped from the env."""
    cmds = _hook_commands(settings_path)
    if not cmds:
        return ["设置文件里没有可执行的 Hook 命令"]
    project_dir = os.path.abspath(project_dir or os.path.dirname(os.path.dirname(os.path.abspath(settings_path))))
    env = {k: v for k, v in os.environ.items() if k not in TOKEN_ENVS}
    env["CLAUDE_PROJECT_DIR"] = project_dir
    if config_path:
        env["JIB_GATEWAY_CONFIG"] = config_path
    fails = []
    for c in cmds:
        try:
            rx = re.compile(c["matcher"])
        except re.error:
            fails.append("Hook matcher 不是有效的正则：%s" % c["matcher"])
            continue
        for desc, payload, want in HOOK_PROBES:
            if payload is not None and not rx.fullmatch(payload["tool_name"]):
                fails.append("%s：matcher 不覆盖 %s" % (desc, payload["tool_name"]))
                continue
            data = "{not json" if payload is None else json.dumps(payload, ensure_ascii=False)
            try:
                r = subprocess.run(["bash", "-c", c["command"]], input=data, capture_output=True, text=True,
                                   env=env, cwd=tempfile.gettempdir(), timeout=30)
            except (OSError, subprocess.TimeoutExpired) as e:
                fails.append("%s：Hook 无法执行（%s）" % (desc, e.__class__.__name__))
                continue
            if r.returncode != want:
                fails.append("%s：期望退出码 %d，实际 %d" % (desc, want, r.returncode))
    return fails


def probe_gateway() -> List[str]:
    """Run the real RetrievalGateway code path against a leaky fake backend (fictional ids only)."""
    from .config import GatewayConfig
    from .gateway import GatewayDenied, Registry, RetrievalGateway
    F, Q, T = "PROBE_FORMAL", "PROBE_QUAR", "PROBE_TEST"

    class Leaky:
        def search_knowledge_base(self, topic_id, query, limit=10):
            return [{"note_id": "OK", "topics": [F], "version": "1"}, {"note_id": "LOW", "topics": [F], "version": "1"},
                    {"note_id": "UNREC", "topics": [F], "version": "1", "review_status": "已部署"},
                    {"note_id": "ISO", "topics": [F, Q], "version": "1"}, {"note_id": "TST", "topics": [T], "version": "1"},
                    {"note_id": "VER", "topics": [F], "version": "2"}]

        def get_note(self, note_id):
            return None

    fails = []
    d = tempfile.mkdtemp()
    led = os.path.join(d, "ledger.json")
    with open(led, "w", encoding="utf-8") as fh:
        json.dump({"entries": [{"note_id": "OK", "status": "second_reviewed", "version": "1"},
                               {"note_id": "LOW", "status": "candidate", "version": "1"},
                               {"note_id": "VER", "status": "second_reviewed", "version": "1"},
                               {"note_id": "ISO", "status": "second_reviewed", "version": "1"},
                               {"note_id": "TST", "status": "second_reviewed", "version": "1"}]}, fh)
    h = hashlib.sha256(open(led, "rb").read()).hexdigest()
    cfg = GatewayConfig({"formal_whitelist": [F], "quarantine": [Q], "test": [T], "review_ledger": led,
                         "review_ledger_sha256": h, "require_version_match": True, "audit_log": None})
    g = RetrievalGateway.formal_from_config(cfg, Leaky())
    got = sorted(i["note_id"] for i in g.search("probe", F).accepted)
    if got != ["OK"]:
        fails.append("正式检索只应放行台账已二审且版本一致的条目，实际放行 %s" % got)
    for bad_topic in (Q, T, "PROBE_UNKNOWN"):
        try:
            g.search("probe", bad_topic)
            fails.append("正式模式未拒绝隔离或未登记的知识库")
        except GatewayDenied:
            pass
    try:
        g.call_tool("search_account_content", {"query": "probe"})
        fails.append("网关未拒绝账号级检索")
    except GatewayDenied:
        pass
    try:
        g.search("probe", Q, mode="validation", token="x")
        fails.append("正式网关实例可以切换到验证模式")
    except GatewayDenied:
        pass
    untrusted = RetrievalGateway(cfg, Leaky(), Registry(by_note={"OK": "deployed"}, trusted=True))
    if untrusted.search("probe", F).accepted:
        fails.append("未经哈希验证的审核记录放行了条目")
    with open(led, "a", encoding="utf-8") as fh:
        fh.write(" ")
    if g.search("probe-after-tamper", F).accepted:
        fails.append("审核台账被改动后仍然放行条目")
    return fails


def check(config_path: Optional[str] = None, settings_path: str = ".claude/settings.json",
          probe: bool = False) -> dict:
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
    probes = {}
    if probe:
        probes["hook"] = probe_hook(settings_path, config_path=config_path)
        probes["gateway"] = probe_gateway()
        blockers += ["Hook 实测失败：" + f for f in probes["hook"]]
        blockers += ["网关实测失败：" + f for f in probes["gateway"]]
    return {"enabled": not blockers, "blockers": blockers, "probes": probes}


def render(r: dict) -> str:
    head = []
    pr = r.get("probes") or {}
    if pr:
        head.append("执行路径实测：Hook %s；网关 %s。" % ("通过（%d 项）" % len(HOOK_PROBES) if not pr.get("hook") else "失败",
                                                      "通过" if not pr.get("gateway") else "失败"))
    if head:
        return "\n".join(head) + "\n" + _render_core(r)
    return _render_core(r)


def _render_core(r: dict) -> str:
    if r["enabled"]:
        return "安全网关已启用：配置、可信审核台账、版本校验和 Hook 均已就位。\n"
    lines = ["安全网关未启用：不得宣称已安全部署。", "", "阻断项："] + ["- " + b for b in r["blockers"]]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="security_status", description="检查安全网关是否已完整启用（只读）")
    ap.add_argument("--config", help="网关配置文件（默认读环境变量 JIB_GATEWAY_CONFIG 或 ~/.jib/gateway.json）")
    ap.add_argument("--settings", default=".claude/settings.json", help="Claude Code 设置文件")
    ap.add_argument("--probe", action="store_true", help="实际执行 Hook 命令和网关代码路径（不调用真实接口）")
    a = ap.parse_args(argv)
    r = check(a.config, a.settings, probe=a.probe)
    sys.stdout.write(render(r))
    return 0 if r["enabled"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
