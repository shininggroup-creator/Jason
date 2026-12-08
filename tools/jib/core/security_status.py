"""Deployment safety status (JIB-RECON-SECURITY-001, SECURITY-002; four stages merged from 1616cb2).

python3 -m tools.jib.core.security_status [--config PATH] [--settings .claude/settings.json] [--approval PATH]
python3 -m tools.jib.core.security_status --print-approval-template   # 授权记录模板，须 Jason 本人填写

Four stages, reported separately; "已安全部署" ONLY when all four pass (the runtime probes ALWAYS run;
``--probe`` is kept for compatibility and changes nothing):
  1. config        配置检查：门槛、拒绝策略、版本校验、学习安全模式、可信审核台账（哈希、有效期）;
  2. hook_runtime  Hook 实际运行验证（见下）;
  3. gateway       正式检索网关验证：合成台账走一遍网关代码路径 + 用真实配置和台账、模拟后端走一遍正式检索;
  4. approval      Jason 部署授权：授权记录里的配置、台账、settings 哈希须与当前文件一致，任何改动都使授权失效.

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

import datetime as _dt

from .config import (REVIEW_LEVELS, ConfigError, config_path as _config_path, load_config, normalize_review,
                     sha256_file)

DEFAULT_APPROVAL = os.path.join("~", ".jib", "deployment_approval.json")
STAGES = ("config", "hook_runtime", "gateway", "approval")
STAGE_ZH = {"config": "配置检查", "hook_runtime": "Hook 实际运行验证", "gateway": "正式检索网关验证",
            "approval": "Jason 部署授权"}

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


# With a usable config, a metadata read must be ALLOWED: a hook that blocks every GetNote call is broken too.
CONFIG_PROBES = [("元信息读取 get_quota 应放行", {"tool_name": "mcp__Get_GetNote_MCP__get_quota", "tool_input": {}}, 0)]


def probe_hook(settings_path: str, project_dir: Optional[str] = None, config_path: Optional[str] = None,
               config_usable: bool = False) -> List[str]:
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
        for desc, payload, want in HOOK_PROBES + (CONFIG_PROBES if config_usable else []):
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
        json.dump({"valid_until": "2099-12-31", "entries": [{"note_id": "OK", "status": "second_reviewed", "version": "1"},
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
    # a handed-in registry (even marked trusted) must be ignored: only the pinned ledger decides
    forged = Registry(by_note={"LOW": "deployed", "UNREC": "deployed", "VER": "deployed"}, trusted=True)
    if sorted(i["note_id"] for i in RetrievalGateway(cfg, Leaky(), forged).search("probe", F).accepted) != ["OK"]:
        fails.append("未经哈希验证的审核记录放行了条目")
    loose = GatewayConfig({"formal_whitelist": [F], "quarantine": [Q], "test": [T], "review_ledger": led,
                           "review_ledger_sha256": h, "require_version_match": False, "review_floor": "候选",
                           "below_floor_policy": "flag", "audit_log": None})
    if sorted(i["note_id"] for i in RetrievalGateway(loose, Leaky()).search("probe", F).accepted) != ["OK"]:
        fails.append("配置放宽门槛、拒绝策略或版本校验后，正式检索跟着放宽")
    if RetrievalGateway(GatewayConfig({"formal_whitelist": [F], "audit_log": None}), Leaky(), forged).search(
            "probe", F).accepted:
        fails.append("没有可信台账时仍放行了条目")
    exp = os.path.join(d, "expired.json")
    with open(exp, "w", encoding="utf-8") as fh:
        json.dump({"valid_until": "2000-01-01", "entries": [{"note_id": "OK", "status": "second_reviewed", "version": "1"}]}, fh)
    ecfg = GatewayConfig({"formal_whitelist": [F], "review_ledger": exp, "audit_log": None,
                          "review_ledger_sha256": hashlib.sha256(open(exp, "rb").read()).hexdigest()})
    if RetrievalGateway(ecfg, Leaky()).search("probe", F).accepted:
        fails.append("过期的审核台账仍放行了条目")
    with open(led, "a", encoding="utf-8") as fh:
        fh.write(" ")
    if g.search("probe-after-tamper", F).accepted:
        fails.append("审核台账被改动后仍然放行条目")
    return fails


def probe_gateway_real(cfg) -> List[str]:
    """Run the formal path with the REAL config and ledger against a fake backend (fictional probe items around
    one ledger entry): the approved entry must pass, everything else must be rejected. No real API call."""
    from .gateway import AuditLog, GatewayDenied, LedgerError, Registry, RetrievalGateway

    class Fake:
        def __init__(self, items):
            self.items = items

        def search_knowledge_base(self, topic_id, query, limit=10):
            return [dict(i) for i in self.items]

        def get_note(self, note_id):
            return None

    try:
        ledger = Registry.from_ledger(cfg.review_ledger, cfg.review_ledger_sha256)
    except LedgerError as e:
        return ["审核台账不可用：%s" % e]
    good = next((nid for nid, st in sorted(ledger._by_note.items())
                 if REVIEW_LEVELS[normalize_review(st)] >= REVIEW_LEVELS["second_reviewed"] and ledger.version(nid)),
                None)
    if good is None:
        return ["台账里没有已二审且记录了版本的条目，正式检索无法放行任何知识"]
    topic, iso = sorted(cfg.formal_whitelist)[0], sorted(cfg.isolated)
    ver = ledger.version(good)
    bad = [{"note_id": "JIB-PROBE-UNREVIEWED", "topics": [topic], "version": "v1", "review_status": "已二审",
            "title": "【技能卡 SK-PROBE】已二审"},
           {"note_id": good + "-JIB-PROBE-COPY", "topics": [topic], "version": ver},
           {"note_id": good, "topics": [topic], "version": "JIB-PROBE-OTHER-VERSION"}]
    if iso:
        bad.append({"note_id": good, "topics": [topic, iso[0]], "version": ver})
    forged = Registry(by_note={i["note_id"]: "deployed" for i in bad}, trusted=True)  # must be ignored
    fails = []
    if RetrievalGateway(cfg, Fake(bad), forged, audit=AuditLog(None)).search("probe", topic).accepted:
        fails.append("真实配置下，未审核、冒名、版本不符或混入隔离库的模拟条目被放行")
    g = RetrievalGateway(cfg, Fake([{"note_id": good, "topics": [topic], "version": ver}]), audit=AuditLog(None))
    if [i["note_id"] for i in g.search("probe", topic).accepted] != [good]:
        fails.append("真实配置下，台账里已二审且版本一致的模拟条目没有被放行：正式检索路径不通")
    for call in (lambda: g.call_tool("search_account_content", {"query": "probe"}),
                 lambda: g.search("probe", iso[0] if iso else "JIB-PROBE-UNKNOWN-TOPIC")):
        try:
            call()
            fails.append("真实配置下，账号级检索或非白名单知识库没有被拒绝")
        except GatewayDenied:
            pass
    return fails


def _hash(path: Optional[str]) -> Optional[str]:
    try:
        return sha256_file(path) if path else None
    except OSError:
        return None


def current_hashes(cfg_path: str, settings_path: str, cfg=None) -> dict:
    return {"config_sha256": _hash(cfg_path), "settings_sha256": _hash(settings_path),
            "ledger_sha256": _hash(cfg.review_ledger) if cfg is not None else None}


def approval_template(cfg_path: str, settings_path: str, approved_by: str = "") -> dict:
    try:
        cfg = load_config(cfg_path)
    except ConfigError:
        cfg = None
    return dict(current_hashes(cfg_path, settings_path, cfg), scope="formal_deployment",
                approved_by=approved_by, approved_at=_dt.date.today().isoformat())


def write_approval_template(path: str, cfg_path: str, settings_path: str, approved_by: str) -> None:
    """For tests and for Jason's own use; the CLI only PRINTS the template (approved_by left empty)."""
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(approval_template(cfg_path, settings_path, approved_by), fh, ensure_ascii=False, indent=2)


