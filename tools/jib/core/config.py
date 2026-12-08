"""Gateway configuration: loading, validation and hashing helpers.

The real config (with real knowledge-base ids) lives OUTSIDE the repository:
path from env ``JIB_GATEWAY_CONFIG``, default ``~/.jib/gateway.json``.
The repository only ships ``config/gateway.example.json`` with placeholders.

Schema (all keys optional except ``formal_whitelist``)::

    {
      "formal_whitelist": ["KB_FORMAL_FAKE"],      # topics allowed in formal mode
      "quarantine": ["KB_QUARANTINE_FAKE"],        # candidate / isolation libraries
      "test": ["KB_TEST_FAKE"],                    # confidential test libraries
      "review_floor": "second_reviewed",           # minimum review level in formal mode
      "below_floor_policy": "reject",              # reject | flag
      "validation_token_sha256": "<hex>",          # sha256 of the validation token
      "allow_authorized_flag": false,              # allow authorized=True without token
      "audit_log": "~/.jib/gateway_audit.jsonl",   # null -> in-memory only
      "audit_salt": "",                            # optional salt for id hashes
      "hook_extra_blocked_tools": [],              # extra GetNote tool names the hook blocks
      "write_token_sha256": "<hex>",               # sha256 of Jason's write authorization (create/modify/upload)
      "share_token_sha256": "<hex>",               # sha256 of Jason's share authorization (share_note only)
      "review_ledger": "~/.jib/review_ledger.json", # trusted review records (outside the repo)
      "review_ledger_sha256": "<hex>",             # pin of the ledger file: any change must be re-approved
      "require_version_match": true,               # formal items need a recorded, matching version
      "note_topics_file": "~/.jib/note_topics.json", # SECURITY-002: note_id -> topics map for write/share targets
      "writable_topics": ["KB_QUARANTINE_FAKE"],   # libraries Jason allows writes into (explicit; never a test library)
      "share_grants": [{"note_id": "N", "share_exclude_audio": true}]  # exact share_note calls Jason approved
    }

Validation is fail-closed: overlapping formal/quarantine/test lists, unknown review
levels or unknown policies raise ``ConfigError``.
"""

import hashlib
import hmac
import json
import os
from typing import Any, Dict, FrozenSet, Iterable, Optional

ENV_VAR = "JIB_GATEWAY_CONFIG"
DEFAULT_PATH = os.path.join("~", ".jib", "gateway.json")

# Account-level / unscoped GetNote tools: never allowed through the gateway or the hook.
ACCOUNT_LEVEL_TOOLS: FrozenSet[str] = frozenset({
    "search_account_content", "list_notes", "list_sprouts", "get_sprout",
    "user_notes", "sprouts",
    "list_reference_resources",  # PHASE-004: lists synced references across the whole account
})
# Read tools that take a topic_id and must be checked against the whitelist.
TOPIC_READ_TOOLS: FrozenSet[str] = frozenset({
    "search_knowledge_base", "list_knowledge_base_notes", "list_knowledge_base_directories",
    "list_knowledge_base_bloggers", "list_knowledge_base_blogger_contents",
    "list_knowledge_base_lives",
    "get_blogger_content_detail", "get_live_detail",  # PHASE-004: both require topic_id (+ post_id / live_id)
})

