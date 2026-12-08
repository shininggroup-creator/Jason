"""Claude Code PreToolUse hook: block account-level GetNote retrieval.

Reads the hook payload JSON from stdin (``{"tool_name": ..., "tool_input": {...}}``).
Exit codes (Claude Code hook protocol): 0 = allow, 2 = block (reason on stderr).

Blocks:
  * GetNote account-level / unscoped tools: search_account_content, list_notes,
    list_sprouts, get_sprout (+ ``hook_extra_blocked_tools`` from the config);
  * GetNote topic-scoped read tools (search_knowledge_base, list_knowledge_base_notes, ...)
    whose topic_id is missing or not in ``formal_whitelist``. Quarantine/test topics are
    allowed only when env ``JIB_HOOK_VALIDATION_TOKEN`` matches ``validation_token_sha256``;
  * Bash commands that call the account-level REST recall endpoint
    (``/open/api/v1/resource/recall`` not followed by ``/knowledge``).

SECURITY-002 (merged d8ab145 + 1616cb2): a write token authorizes the operation only. Every write must name
a target: its topic_id must be in Jason's explicit ``writable_topics`` (never a test library; formal ones only
with learning_safe_mode off) and every existing note it touches (note_id / note_ids / parent_id) must be
attributed in ``note_topics_file`` to a writable library; unknown attribution, malformed ids or a missing map ->
blocked. share_note needs the share token AND an exact ``share_grants`` match (note + share_exclude_audio), and
notes of isolated libraries are never shared.

PHASE-004 additions (default deny):
  * read-by-id tools (get_note, batch_get_notes, read_note_section, ...) are allowed only when every
    id is in the formal note allowlist (``formal_note_ids_file``); with a valid validation token any id
    is allowed. Missing allowlist -> blocked;
  * delete/remove tools are always blocked (deleting data needs Jason's confirmation);
  * update_note/add_note_tags: blocked on formal notes while ``learning_safe_mode`` is on, and on any
    other note unless the validation token is set (test notes cannot be told apart);
    batch_add_notes_to_topic never into the test library, into formal topics only with safe mode off;
  * any GetNote tool not in a known class is blocked.

Fail-closed: if the payload or the gateway config cannot be read, GetNote tools are blocked.
Non-GetNote tools pass unless matched by the Bash rule.

Why: isolation cannot rely on prompts alone (docs/jib/test-isolation-plan.md).
Enable it via ``.claude/settings.json`` - see docs/jib/core002/usage.md (this module never
edits settings itself).
"""

import json
import os
import re
import sys
from typing import Optional, Tuple

from .config import (ACCOUNT_LEVEL_TOOLS, CREATE_TOOLS, DESTRUCTIVE_TOOLS, ID_KEYS, ID_READ_TOOLS, META_TOOLS,
                     MODIFY_TOOLS, NOTE_WRITE_TOOLS, PERMISSION_TOOLS, SHARE_TOOLS, TOPIC_READ_TOOLS,
                     TOPIC_WRITE_TOOLS, UNFILTERED_READ_TOOLS, UPLOAD_TOOLS, ConfigError, as_topic_list,
                     load_config, token_matches)

TOKEN_ENV = "JIB_HOOK_VALIDATION_TOKEN"
WRITE_ENV = "JIB_HOOK_WRITE_TOKEN"     # Jason's write authorization (create / modify / upload)
SHARE_ENV = "JIB_HOOK_SHARE_TOKEN"     # Jason's share authorization (share_note only)
GETNOTE_RE = re.compile(r"^mcp__(?P<server>.*?getnote.*?)__(?P<tool>[A-Za-z0-9_]+)$", re.I)
ACCOUNT_RECALL_RE = re.compile(r"/open/api/v1/resource/recall(?!/knowledge)")
# Any direct call to the GetNote REST API bypasses the gateway's per-item filter (SECURITY-001): blocked.
DIRECT_API_RE = re.compile(r"/open/api/v\d+/")


def getnote_tool(tool_name: str) -> Optional[str]:
    m = GETNOTE_RE.match(tool_name or "")
    return m.group("tool") if m else None