def check_approval(approval_path: str, cfg_path: str, settings_path: str, cfg) -> List[str]:
    try:
        rec = json.load(open(os.path.expanduser(approval_path), encoding="utf-8"))
    except (OSError, ValueError):
        return ["没有 Jason 的部署授权记录（%s）" % approval_path]
    if not isinstance(rec, dict) or not str(rec.get("approved_by") or "").strip() \
            or rec.get("scope") != "formal_deployment":
        return ["部署授权记录不完整（须有 approved_by 和 scope=formal_deployment）"]
    return ["授权后 %s 对应的文件已改动或缺失，授权失效，须 Jason 重新确认" % k
            for k, v in current_hashes(cfg_path, settings_path, cfg).items() if not v or rec.get(k) != v]


def _config_problems(cfg) -> List[str]:
    p = []
    if cfg.review_floor not in ("second_reviewed", "deployed"):
        p.append("正式知识审核门槛低于 second_reviewed")
    if cfg.below_floor_policy != "reject":
        p.append("低于门槛的知识没有设为拒绝（below_floor_policy 应为 reject）")
    if not cfg.require_version_match:
        p.append("未开启版本校验（require_version_match 应为 true）")
    if not cfg.learning_safe_mode:
        p.append("learning_safe_mode 已关闭，正式知识库可被修改")
    if not cfg.review_ledger or not cfg.review_ledger_sha256:
        p.append("未配置可信审核台账（review_ledger 和 review_ledger_sha256）")
    else:
        from .gateway import LedgerError, Registry
        try:
            Registry.from_ledger(cfg.review_ledger, cfg.review_ledger_sha256)
        except LedgerError as e:
            p.append("审核台账不可用：%s" % e)
    return p