# Hook classes (JIB-RECON-SECURITY-001, checked against the 52 tools of the GetNote MCP on 2026-12-08).
# Every GetNote tool is in exactly ONE class; anything unclassified is blocked.
# Read by id: content reads. The hook cannot filter results, so in formal mode they are closed (use the gateway).
ID_READ_TOOLS: FrozenSet[str] = frozenset({
    "get_note", "batch_get_notes", "read_note_section", "get_note_outline", "get_note_original",
    "get_note_transcript", "get_note_chapters", "get_note_marks", "get_note_timeline", "get_note_todos",
    "get_note_quick_note", "get_note_attachments",
})
# Content search outside the user's libraries (published workplace corpus): no per-item filtering possible.
UNFILTERED_READ_TOOLS: FrozenSet[str] = frozenset({"search_workplace_knowledge"})
# Deleting data needs Jason's confirmation (AGENTS.md rule 8): always blocked by the hook.
DESTRUCTIVE_TOOLS: FrozenSet[str] = frozenset({
    "delete_note", "delete_note_tag", "delete_topic_directory", "remove_note_from_topic",
})
# Writes that change an existing note.
NOTE_WRITE_TOOLS: FrozenSet[str] = frozenset({"update_note", "add_note_tags"})
# Writes into a topic.
TOPIC_WRITE_TOOLS: FrozenSet[str] = frozenset({"batch_add_notes_to_topic"})
# Other modifications of account state: directory structure, subscriptions.
MODIFY_TOOLS: FrozenSet[str] = frozenset({"update_topic_directory", "follow_topic_blogger", "follow_topic_live"})
# Create new notes / topics / directories.
CREATE_TOOLS: FrozenSet[str] = frozenset({"save_note", "create_topic", "create_topic_directory"})
# Uploads, including the issuing of upload credentials (a side effect in itself).
UPLOAD_TOOLS: FrozenSet[str] = frozenset({
    "upload_image", "upload_knowledge_file", "get_upload_token", "get_knowledge_file_upload_token",
})
# Sharing changes who can see a note: separate authorization, never implied by any other token.
SHARE_TOOLS: FrozenSet[str] = frozenset({"share_note"})
# Permission changes (none of the current 52 tools besides sharing; kept so new ones have a home).
PERMISSION_TOOLS: FrozenSet[str] = frozenset()
# No note content, no side effect, no cross-library reach.
META_TOOLS: FrozenSet[str] = frozenset({
    "list_knowledge_bases", "list_subscribed_knowledge_bases", "get_quota", "get_upload_config",
    "get_upload_operation", "get_knowledge_file_capabilities", "get_knowledge_file_upload_operation",
    "get_note_task_progress",
})
TOOL_CLASSES: Dict[str, FrozenSet[str]] = {
    "account_read": ACCOUNT_LEVEL_TOOLS, "topic_read": TOPIC_READ_TOOLS, "id_read": ID_READ_TOOLS,
    "unfiltered_read": UNFILTERED_READ_TOOLS, "create": CREATE_TOOLS, "note_write": NOTE_WRITE_TOOLS,
    "topic_write": TOPIC_WRITE_TOOLS, "modify": MODIFY_TOOLS, "upload": UPLOAD_TOOLS, "share": SHARE_TOOLS,
    "permission": PERMISSION_TOOLS, "delete": DESTRUCTIVE_TOOLS, "meta": META_TOOLS,
}
TOOL_CLASS_ZH = {"account_read": "账号级读取", "topic_read": "按库检索", "id_read": "按编号读取", "unfiltered_read": "无法过滤的检索",
                 "create": "创建", "note_write": "修改笔记", "topic_write": "写入知识库", "modify": "修改结构或订阅",
                 "upload": "上传", "share": "分享", "permission": "权限变更", "delete": "删除", "meta": "元信息读取"}
# Argument names checked against the real GetNote MCP schemas (2026-12-08): get_note / read_note_section /
# get_note_outline / get_note_original use "id"; batch_get_notes uses "ids"; share_note / update_note use
# "note_id"; batch_add_notes_to_topic uses "note_ids".
ID_KEYS = ("id", "ids", "note_id", "note_ids")

# Review ladder (standards.md §5). Higher = more trusted. Unknown is always below any floor.
REVIEW_LEVELS: Dict[str, int] = {
    "withdrawn": -2,         # 已下架: always rejected in formal mode
    "unknown": -1,
    "candidate": 0,          # 候选
    "needs_update": 0,       # 待更新 (overlay status: treated as candidate level)
    "possibly_outdated": 0,  # 可能过时 (overlay status)
    "same_source_reviewed": 1,  # 同源复核 (does NOT count as second review)
    "second_reviewed": 2,    # 已二审
    "deployed": 3,           # 已部署
}
REVIEW_ALIASES = [
    # order matters: first match wins
    ("已下架", "withdrawn"), ("withdrawn", "withdrawn"),
    ("待更新", "needs_update"), ("可能过时", "possibly_outdated"),
    ("已部署", "deployed"), ("deployed", "deployed"),
    ("已二审", "second_reviewed"), ("二审通过", "second_reviewed"),
    ("second_reviewed", "second_reviewed"),
    ("同源复核", "same_source_reviewed"), ("same_source_reviewed", "same_source_reviewed"),
    ("已审", "same_source_reviewed"), ("初审", "same_source_reviewed"),
    ("候选", "candidate"), ("candidate", "candidate"),
]
POLICIES = ("reject", "flag")