def decide(payload: dict, config_path: Optional[str] = None, env=None) -> Tuple[bool, str]:
    """Return (allowed, reason)."""
    env = os.environ if env is None else env
    if not isinstance(payload, dict):
        return False, "hook 输入不是 JSON 对象"
    tool_name = str(payload.get("tool_name") or "")
    tool_input = payload.get("tool_input") or {}
    if not isinstance(tool_input, dict):
        tool_input = {}
    if tool_name == "Bash":
        cmd = str(tool_input.get("command") or "")
        if ACCOUNT_RECALL_RE.search(cmd):
            return False, "禁止调用账号级召回接口 /resource/recall（会跨知识库）"
        if DIRECT_API_RE.search(cmd):
            return False, "禁止直接调用得到大脑接口（/open/api/...）：会绕过安全网关的逐条过滤"
        return True, ""
    tool = getnote_tool(tool_name)
    if tool is None:
        return True, ""
    if tool in ACCOUNT_LEVEL_TOOLS:
        return False, "禁止账号级/无范围检索工具 %s（会跨库，可能触及测试库）" % tool
    try:
        cfg = load_config(config_path)
    except ConfigError as e:
        return False, "网关配置不可用，按默认拒绝处理：%s" % e
    if tool in cfg.hook_extra_blocked_tools:
        return False, "配置禁止的工具 %s" % tool
    validation = token_matches(env.get(TOKEN_ENV), cfg.validation_token_sha256)
    write_ok = token_matches(env.get(WRITE_ENV), cfg.write_token_sha256)
    share_ok = token_matches(env.get(SHARE_ENV), cfg.share_token_sha256)
    if tool in TOPIC_READ_TOOLS:
        if not validation:
            # A PreToolUse hook can only allow or deny the call; it cannot filter the results item by item
            # (review status, version, mixed sources). Formal retrieval must go through RetrievalGateway.
            return False, "正式模式下不得直接调用 %s：结果无法逐条过滤，必须经安全网关（tools.jib.core.gateway）" % tool
        topics = as_topic_list(tool_input.get("topic_id"))
        if topics is None:
            return False, "%s 缺少 topic_id，拒绝" % tool
        bad = [t for t in topics if t not in cfg.known_topics]
        if bad:
            return False, "%s 的 topic_id 未登记，拒绝（%d 个）" % (tool, len(bad))
        return True, ""
    if tool in DESTRUCTIVE_TOOLS:
        return False, "删除类工具 %s 一律拦截（删除数据须 Jason 本人确认）" % tool
    if tool in ID_READ_TOOLS:
        ids = _ids(tool_input)
        if not ids:
            return False, "%s 缺少笔记编号，拒绝" % tool
        if validation:
            return True, ""
        return False, "正式模式下不得直接按编号读取（%s）：无法核对审核状态和版本，必须经安全网关" % tool
    if tool in UNFILTERED_READ_TOOLS:
        if validation:
            return True, ""
        return False, "%s 的结果无法逐条过滤，正式模式下关闭" % tool
    if tool in SHARE_TOOLS:
        if not cfg.share_token_sha256:
            return False, "未配置分享授权规则（share_token_sha256），分享一律拦截"
        if not share_ok:
            return False, "分享须 Jason 单独授权（%s）；验证令牌和写入授权都不能代替" % SHARE_ENV
        ok, why = _share_grant_ok(cfg, tool_input)
        if not ok:
            return False, why
        ids = _ids(tool_input)
        if not ids:
            return False, "%s 缺少笔记编号，拒绝" % tool
        owners, why = _attribute(cfg, ids)
        if why:
            return False, "%s：%s，按默认拒绝处理" % (tool, why)
        if owners & cfg.isolated:
            return False, "不得分享候选库或测试库中的笔记（%s）" % tool
        return True, ""
    if tool in PERMISSION_TOOLS:
        return False, "权限变更工具 %s 一律拦截（须 Jason 本人操作）" % tool
    if tool in NOTE_WRITE_TOOLS | TOPIC_WRITE_TOOLS | MODIFY_TOOLS | CREATE_TOOLS | UPLOAD_TOOLS:
        if not cfg.write_token_sha256 or not write_ok:
            return False, "%s 会写入或修改数据，须 Jason 的写入授权（%s）；验证令牌不能代替" % (tool, WRITE_ENV)
        return _write_target_ok(cfg, tool, tool_input)
    if tool in META_TOOLS:
        return True, ""
    return False, "未分类的 GetNote 工具 %s，按默认拒绝处理" % tool


# SECURITY-002: tools whose effect is not tied to an existing library (new library, upload credentials,
# raw upload of bytes). The uploaded object only lands somewhere through save_note / upload_knowledge_file,
# which are target-checked.
TARGETLESS_WRITE_TOOLS = frozenset({"create_topic", "upload_image", "get_upload_token", "get_knowledge_file_upload_token"})


def _attribute(cfg, ids) -> Tuple[frozenset, str]:
    """Return (topics owning the notes, "" ) or (empty, reason) when any note's library cannot be determined."""
    table = cfg.note_topics()
    if table is None:
        return frozenset(), "未配置或无法读取笔记归属表（note_topics_file），目标归属不明"
    owners = set()
    for i in ids:
        ts = table.get(str(i))
        if not ts:
            return frozenset(), "目标笔记未在归属表中登记，归属不明"
        if any(t not in cfg.known_topics for t in ts):
            return frozenset(), "目标笔记属于未登记的知识库，归属不明"
        owners |= ts
    return frozenset(owners), ""


