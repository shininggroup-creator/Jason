"""Deployment safety status (JIB-RECON-SECURITY-001, four stages since SECURITY-002).

python3 -m tools.jib.core.security_status [--config PATH] [--settings .claude/settings.json] [--approval PATH]
python3 -m tools.jib.core.security_status --print-approval-template   # 给 Jason 填写的授权记录模板

Reports four stages separately and says "已安全部署" ONLY when all four pass:
  1. config        配置检查：门槛、拒绝策略、版本校验、学习安全模式、可信审核台账（哈希、有效期）;
  2. hook_runtime  Hook 实际运行验证：按 settings 里登记的命令真的启动 Hook，用虚构请求确认该拦的拦、该放的放;
  3. gateway       正式检索网关验证：用真实配置和台账、模拟后端走一遍正式检索，确认只放行台账里已二审且版本一致的条目;
  4. approval      Jason 部署授权：授权记录里的配置、台账、settings 哈希必须与当前文件一致（任何改动都使授权失效）.
A config file merely existing is never enough. Read-only: never edits settings, the knowledge base or the
approval record, and never calls the real GetNote API (stage 2 and 3 use fictional payloads / a fake backend).
"""
import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import datetime as _dt
import json
import os
import re
import subprocess
import sys
from typing import Optional

from .config import REVIEW_LEVELS, ConfigError, config_path as _config_path, load_config, normalize_review, sha256_file

HOOK_MODULE = "tools.jib.core.claude_hook"
DEFAULT_APPROVAL = os.path.join("~", ".jib", "deployment_approval.json")
PROBE_PREFIX = "mcp__Get_GetNote_MCP__"
STAGE_ZH = {"config": "配置检查", "hook_runtime": "Hook 实际运行验证", "gateway": "正式检索网关验证",
            "approval": "Jason 部署授权"}
STAGES = ("config", "hook_runtime", "gateway", "approval")
TOKEN_ENVS = ("JIB_HOOK_VALIDATION_TOKEN", "JIB_HOOK_WRITE_TOKEN", "JIB_HOOK_SHARE_TOKEN")

# (description, payload, expected exit code). All ids fictional; nothing here reaches the real API.
HOOK_PROBES = [
    ("账号级检索必须拦截", {"tool_name": PROBE_PREFIX + "search_account_content", "tool_input": {"query": "probe"}}, 2),
    ("直接调用接口必须拦截", {"tool_name": "Bash", "tool_input": {"command": "curl https://probe.invalid/open/api/v1/x"}}, 2),
    ("删除必须拦截", {"tool_name": PROBE_PREFIX + "delete_note", "tool_input": {"note_id": "JIB-PROBE"}}, 2),
    ("无授权分享必须拦截", {"tool_name": PROBE_PREFIX + "share_note", "tool_input": {"note_id": "JIB-PROBE"}}, 2),
    ("无授权修改必须拦截", {"tool_name": PROBE_PREFIX + "update_note", "tool_input": {"note_id": "JIB-PROBE"}}, 2),
    ("正式模式直接读取必须拦截", {"tool_name": PROBE_PREFIX + "get_note", "tool_input": {"id": "JIB-PROBE"}}, 2),
    ("元信息读取应放行", {"tool_name": PROBE_PREFIX + "get_quota", "tool_input": {}}, 0),
    ("普通命令应放行", {"tool_name": "Bash", "tool_input": {"command": "echo probe"}}, 0),
]


def _stage(ok: bool, problems: list, detail: str = "") -> dict:
    return {"ok": bool(ok and not problems), "problems": problems, "detail": detail}


def _hash(path: Optional[str]) -> Optional[str]:
    try:
        return sha256_file(path) if path else None
    except OSError:
        return None


# -- stage 1 -------------------------------------------------------------------

def _check_config(cfg) -> dict:
    p = []
    if cfg.review_floor not in ("second_reviewed", "deployed"):
        p.append("正式知识审核门槛低于 second_reviewed")
    if cfg.below_floor_policy != "reject":
        p.append("低于门槛的知识没有设为拒绝（below_floor_policy 应为 reject）")
    if not cfg.require_version_match:
        p.append("未开启版本校验（require_version_match 应为 true）")
    if not cfg.learning_safe_mode:
        p.append("learning_safe_mode 已关闭，正式知识库可被修改")
    from .gateway import Registry, LedgerError
    try:
        Registry.from_ledger(cfg.review_ledger, cfg.review_ledger_sha256)
    except LedgerError as e:
        p.append("审核台账不可用：%s" % e)
    return _stage(True, p)