class ConfigError(ValueError):
    pass


def normalize_review(status: Optional[str]) -> str:
    """Map free-text review status to a ladder key. Anything unrecognised -> 'unknown'."""
    if not status or not isinstance(status, str):
        return "unknown"
    s = status.strip()
    if s in REVIEW_LEVELS:
        return s
    for needle, key in REVIEW_ALIASES:
        if needle in s:
            return key
    return "unknown"


def review_rank(status: Optional[str]) -> int:
    return REVIEW_LEVELS[normalize_review(status)]


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def id_hash(value: Any, salt: str = "") -> str:
    """Short, non-reversible id fingerprint for audit logs (never log raw ids)."""
    return hashlib.sha256((salt + "\x00" + str(value)).encode("utf-8")).hexdigest()[:16]


def token_matches(token: Optional[str], expected_sha256: Optional[str]) -> bool:
    if not token or not expected_sha256:
        return False
    return hmac.compare_digest(sha256_text(token), str(expected_sha256).lower())


def _str_list(cfg: dict, key: str) -> FrozenSet[str]:
    val = cfg.get(key, [])
    if val is None:
        return frozenset()
    if not isinstance(val, list) or not all(isinstance(x, str) and x.strip() for x in val):
        raise ConfigError("%s 必须是非空字符串列表" % key)
    return frozenset(x.strip() for x in val)


