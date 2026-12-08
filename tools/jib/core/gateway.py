"""Retrieval safety gateway.

``RetrievalGateway(config, backend, registry)`` is the ONLY code path to the note backend.

Formal mode (default):
  * every call needs topic_id(s) and ALL of them must be in ``formal_whitelist``
    (cross-library calls with one non-whitelisted topic are denied as a whole);
  * account-level / unscoped tools (search_account_content, list_notes, sprouts, ...) are
    always denied;
  * every returned item is checked: note_id present, ``topics`` a non-empty list of strings,
    contains a requested topic, contains NO quarantine/test topic and no unknown topic.
    Anything that fails goes to ``rejected`` with a reason and never into ``accepted``;
  * review status comes from a TRUSTED registry (never from the item itself, never from a card's own
    "审核" line, never via the item's title); a recorded version must match the item's version. Below
    ``review_floor`` (unknown is always below) -> reject (default) or flag; withdrawn is
    always rejected.

Validation mode: only with a valid token (sha256 compared with ``validation_token_sha256``)
or ``authorized=True`` when the config sets ``allow_authorized_flag``. Allows whitelist +
quarantine + test topics; still denies account-level tools and unknown topics.

Every call (allowed or denied, both modes) is appended to the audit log as JSONL holding
only hashed ids, mode, outcome and reasons - never query text or note content.

Cache keys include (operation, mode, topic ids, ...); formal-mode cache hits are
re-checked anyway, so a poisoned cache cannot leak isolated items.
"""

import copy
import datetime as _dt
import hashlib
import hmac
import json
import os
from typing import Any, Callable, Dict, Iterable, List, Optional

from ..retrieval_eval import parse_card_id
from .card_schema import parse_skill_id
from .config import (ACCOUNT_LEVEL_TOOLS, REVIEW_LEVELS, ConfigError, GatewayConfig, as_topic_list,
                     id_hash, iter_unique, normalize_review, sha256_file, token_matches)

FORMAL = "formal"
VALIDATION = "validation"
MODES = (FORMAL, VALIDATION)


class GatewayDenied(PermissionError):
    def __init__(self, reason: str, message: str = ""):
        super().__init__("%s: %s" % (reason, message or reason))
        self.reason = reason


# ---------------------------------------------------------------------------
# Registry: review status lookup (built from the unified index)
# ---------------------------------------------------------------------------