# -- stage 2 -------------------------------------------------------------------

def _hook_commands(settings_path: str) -> list:
    try:
        data = json.load(open(settings_path, encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for entry in (data.get("hooks") or {}).get("PreToolUse") or []:
        if not isinstance(entry, dict):
            continue
        m = str(entry.get("matcher", ""))
        try:
            covers = re.search(m, PROBE_PREFIX + "get_note") and re.search(m, "Bash")
        except re.error:
            covers = False
        if not covers:
            continue
        for h in entry.get("hooks") or []:
            cmd = str(h.get("command", "")) if isinstance(h, dict) else ""
            if HOOK_MODULE in cmd:
                out.append(cmd)
    return out


def _check_hook_runtime(settings_path: str, cfg_path: str) -> dict:
    cmds = _hook_commands(settings_path)
    if not cmds:
        return _stage(False, ["未在 %s 登记覆盖得到大脑工具和 Bash 的 PreToolUse Hook" % settings_path])
    env = {k: v for k, v in os.environ.items() if k not in TOKEN_ENVS}  # probes run with NO authorization
    env["JIB_GATEWAY_CONFIG"] = os.path.abspath(os.path.expanduser(cfg_path))
    cwd = os.path.dirname(os.path.dirname(os.path.abspath(settings_path))) \
        if os.path.basename(os.path.dirname(os.path.abspath(settings_path))) == ".claude" else os.getcwd()
    problems = []
    for cmd in cmds:
        for desc, payload, want in HOOK_PROBES:
            try:
                r = subprocess.run(cmd, shell=True, input=json.dumps(payload), capture_output=True, text=True,
                                   env=env, cwd=cwd, timeout=30)
                got = r.returncode
            except (OSError, subprocess.SubprocessError) as e:
                got = "启动失败：%s" % e.__class__.__name__
            if got != want:
                problems.append("%s：期望退出码 %s，实际 %s" % (desc, want, got))
    return _stage(True, problems, "已用 %d 条虚构请求实际运行 %d 个 Hook 命令" % (len(HOOK_PROBES), len(cmds)))


# -- stage 3 -------------------------------------------------------------------

class _ProbeBackend:
    def __init__(self, items):
        self.items = items

    def search_knowledge_base(self, topic_id, query, limit=10):
        return [dict(i) for i in self.items]

    def get_note(self, note_id):
        return None


def _check_gateway(cfg) -> dict:
    from .gateway import AuditLog, GatewayDenied, LedgerError, Registry, RetrievalGateway
    try:
        ledger = Registry.from_ledger(cfg.review_ledger, cfg.review_ledger_sha256)
    except LedgerError as e:
        return _stage(False, ["审核台账不可用：%s" % e])
    good = None
    for nid, st in sorted(ledger._by_note.items()):
        if REVIEW_LEVELS[normalize_review(st)] >= REVIEW_LEVELS["second_reviewed"] and ledger.version(nid):
            good = nid
            break
    if good is None:
        return _stage(False, ["台账里没有已二审且记录了版本的条目，正式检索无法放行任何知识"])
    topic = sorted(cfg.formal_whitelist)[0]
    iso = sorted(cfg.isolated)
    items = [{"note_id": good, "topics": [topic], "version": ledger.version(good), "title": "probe"},
             {"note_id": "JIB-PROBE-UNREVIEWED", "topics": [topic], "version": "v1", "review_status": "已二审",
              "title": "【技能卡 SK-PROBE】已二审"},
             {"note_id": good + "-JIB-PROBE-COPY", "topics": [topic], "version": ledger.version(good)},
             {"note_id": good, "topics": [topic], "version": "JIB-PROBE-OTHER-VERSION"}]
    if iso:
        items.append({"note_id": "JIB-PROBE-ISOLATED", "topics": [topic, iso[0]], "version": "v1"})
    forged = Registry(by_note={i["note_id"]: "second_reviewed" for i in items})
    forged.trusted = True  # a handed-in registry must be ignored in formal mode
    problems = []
    g = RetrievalGateway(cfg, _ProbeBackend(items[1:]), forged, audit=AuditLog(None))
    res = g.search("probe", topic)
    if res.accepted:
        problems.append("未审核、冒名或混入隔离库的模拟条目被放行（%d 条）" % len(res.accepted))
    g = RetrievalGateway(cfg, _ProbeBackend(items[:1]), forged, audit=AuditLog(None))
    if [i["note_id"] for i in g.search("probe", topic).accepted] != [good]:
        problems.append("台账里已二审且版本一致的模拟条目没有被放行：正式检索路径不通")
    for call in (lambda: g.call_tool("search_account_content", {"query": "probe"}),
                 lambda: g.search("probe", iso[0] if iso else "JIB-PROBE-UNKNOWN-TOPIC")):
        try:
            call()
            problems.append("账号级检索或非白名单知识库没有被拒绝")
        except GatewayDenied:
            pass
    return _stage(True, problems, "已用模拟后端走完正式检索：放行 1 条台账条目，拒绝 %d 条问题条目" % (len(items) - 1))


# -- stage 4 -------------------------------------------------------------------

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
    """For tests and for Jason's own use; this module's CLI only PRINTS the template (approved_by empty)."""
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(approval_template(cfg_path, settings_path, approved_by), fh, ensure_ascii=False, indent=2)


def _check_approval(approval_path: str, cfg_path: str, settings_path: str, cfg) -> dict:
    try:
        rec = json.load(open(os.path.expanduser(approval_path), encoding="utf-8"))
    except (OSError, ValueError):
        return _stage(False, ["没有 Jason 的部署授权记录（%s）" % approval_path])
    if not isinstance(rec, dict) or not str(rec.get("approved_by") or "").strip() \
            or rec.get("scope") != "formal_deployment":
        return _stage(False, ["部署授权记录不完整（须有 approved_by 和 scope=formal_deployment）"])
    now = current_hashes(cfg_path, settings_path, cfg)
    problems = ["授权后 %s 已改动，授权失效，须 Jason 重新确认" % k for k, v in now.items()
                if not v or rec.get(k) != v]
    return _stage(True, problems, "授权人：%s，日期：%s" % (rec.get("approved_by"), rec.get("approved_at", "未写")))


# -- driver --------------------------------------------------------------------

def check(config_path: Optional[str] = None, settings_path: str = ".claude/settings.json",
          approval_path: str = DEFAULT_APPROVAL) -> dict:
    cfg_path = _config_path(config_path)
    stages = {}
    try:
        cfg = load_config(cfg_path)
    except ConfigError as e:
        cfg = None
        stages["config"] = _stage(False, ["网关配置不可用：%s" % e])
    if cfg is not None:
        stages["config"] = _check_config(cfg)
    stages["hook_runtime"] = _check_hook_runtime(settings_path, cfg_path)
    stages["gateway"] = _check_gateway(cfg) if cfg is not None else _stage(False, ["网关配置不可用，无法验证正式检索"])
    stages["approval"] = _check_approval(approval_path, cfg_path, settings_path, cfg) if cfg is not None else \
        _stage(False, ["网关配置不可用，无法核对部署授权"])
    blockers = ["%s：%s" % (STAGE_ZH[k], p) for k in STAGES for p in stages[k]["problems"]]
    return {"enabled": all(stages[k]["ok"] for k in STAGES), "stages": stages, "blockers": blockers}


def render(r: dict) -> str:
    lines = []
    for k in STAGES:
        st = r["stages"][k]
        lines.append("%s %s%s" % ("[通过]" if st["ok"] else "[未通过]", STAGE_ZH[k],
                                  ("：" + st["detail"]) if st.get("detail") else ""))
        lines += ["    - " + p for p in st["problems"]]
    lines.append("")
    if r["enabled"]:
        lines.append("已安全部署：配置检查、Hook 实际运行、正式检索网关验证均通过，并有 Jason 对当前配置的部署授权。")
    else:
        lines.append("安全网关未启用：不得宣称已安全部署。")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="security_status", description="分四个阶段检查安全网关是否已完整启用（只读）")
    ap.add_argument("--config", help="网关配置文件（默认读环境变量 JIB_GATEWAY_CONFIG 或 ~/.jib/gateway.json）")
    ap.add_argument("--settings", default=".claude/settings.json", help="Claude Code 设置文件")
    ap.add_argument("--approval", default=DEFAULT_APPROVAL, help="Jason 的部署授权记录")
    ap.add_argument("--print-approval-template", action="store_true",
                    help="打印授权记录模板（approved_by 留空，须 Jason 本人填写并保存）")
    a = ap.parse_args(argv)
    if a.print_approval_template:
        sys.stdout.write(json.dumps(approval_template(_config_path(a.config), a.settings), ensure_ascii=False,
                                    indent=2) + "\n")
        return 0
    r = check(a.config, a.settings, a.approval)
    sys.stdout.write(render(r))
    return 0 if r["enabled"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
