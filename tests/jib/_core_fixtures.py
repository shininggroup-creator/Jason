"""Shared fakes for CORE-002 tests. All ids and content are fictional."""
import copy
import json
import os

import _helpers  # noqa: F401
from tools.jib.core.config import GatewayConfig

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "core002")
EXPORT = os.path.join(FIX, "export")
GATEWAY_CFG_PATH = os.path.join(FIX, "gateway.test.json")
TOKEN = "fake-validation-token"

FORMAL = "KB_FORMAL_FAKE"
FORMAL2 = "KB_FORMAL_FAKE_2"
QUAR = "KB_QUARANTINE_FAKE"
TEST = "KB_TEST_FAKE"


def raw_config(**over):
    with open(GATEWAY_CFG_PATH, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    raw.update(over)
    return raw


def config(**over) -> GatewayConfig:
    return GatewayConfig(raw_config(**over))


def note(nid, topics, title="虚构笔记", content="虚构正文", version="v1"):
    item = {"note_id": nid, "title": title, "content": content}
    if version is not None:
        item["version"] = version
    if topics is not ...:
        item["topics"] = topics
    return item


class FakeBackend:
    """Deliberately leaky backend: returns whatever it was told, regardless of topic."""

    def __init__(self, search_results=None, notes=None, per_topic=None):
        self.search_results = list(search_results or [])
        self.per_topic = dict(per_topic or {})
        self.notes = dict(notes or {})
        self.calls = []

    def search_knowledge_base(self, topic_id, query, limit=10):
        self.calls.append(("search_knowledge_base", topic_id, query))
        if topic_id in self.per_topic:
            return [copy.deepcopy(x) for x in self.per_topic[topic_id]]
        return [copy.deepcopy(x) for x in self.search_results]

    def get_note(self, note_id):
        self.calls.append(("get_note", note_id))
        n = self.notes.get(note_id)
        return copy.deepcopy(n) if n else None

    # account-level methods exist on the backend but must never be reached
    def search_account_content(self, *a, **kw):
        self.calls.append(("search_account_content",))
        return [note("N-LEAK", [TEST])]

    def list_notes(self, *a, **kw):
        self.calls.append(("list_notes",))
        return [note("N-LEAK", [TEST])]


def registry_all(status="second_reviewed", ids=()):
    """SECURITY-002：直接构造的登记表默认不可信，只用于验证（模拟）模式；正式模式只认配置里的可信审核台账。"""
    from tools.jib.core.gateway import Registry
    return Registry(by_note={i: status for i in ids})


FAR_FUTURE = "2099-12-31"


def ledger_file(entries, valid_until=FAR_FUTURE, extra=None):
    """写一份虚构的可信审核台账到临时目录，返回 (路径, sha256)。valid_until=None 表示不写有效期。"""
    import hashlib
    import tempfile
    data = {"entries": entries}
    if valid_until is not None:
        data["valid_until"] = valid_until
    data.update(extra or {})
    p = os.path.join(tempfile.mkdtemp(), "ledger.json")
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)
    with open(p, "rb") as fh:
        return p, hashlib.sha256(fh.read()).hexdigest()


def ledger_config(ids=(), status="second_reviewed", entries=None, version="v1", valid_until=FAR_FUTURE, **over):
    """正式模式用的配置：附带一份已固定哈希的虚构审核台账（ids 默认按 second_reviewed、版本 v1 登记）。"""
    if entries is None:
        entries = [{"note_id": i, "status": status, "version": version} for i in ids]
    p, h = ledger_file(entries, valid_until)
    over.setdefault("review_ledger", p)
    over.setdefault("review_ledger_sha256", h)
    return config(**over)
