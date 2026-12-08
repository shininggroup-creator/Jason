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

from .config import (ACCOUNT_LEVEL_TOOLS, DESTRUCTIVE_TOOLS, ID_KEYS, ID_READ_TOOLS, META_TOOLS,
                     NOTE_WRITE_TOOLS, TOPIC_READ_TOOLS, TOPIC_WRITE_TOOLS, ConfigError, as_topic_list,
                     load_config, token_matches)

TOKEN_ENV = "JIB_HOOK_VALIDATION_TOKEN"
GETNOTE_RE = re.compile(r"^mcp__(?P<server>.*?getnote.*?)__(?P<tool>[A-Za-z0-9_]+)$", re.I)
ACCOUNT_RECALL_RE = re.compile(r"/open/api/v1/resource/recall(?!/knowledge)")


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
    if tool in TOPIC_READ_TOOLS:
        topics = as_topic_list(tool_input.get("topic_id"))
        if topics is None:
            return False, "%s 缺少 topic_id，拒绝" % tool
        allowed = cfg.formal_whitelist | (cfg.isolated if validation else frozenset())
        bad = [t for t in topics if t not in allowed]
        if bad:
            return False, "%s 的 topic_id 不在白名单内，拒绝（%d 个）" % (tool, len(bad))
        return True, ""
    if tool in DESTRUCTIVE_TOOLS:
        return False, "删除类工具 %s 一律拦截（删除数据须 Jason 本人确认）" % tool
    if tool in ID_READ_TOOLS:
        ids = _ids(tool_input)
        if not ids:
            return False, "%s 缺少笔记编号，拒绝" % tool
        if validation:
            return True, ""
        allow = cfg.formal_note_ids()
        if not allow:
            return False, "%s：未配置正式笔记允许清单，按默认拒绝处理" % tool
        bad = [i for i in ids if i not in allow]
        if bad:
            return False, "%s：%d 个编号不在正式笔记允许清单内（可能属于测试库、隔离库或候选知识），拒绝" % (tool, len(bad))
        return True, ""
    if tool in NOTE_WRITE_TOOLS:
        ids = _ids(tool_input)
        if not ids:
            return False, "%s 缺少笔记编号，拒绝" % tool
        if cfg.learning_safe_mode and set(ids) & cfg.formal_note_ids():
            return False, "LEARNING-SAFE-MODE：不得修改正式知识库笔记（%s）" % tool
        if not validation:
            # The hook cannot tell a test-library note from any other unknown note: fail closed.
            return False, "%s：修改已有笔记需要验证令牌（防止改动测试库或隔离库）" % tool
        return True, ""
    if tool in TOPIC_WRITE_TOOLS:
        topics = as_topic_list(tool_input.get("topic_id"))
        if topics is None:
            return False, "%s 缺少 topic_id，拒绝" % tool
        if any(t in cfg.test for t in topics):
            return False, "不得向测试库写入（%s）" % tool
        if cfg.learning_safe_mode and any(t in cfg.formal_whitelist for t in topics):
            return False, "LEARNING-SAFE-MODE：不得向正式知识库加入笔记（%s）" % tool
        if any(t not in cfg.known_topics for t in topics):
            return False, "%s 的 topic_id 未登记，拒绝" % tool
        return True, ""
    if tool in META_TOOLS:
        return True, ""
    return False, "未分类的 GetNote 工具 %s，按默认拒绝处理" % tool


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