def check(config_path: Optional[str] = None, settings_path: str = ".claude/settings.json",
          probe: bool = True, approval_path: str = DEFAULT_APPROVAL, project_dir: Optional[str] = None) -> dict:
    """``probe`` is accepted for compatibility only: the runtime stages always run (SECURITY-002)."""
    cfg_path = _config_path(config_path)
    stages = {k: [] for k in STAGES}
    try:
        cfg = load_config(cfg_path)
    except ConfigError as e:
        cfg = None
        stages["config"].append("网关配置不可用：%s" % e)
    if cfg is not None:
        stages["config"] += _config_problems(cfg)
    if not _hook_registered(settings_path):
        stages["hook_runtime"].append("未在 %s 注册 PreToolUse Hook（matcher 须真正匹配得到大脑工具和 Bash）"
                                      % settings_path)
    hook_fails = probe_hook(settings_path, project_dir=project_dir, config_path=cfg_path,
                            config_usable=cfg is not None)
    stages["hook_runtime"] += hook_fails
    gw_fails = probe_gateway()
    if cfg is not None:
        gw_fails += probe_gateway_real(cfg)
    else:
        gw_fails.append("网关配置不可用，无法用真实配置验证正式检索")
    stages["gateway"] += gw_fails
    if cfg is not None:
        stages["approval"] += check_approval(approval_path, cfg_path, settings_path, cfg)
    else:
        stages["approval"].append("网关配置不可用，无法核对部署授权")
    blockers = ["%s：%s" % (STAGE_ZH[k], p) for k in STAGES for p in stages[k]]
    return {"enabled": not blockers, "blockers": blockers,
            "stages": {k: {"ok": not v, "problems": v} for k, v in stages.items()},
            "probes": {"hook": hook_fails, "gateway": gw_fails}}


def render(r: dict) -> str:
    lines = []
    for k in STAGES:
        st = r["stages"][k]
        lines.append("%s %s" % ("[通过]" if st["ok"] else "[未通过]", STAGE_ZH[k]))
        lines += ["    - " + p for p in st["problems"]]
    lines.append("")
    if r["enabled"]:
        lines.append("已安全部署：配置检查、Hook 实际运行验证、正式检索网关验证均通过，并有 Jason 对当前配置的部署授权。")
    else:
        lines.append("安全网关未启用：不得宣称已安全部署。")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="security_status", description="分四个阶段检查安全网关是否已完整启用（只读）")
    ap.add_argument("--config", help="网关配置文件（默认读环境变量 JIB_GATEWAY_CONFIG 或 ~/.jib/gateway.json）")
    ap.add_argument("--settings", default=".claude/settings.json", help="Claude Code 设置文件")
    ap.add_argument("--approval", default=DEFAULT_APPROVAL, help="Jason 的部署授权记录")
    ap.add_argument("--probe", action="store_true", help="（兼容旧用法；实测现在总是执行）")
    ap.add_argument("--print-approval-template", action="store_true",
                    help="打印授权记录模板（approved_by 留空，须 Jason 本人核对后填写并保存）")
    a = ap.parse_args(argv)
    if a.print_approval_template:
        sys.stdout.write(json.dumps(approval_template(_config_path(a.config), a.settings), ensure_ascii=False,
                                    indent=2) + "\n")
        return 0
    r = check(a.config, a.settings, approval_path=a.approval)
    sys.stdout.write(render(r))
    return 0 if r["enabled"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