def _share_grant_ok(cfg, tool_input: dict) -> Tuple[bool, str]:
    """SECURITY-002 (merged): the share token authorizes sharing in general; each call must also match one
    ``share_grants`` entry exactly - this note AND this scope (share_exclude_audio). No extra arguments."""
    if not cfg.share_grants:
        return False, "未配置分享授权清单（share_grants），分享一律拦截"
    if set(tool_input) - {"note_id", "share_exclude_audio"}:
        return False, "分享请求带有授权范围以外的参数，拒绝"
    nid = tool_input.get("note_id")
    if not isinstance(nid, (str, int)) or isinstance(nid, bool) or not str(nid).strip():
        return False, "分享缺少单个笔记编号，拒绝"
    excl = tool_input.get("share_exclude_audio", False)  # omitted = audio included (the wider scope)
    if not isinstance(excl, bool):
        return False, "share_exclude_audio 必须是 true 或 false"
    if (str(nid).strip(), excl) not in cfg.share_grants:
        return False, "这次分享的笔记或范围不在 Jason 的分享授权清单（share_grants）里，拒绝"
    return True, ""


def _malformed_note_ids(tool_input: dict) -> bool:
    """A note-id argument that is present but empty, or holds anything but ids, is malformed (fail closed):
    silently dropping bad entries would let the rest of the call through unchecked."""
    for k in ID_KEYS + ("parent_id",):
        if k not in tool_input or tool_input[k] is None:
            continue
        v = tool_input[k]
        if isinstance(v, (str, int)) and not isinstance(v, bool) and str(v).strip():
            continue
        if isinstance(v, list) and v and all(isinstance(x, (str, int)) and not isinstance(x, bool)
                                             and str(x).strip() for x in v):
            continue
        return True
    return False


def _write_target_ok(cfg, tool: str, tool_input: dict) -> Tuple[bool, str]:
    """Default deny: every write must name a target whose library is registered and writable."""
    if _malformed_note_ids(tool_input):
        return False, "%s 的笔记编号格式不对，拒绝" % tool
    if tool in TARGETLESS_WRITE_TOOLS:
        return True, ""
    raw_topic = tool_input.get("topic_id")
    topics = as_topic_list(raw_topic)
    if raw_topic not in (None, "") and topics is None:
        return False, "%s 的 topic_id 格式无法识别，归属不明，拒绝" % tool
    topics = topics or []
    ids = _ids(tool_input)
    parent = tool_input.get("parent_id") if tool == "save_note" else None
    if parent not in (None, ""):
        ids.append(str(parent))
    if tool in NOTE_WRITE_TOOLS | TOPIC_WRITE_TOOLS and not ids:
        return False, "%s 缺少笔记编号，拒绝" % tool
    if tool not in NOTE_WRITE_TOOLS and not topics:
        return False, "%s 未指定 topic_id，写入目标归属不明，按默认拒绝处理" % tool
    for t in topics:
        if t not in cfg.known_topics:
            return False, "%s 的 topic_id 未登记，归属不明，拒绝" % tool
        if t in cfg.test:
            return False, "不得向测试库写入（%s）" % tool
        if cfg.learning_safe_mode and t in cfg.formal_whitelist:
            return False, "LEARNING-SAFE-MODE：不得改动正式知识库（%s）" % tool
        if t not in cfg.writable_topics:
            return False, "%s 的目标库不在 Jason 确认的可写清单（writable_topics）里，拒绝" % tool
    if ids:
        owners, why = _attribute(cfg, ids)
        if why:
            return False, "%s：%s，按默认拒绝处理" % (tool, why)
        if owners & cfg.test:
            return False, "不得改动测试库中的笔记（%s）" % tool
        if cfg.learning_safe_mode and (owners & cfg.formal_whitelist or set(ids) & cfg.formal_note_ids()):
            return False, "LEARNING-SAFE-MODE：不得修改正式知识库笔记（%s）" % tool
        if not owners <= cfg.writable_topics:
            return False, "%s 的目标笔记不在可写范围，拒绝" % tool
    return True, ""


def _ids(tool_input: dict) -> list:
    out = []
    for k in ID_KEYS:
        v = tool_input.get(k)
        if isinstance(v, (str, int)) and str(v).strip():
            out.append(str(v).strip())
        elif isinstance(v, list):
            out += [str(x).strip() for x in v if isinstance(x, (str, int)) and str(x).strip()]
    return out


def main(stdin=None, stderr=None, config_path: Optional[str] = None, env=None) -> int:
    stdin = stdin or sys.stdin
    stderr = stderr or sys.stderr
    try:
        payload = json.loads(stdin.read() or "null")
    except (json.JSONDecodeError, ValueError):
        stderr.write("JIB hook: 无法解析输入，按默认拒绝处理\n")
        return 2
    allowed, reason = decide(payload, config_path, env)
    if allowed:
        return 0
    stderr.write("JIB hook 阻止：%s\n" % reason)
    return 2


if __name__ == "__main__":
    sys.exit(main())