class Registry:
    """Maps note_id and/or skill_id -> review status text (normalised on lookup).

    SECURITY-002: in formal mode the ONLY trusted source of review status is Jason's review ledger,
    loaded with ``Registry.from_ledger`` and pinned by sha256 in the gateway config
    (``review_ledger_sha256``). The gateway re-hashes the ledger file on every formal call; a changed,
    missing or unpinned ledger means every item is rejected (``review_record_untrusted`` /
    ``review_ledger_changed``).
      * ``Registry(...)`` built in code is UNTRUSTED (no hash, cannot admit anything in formal mode);
      * ``Registry.from_index`` copies the card's own self-declared status -> UNTRUSTED.
    Formal mode looks up by note_id only: a title such as "SK-001 已二审" never lends its status to another note.
    """

    def __init__(self, by_note: Optional[Dict[str, str]] = None,
                 by_skill: Optional[Dict[str, str]] = None, trusted: bool = False,
                 versions: Optional[Dict[str, str]] = None):
        self._by_note = {str(k): v for k, v in (by_note or {}).items()}
        self._by_skill = dict(by_skill or {})
        self._versions = {str(k): str(v) for k, v in (versions or {}).items() if v not in (None, "")}
        # ``trusted`` alone is not enough for formal mode: ledger_sha256/ledger_path must be set by from_ledger.
        self.trusted = trusted
        self.ledger_sha256: Optional[str] = None
        self.ledger_path: Optional[str] = None

    @classmethod
    def from_ledger(cls, path: str, expected_sha256: Optional[str]) -> "Registry":
        """Load Jason's review ledger ``{"entries": [{"note_id", "status", "version", ...}]}``.
        The bytes are read ONCE, hashed and parsed from the same buffer (no check-then-reopen race).
        Any hash mismatch, unreadable file, malformed entry or conflicting duplicate raises ConfigError."""
        if not expected_sha256 or len(str(expected_sha256)) != 64:
            raise ConfigError("审核台账未固定哈希（review_ledger_sha256），不予信任")
        try:
            with open(path, "rb") as fh:
                blob = fh.read()
        except OSError:
            raise ConfigError("找不到审核台账")
        actual = hashlib.sha256(blob).hexdigest()
        if not hmac.compare_digest(actual, str(expected_sha256).lower()):
            raise ConfigError("审核台账内容与固定哈希不符（可能被改动），不予信任")
        try:
            data = json.loads(blob.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise ConfigError("审核台账无法解析")
        entries = data.get("entries") if isinstance(data, dict) else None
        if not isinstance(entries, list):
            raise ConfigError("审核台账缺少 entries 列表")
        by_note, versions = {}, {}
        for e in entries:
            if not isinstance(e, dict) or e.get("note_id") in (None, "") or not isinstance(e.get("status"), str):
                raise ConfigError("审核台账有格式错误的条目，整份不予信任")
            nid = str(e["note_id"])
            ver = e.get("version")
            if nid in by_note and (by_note[nid] != e["status"] or versions.get(nid) != (str(ver) if ver not in (None, "") else None)):
                raise ConfigError("审核台账中同一笔记有互相矛盾的记录，整份不予信任")
            by_note[nid] = e["status"]
            if ver not in (None, ""):
                versions[nid] = str(ver)
        reg = cls(by_note, trusted=True, versions=versions)
        reg.ledger_sha256 = actual
        reg.ledger_path = path
        return reg

    def verify(self, expected_sha256: Optional[str]) -> Optional[str]:
        """Formal-mode trust check. Returns None when trusted, else a rejection reason."""
        if not self.trusted or not self.ledger_sha256 or not self.ledger_path:
            return "review_record_untrusted"
        if not expected_sha256 or not hmac.compare_digest(self.ledger_sha256, str(expected_sha256).lower()):
            return "review_record_untrusted"
        try:
            if sha256_file(self.ledger_path) != self.ledger_sha256:
                return "review_ledger_changed"
        except OSError:
            return "review_ledger_changed"
        return None

    @classmethod
    def from_index(cls, path: str) -> "Registry":
        """Load from unified_index ``skill_index.json``. Its review_status is copied from the card text
        (self-declared), so the registry is marked untrusted and cannot admit anything in formal mode."""
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        by_note, by_skill = {}, {}
        for c in data.get("cards", []):
            st = c.get("review_status", "unknown")
            if c.get("note_id") not in (None, "", "unknown"):
                by_note[str(c["note_id"])] = st
            if c.get("skill_id") not in (None, "", "unknown"):
                # duplicated ids: keep the LOWEST status (fail-closed)
                prev = by_skill.get(c["skill_id"])
                if prev is None or REVIEW_LEVELS[normalize_review(st)] < REVIEW_LEVELS[normalize_review(prev)]:
                    by_skill[c["skill_id"]] = st
        return cls(by_note, by_skill, trusted=False)

    def status(self, item: dict, by_title: bool = True) -> str:
        nid = item.get("note_id")
        if nid is not None and str(nid) in self._by_note:
            return normalize_review(self._by_note[str(nid)])
        if not by_title:
            return "unknown"
        sid = parse_skill_id(str(item.get("title") or "")) or parse_card_id(item.get("title"))
        if sid and sid in self._by_skill:
            return normalize_review(self._by_skill[sid])
        return "unknown"

    def version(self, note_id: Any) -> Optional[str]:
        return self._versions.get(str(note_id))


# ---------------------------------------------------------------------------
# Audit log
# ---------------------------------------------------------------------------


class AuditLog:
    def __init__(self, path: Optional[str] = None, salt: str = ""):
        self.path = path
        self.salt = salt
        self.entries: List[dict] = []

    def h(self, value: Any) -> str:
        return id_hash(value, self.salt)

    def write(self, entry: dict) -> None:
        entry = dict(entry, ts=_dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"))
        self.entries.append(entry)
        if self.path:
            d = os.path.dirname(self.path)
            if d:
                os.makedirs(d, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")


# ---------------------------------------------------------------------------
# Gateway
# ---------------------------------------------------------------------------


class GatewayResult:
    def __init__(self, mode: str, topics: List[str]):
        self.mode = mode
        self.topics = topics
        self.accepted: List[dict] = []
        self.flagged: List[dict] = []
        self.rejected: List[dict] = []  # {"note_hash", "reason"}
        self.from_cache = False

    def to_dict(self) -> dict:
        return {"mode": self.mode, "accepted": self.accepted, "flagged": self.flagged,
                "rejected": self.rejected, "from_cache": self.from_cache}


def _make_caller(backend) -> Callable:
    allowed = {"search_knowledge_base", "get_note"}

    def call(method: str, **kwargs):
        if method not in allowed:
            raise GatewayDenied("tool_not_allowed", method)
        return getattr(backend, method)(**kwargs)
    return call


class RetrievalGateway:
    """See module docstring. The backend is never exposed as a public attribute."""

    def __init__(self, config: GatewayConfig, backend, registry: Optional[Registry] = None,
                 mode: str = FORMAL, cache: Optional[dict] = None,
                 audit: Optional[AuditLog] = None):
        if not isinstance(config, GatewayConfig):
            raise TypeError("config 必须是 GatewayConfig 对象")
        if mode not in MODES:
            raise ValueError("mode 只能是 formal（正式）或 validation（验证）")
        self._cfg = config
        self._call = _make_caller(backend)
        self._registry = registry or Registry()
        self.default_mode = mode
        self._cache = cache if cache is not None else {}
        if audit is None:
            path = config.audit_log
            if path and mode == VALIDATION:
                root, ext = os.path.splitext(path)
                path = root + ".validation" + (ext or ".jsonl")
            audit = AuditLog(path, config.audit_salt)
        self.audit = audit

    @classmethod
    def formal_from_config(cls, config: GatewayConfig, backend, **kw) -> "RetrievalGateway":
        """Production entry point: formal gateway whose review registry is the hash-pinned ledger."""
        if not config.review_ledger:
            raise ConfigError("正式网关必须配置可信审核台账（review_ledger）")
        reg = Registry.from_ledger(config.review_ledger, config.review_ledger_sha256)
        return cls(config, backend, reg, mode=FORMAL, **kw)

    # -- public API ---------------------------------------------------------

    def search(self, query: str, topic_id: Any = None, limit: int = 10, mode: Optional[str] = None,
               token: Optional[str] = None, authorized: bool = False) -> GatewayResult:
        mode = mode or self.default_mode
        topics = self._authorize("search", mode, topic_id, token, authorized, query=query)
        key = ("search", mode, tuple(sorted(topics)), str(query), int(limit))
        if key in self._cache:
            res = self._recheck(self._cache[key], mode, topics)
            res.from_cache = True
            self._log("search", mode, topics, "allowed", "cache_hit", res, query=query)
            return res
        raw: List[dict] = []
        for t in topics:
            got = self._call("search_knowledge_base", topic_id=t, query=query, limit=limit)
            raw.extend(got or [])
        res = self._filter(raw, mode, topics)
        self._cache[key] = copy.deepcopy(res)
        self._log("search", mode, topics, "allowed", "ok", res, query=query)
        return res

    def get_note(self, note_id: str, topic_id: Any = None, mode: Optional[str] = None,
                 token: Optional[str] = None, authorized: bool = False) -> GatewayResult:
        """Direct read by id: the claimed topic must be allowed AND the note must belong to it."""
        mode = mode or self.default_mode
        if note_id is None or str(note_id).strip() == "":
            self._deny("get_note", mode, topic_id, "note_id_missing")
        topics = self._authorize("get_note", mode, topic_id, token, authorized, note_id=note_id)
        key = ("get_note", mode, tuple(sorted(topics)), str(note_id))
        if key in self._cache:
            res = self._recheck(self._cache[key], mode, topics)
            res.from_cache = True
            self._log("get_note", mode, topics, "allowed", "cache_hit", res, note_id=note_id)
            return res
        item = self._call("get_note", note_id=str(note_id))
        raw = [item] if item else []
        res = self._filter(raw, mode, topics, expect_note_id=str(note_id))
        self._cache[key] = copy.deepcopy(res)
        self._log("get_note", mode, topics, "allowed", "ok", res, note_id=note_id)
        return res

    def call_tool(self, tool: str, args: Optional[dict] = None, **auth) -> GatewayResult:
        """Route an MCP-style tool name. Account-level and unknown tools are denied."""
        name = tool.rsplit("__", 1)[-1]
        args = dict(args or {})
        mode = auth.get("mode") or self.default_mode
        if name in ACCOUNT_LEVEL_TOOLS:
            self._deny(name, mode, args.get("topic_id"), "account_level_forbidden")
        if name == "search_knowledge_base":
            return self.search(args.get("query", ""), args.get("topic_id"), int(args.get("limit", 10)), **auth)
        if name == "get_note":
            return self.get_note(args.get("note_id"), args.get("topic_id"), **auth)
        self._deny(name, mode, args.get("topic_id"), "tool_not_allowed")

    def __getattr__(self, name):  # never fall through to a backend
        if name in ACCOUNT_LEVEL_TOOLS:
            raise GatewayDenied("account_level_forbidden", name)
        raise AttributeError(name)

    # -- authorization ------------------------------------------------------

    def _authorize(self, op: str, mode: str, topic_id: Any, token, authorized, **ids) -> List[str]:
        if mode not in MODES:
            self._deny(op, mode, topic_id, "invalid_mode", **ids)
        if mode != self.default_mode:
            # SECURITY-002: validation and formal run in separate gateway instances (own cache, own audit
            # file); one instance never switches mode.
            self._deny(op, mode, topic_id, "mode_switch_forbidden", **ids)
        topics = as_topic_list(topic_id)
        if topics is None:
            self._deny(op, mode, topic_id, "topic_id_missing", **ids)
        topics = iter_unique(t.strip() for t in topics)
        cfg = self._cfg
        if mode == FORMAL:
            bad = [t for t in topics if t not in cfg.formal_whitelist]
            if bad:
                reason = "topic_isolated" if any(t in cfg.isolated for t in bad) else "topic_not_whitelisted"
                self._deny(op, mode, topics, reason, **ids)
        else:
            ok = token_matches(token, cfg.validation_token_sha256) or \
                (authorized is True and cfg.allow_authorized_flag)
            if not ok:
                self._deny(op, mode, topics, "validation_not_authorized", **ids)
            bad = [t for t in topics if t not in cfg.known_topics]
            if bad:
                self._deny(op, mode, topics, "topic_unknown", **ids)
        return topics

    def _deny(self, op, mode, topic_id, reason, **ids):
        topics = as_topic_list(topic_id) or []
        self._log(op, mode, topics, "denied", reason, None, **ids)
        raise GatewayDenied(reason)

    # -- result checks ------------------------------------------------------

    def _check_item(self, item: Any, mode: str, topics: List[str],
                    expect_note_id: Optional[str] = None) -> Optional[str]:
        """Return a rejection reason, or None when the item's provenance is acceptable."""
        cfg = self._cfg
        if not isinstance(item, dict):
            return "item_unparseable"
        nid = item.get("note_id")
        if nid is None or str(nid).strip() == "":
            return "note_id_missing"
        if expect_note_id is not None and str(nid) != expect_note_id:
            return "note_id_mismatch"
        if "topics" not in item:
            return "source_missing"
        ts = item["topics"]
        if not isinstance(ts, list):
            return "source_unparseable"
        if not ts:
            return "source_empty"
        # Real GetNote payloads carry topics as [{"id": ..., "name": ...}]; accept that shape.
        ts = [(t.get("id") or t.get("topic_id")) if isinstance(t, dict) else t for t in ts]
        if not all(isinstance(t, str) and t.strip() for t in ts):
            return "source_unparseable"
        ts = [t.strip() for t in ts]
        if mode == FORMAL:
            if any(t in cfg.isolated for t in ts):
                return "source_isolated"
            if any(t not in cfg.formal_whitelist for t in ts):
                return "source_mixed_unknown"
        else:
            if any(t not in cfg.known_topics for t in ts):
                return "source_mixed_unknown"
        if not any(t in topics for t in ts):
            return "source_mismatch"
        return None

    def _filter(self, raw: Iterable[Any], mode: str, topics: List[str],
                expect_note_id: Optional[str] = None) -> GatewayResult:
        res = GatewayResult(mode, topics)
        floor = REVIEW_LEVELS[self._cfg.review_floor]
        seen = set()
        trust_reason = None
        if mode == FORMAL:
            verify = getattr(self._registry, "verify", None)
            trust_reason = verify(self._cfg.review_ledger_sha256) if callable(verify) else "review_record_untrusted"
        for item in raw:
            reason = self._check_item(item, mode, topics, expect_note_id)
            nh = self.audit.h(item.get("note_id")) if isinstance(item, dict) else self.audit.h(None)
            if reason:
                res.rejected.append({"note_hash": nh, "reason": reason})
                continue
            nid = str(item["note_id"])
            if nid in seen:
                continue
            seen.add(nid)
            out = copy.deepcopy(item)
            status = self._registry.status(item, by_title=(mode != FORMAL))
            out["_review_status"] = status
            if mode == FORMAL:
                if trust_reason:
                    res.rejected.append({"note_hash": nh, "reason": trust_reason})
                    continue
                want = self._registry.version(nid) if hasattr(self._registry, "version") else None
                have = item.get("version")
                if want is not None and (have is None or str(have) != want):
                    res.rejected.append({"note_hash": nh, "reason": "version_mismatch"})
                    continue
                if want is None and self._cfg.require_version_match:
                    res.rejected.append({"note_hash": nh, "reason": "version_unrecorded"})
                    continue
                if status == "withdrawn":
                    res.rejected.append({"note_hash": nh, "reason": "review_withdrawn"})
                    continue
                if status == "unknown":
                    # not in the trusted ledger: never admitted in formal mode, whatever below_floor_policy says
                    res.rejected.append({"note_hash": nh, "reason": "review_unrecorded"})
                    continue
                if REVIEW_LEVELS[status] < floor:
                    if self._cfg.below_floor_policy == "reject":
                        res.rejected.append({"note_hash": nh, "reason": "review_below_floor:%s" % status})
                        continue
                    out["_flags"] = ["review_below_floor:%s" % status]
                    res.flagged.append({"note_hash": nh, "reason": "review_below_floor:%s" % status})
            res.accepted.append(out)
        return res

    def _recheck(self, cached: GatewayResult, mode: str, topics: List[str]) -> GatewayResult:
        res = self._filter([{k: v for k, v in it.items() if not k.startswith("_")}
                            for it in cached.accepted], mode, topics)
        res.rejected = copy.deepcopy(cached.rejected) + res.rejected
        return res

    # -- audit --------------------------------------------------------------

    def _log(self, op, mode, topics, outcome, reason, res: Optional[GatewayResult], **ids):
        a = self.audit
        entry = {"op": op, "mode": mode, "outcome": outcome, "reason": reason,
                 "topic_hashes": [a.h(t) for t in topics]}
        if "query" in ids:
            entry["query_hash"] = a.h(ids["query"])
        if "note_id" in ids:
            entry["note_hash"] = a.h(ids["note_id"])
        if res is not None:
            entry["accepted"] = [a.h(i.get("note_id")) for i in res.accepted]
            entry["rejected"] = res.rejected
        a.write(entry)