class GatewayConfig:
    """Validated, immutable view of the gateway config."""

    def __init__(self, raw: Dict[str, Any]):
        if not isinstance(raw, dict):
            raise ConfigError("配置必须是 JSON 对象")
        self.formal_whitelist = _str_list(raw, "formal_whitelist")
        if not self.formal_whitelist:
            raise ConfigError("formal_whitelist 不能为空")
        self.quarantine = _str_list(raw, "quarantine")
        self.test = _str_list(raw, "test")
        isolated = self.quarantine | self.test
        overlap = self.formal_whitelist & isolated
        if overlap:
            raise ConfigError("formal_whitelist 与 quarantine/test 重叠（%d 个）" % len(overlap))
        floor = raw.get("review_floor", "second_reviewed")
        if normalize_review(floor) == "unknown" or REVIEW_LEVELS[normalize_review(floor)] < 0:
            raise ConfigError("review_floor 无效")
        self.review_floor = normalize_review(floor)
        policy = raw.get("below_floor_policy", "reject")
        if policy not in POLICIES:
            raise ConfigError("below_floor_policy 只能是 reject 或 flag")
        self.below_floor_policy = policy
        tok = raw.get("validation_token_sha256")
        if tok is not None and (not isinstance(tok, str) or len(tok) != 64):
            raise ConfigError("validation_token_sha256 必须是 64 位十六进制")
        self.validation_token_sha256 = tok.lower() if tok else None
        self.allow_authorized_flag = bool(raw.get("allow_authorized_flag", False))
        log = raw.get("audit_log")
        self.audit_log = os.path.expanduser(log) if log else None
        self.audit_salt = str(raw.get("audit_salt", "") or "")
        self.hook_extra_blocked_tools = _str_list(raw, "hook_extra_blocked_tools")
        ids = raw.get("formal_note_ids_file")
        self.formal_note_ids_file = os.path.expanduser(ids) if ids else None
        self.learning_safe_mode = bool(raw.get("learning_safe_mode", True))
        for k in ("write_token_sha256", "share_token_sha256", "review_ledger_sha256"):
            v = raw.get(k)
            if v is not None and (not isinstance(v, str) or len(v) != 64):
                raise ConfigError("%s 必须是 64 位十六进制" % k)
        self.write_token_sha256 = (raw.get("write_token_sha256") or "").lower() or None
        self.share_token_sha256 = (raw.get("share_token_sha256") or "").lower() or None
        led = raw.get("review_ledger")
        self.review_ledger = os.path.expanduser(led) if led else None
        self.review_ledger_sha256 = (raw.get("review_ledger_sha256") or "").lower() or None
        self.require_version_match = bool(raw.get("require_version_match", False))
        nt = raw.get("note_topics_file")
        self.note_topics_file = os.path.expanduser(nt) if nt else None
        # SECURITY-002 (merged): writable libraries must be listed explicitly; nothing is writable by default.
        self._writable_topics = _str_list(raw, "writable_topics")
        if self._writable_topics & self.test:
            raise ConfigError("writable_topics 不得包含测试库")
        if self._writable_topics - self.known_topics:
            raise ConfigError("writable_topics 含未登记的知识库")
        self.share_grants = _share_grants(raw.get("share_grants"))

    def note_topics(self) -> Optional[Dict[str, FrozenSet[str]]]:
        """SECURITY-002: attribution map ``{"notes": {"<note_id>": ["<topic_id>", ...]}}`` used to decide
        which library a write/share target belongs to. Missing or unreadable or malformed file -> None, and
        the hook treats every note-targeted write/share as "attribution unknown" (deny)."""
        if not self.note_topics_file:
            return None
        try:
            with open(self.note_topics_file, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return None
        notes = data.get("notes") if isinstance(data, dict) else None
        if not isinstance(notes, dict):
            return None
        out = {}
        for k, v in notes.items():
            if not isinstance(v, list) or not v or not all(isinstance(t, str) and t.strip() for t in v):
                return None  # one malformed entry poisons the whole map (fail closed)
            out[str(k)] = frozenset(t.strip() for t in v)
        return out

    @property
    def writable_topics(self) -> FrozenSet[str]:
        """Libraries a write may target: those Jason listed in ``writable_topics``, minus test libraries (refused at
        load) and minus formal libraries while learning_safe_mode is on."""
        w = set(self._writable_topics) - set(self.test)
        if self.learning_safe_mode:
            w -= set(self.formal_whitelist)
        return frozenset(w)

    def formal_note_ids(self) -> FrozenSet[str]:
        """Allowlist of note ids that may enter a formal context (built by phase4.build_note_allowlist).
        Missing or unreadable file -> empty set, so every read-by-id is blocked (fail closed)."""
        if not self.formal_note_ids_file:
            return frozenset()
        try:
            with open(self.formal_note_ids_file, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return frozenset()
        ids = data.get("note_ids") if isinstance(data, dict) else data
        return frozenset(str(x) for x in ids) if isinstance(ids, list) else frozenset()

    @property
    def isolated(self) -> FrozenSet[str]:
        return self.quarantine | self.test

    @property
    def known_topics(self) -> FrozenSet[str]:
        return self.formal_whitelist | self.quarantine | self.test


SHARE_GRANT_KEYS = ("note_id", "share_exclude_audio")


def _share_grants(val) -> tuple:
    """``[{"note_id": str, "share_exclude_audio": bool}]``: each grant fixes the target AND the scope."""
    if val is None:
        return ()
    if not isinstance(val, list):
        raise ConfigError("share_grants 必须是列表")
    out = []
    for g in val:
        if not isinstance(g, dict) or set(g) != set(SHARE_GRANT_KEYS):
            raise ConfigError("share_grants 每一条必须且只能包含 note_id 和 share_exclude_audio")
        if not isinstance(g["note_id"], str) or not g["note_id"].strip():
            raise ConfigError("share_grants 的 note_id 必须是非空字符串")
        if not isinstance(g["share_exclude_audio"], bool):
            raise ConfigError("share_grants 的 share_exclude_audio 必须是 true 或 false")
        out.append((g["note_id"].strip(), g["share_exclude_audio"]))
    return tuple(out)


def config_path(path: Optional[str] = None) -> str:
    return os.path.expanduser(path or os.environ.get(ENV_VAR) or DEFAULT_PATH)


def load_config(path: Optional[str] = None) -> GatewayConfig:
    p = config_path(path)
    try:
        with open(p, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
    except FileNotFoundError:
        raise ConfigError("找不到网关配置文件（检查 %s 或 ~/.jib/gateway.json）" % ENV_VAR)
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise ConfigError("网关配置文件无法解析：%s" % e.__class__.__name__)
    return GatewayConfig(raw)


def as_topic_list(topic_id: Any) -> Optional[list]:
    """Normalise topic_id argument: str -> [str]; list of str -> list; else None."""
    if isinstance(topic_id, str):
        return [topic_id] if topic_id.strip() else None
    if isinstance(topic_id, (list, tuple)) and topic_id and all(isinstance(t, str) and t.strip() for t in topic_id):
        return list(topic_id)
    return None


def iter_unique(xs: Iterable[str]) -> list:
    seen, out = set(), []
    for x in xs:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out
