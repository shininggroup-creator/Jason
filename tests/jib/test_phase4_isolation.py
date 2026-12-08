"""PHASE-004 isolation: hook classes, read-by-id allowlist, candidate exclusion (fictional ids)."""
import json
import os
import tempfile
import unittest

from tools.jib.core import claude_hook
from tools.jib.core.config import GatewayConfig
from tools.jib.phase4 import build_note_allowlist, isolation_audit

P = "mcp__Get_GetNote_MCP__"


class TestHookPhase4(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.allow = os.path.join(d, "ids.json")
        json.dump({"note_ids": ["N1"]}, open(self.allow, "w"))
        self.owners = os.path.join(d, "note_topics.json")
        json.dump({"notes": {"N1": ["TF"], "N9": ["TQ"]}}, open(self.owners, "w"))
        self.cfg = os.path.join(d, "g.json")
        json.dump({"formal_whitelist": ["TF"], "test": ["TT"], "quarantine": ["TQ"], "formal_note_ids_file": self.allow,
                   "note_topics_file": self.owners, "writable_topics": ["TQ"],  # SECURITY-002（整合）：可写库须显式列出
                   "validation_token_sha256": __import__("hashlib").sha256(b"tok").hexdigest(),
                   "write_token_sha256": __import__("hashlib").sha256(b"wtok").hexdigest()}, open(self.cfg, "w"))

    def ok(self, tool, inp, env=None):
        return claude_hook.decide({"tool_name": P + tool, "tool_input": inp}, self.cfg, env or {})[0]

    def test_read_by_id(self):
        # SECURITY-001：正式模式下直接按编号读取一律拦截（无法核对审核状态和版本），只有验证模式可以
        self.assertFalse(self.ok("get_note", {"id": "N1"}))
        self.assertFalse(self.ok("get_note", {"id": "N9"}))
        self.assertFalse(self.ok("read_note_section", {"id": "N9", "offset": 0}))
        self.assertFalse(self.ok("batch_get_notes", {"ids": ["N1", "N9"]}))
        self.assertFalse(self.ok("batch_get_notes", {"ids": ["N1"]}))
        self.assertFalse(self.ok("get_note", {}))
        self.assertTrue(self.ok("get_note", {"id": "N9"}, {"JIB_HOOK_VALIDATION_TOKEN": "tok"}))

    def test_missing_allowlist_fails_closed(self):
        os.remove(self.allow)
        self.assertFalse(self.ok("get_note", {"id": "N1"}))

    def test_topic_scoped_detail_tools(self):
        self.assertFalse(self.ok("get_blogger_content_detail", {"topic_id": "TF", "post_id": "p"}))  # SECURITY-001
        self.assertTrue(self.ok("get_blogger_content_detail", {"topic_id": "TF", "post_id": "p"}, {"JIB_HOOK_VALIDATION_TOKEN": "tok"}))
        self.assertFalse(self.ok("get_blogger_content_detail", {"topic_id": "TT", "post_id": "p"}))
        self.assertFalse(self.ok("get_live_detail", {"live_id": "x"}))

    def test_destructive_and_writes(self):
        for t in ("delete_note", "delete_note_tag", "delete_topic_directory", "remove_note_from_topic"):
            self.assertFalse(self.ok(t, {"note_id": "N1", "topic_id": "TQ"}, {"JIB_HOOK_VALIDATION_TOKEN": "tok"}))
        self.assertFalse(self.ok("update_note", {"note_id": "N1"}, {"JIB_HOOK_VALIDATION_TOKEN": "tok"}))  # safe mode
        self.assertFalse(self.ok("update_note", {"note_id": "N9"}))  # unknown note without token
        # SECURITY-001：验证令牌不能授权写入；须 Jason 的写入授权
        self.assertFalse(self.ok("update_note", {"note_id": "N9"}, {"JIB_HOOK_VALIDATION_TOKEN": "tok"}))
        self.assertTrue(self.ok("update_note", {"note_id": "N9"}, {"JIB_HOOK_WRITE_TOKEN": "wtok"}))
        self.assertFalse(self.ok("update_note", {"note_id": "N1"}, {"JIB_HOOK_WRITE_TOKEN": "wtok"}))  # 正式笔记
        self.assertFalse(self.ok("batch_add_notes_to_topic", {"topic_id": "TT", "note_ids": ["N9"]}))
        self.assertFalse(self.ok("batch_add_notes_to_topic", {"topic_id": "TF", "note_ids": ["N9"]}))
        self.assertFalse(self.ok("batch_add_notes_to_topic", {"topic_id": "TQ", "note_ids": ["N9"]}))  # 无写入授权
        self.assertTrue(self.ok("batch_add_notes_to_topic", {"topic_id": "TQ", "note_ids": ["N9"]}, {"JIB_HOOK_WRITE_TOKEN": "wtok"}))
        # SECURITY-002：目标归属不明（未登记的笔记 N7）一律拒绝
        self.assertFalse(self.ok("update_note", {"note_id": "N7"}, {"JIB_HOOK_WRITE_TOKEN": "wtok"}))
        self.assertFalse(self.ok("batch_add_notes_to_topic", {"topic_id": "TQ", "note_ids": ["N9", "N7"]}, {"JIB_HOOK_WRITE_TOKEN": "wtok"}))
        self.assertFalse(self.ok("batch_add_notes_to_topic", {"topic_id": "TQ", "note_ids": ["N1"]}, {"JIB_HOOK_WRITE_TOKEN": "wtok"}))
        os.remove(self.owners)  # 归属表丢失：所有按笔记的写入都拒绝
        self.assertFalse(self.ok("update_note", {"note_id": "N9"}, {"JIB_HOOK_WRITE_TOKEN": "wtok"}))

    def test_account_level_and_unclassified(self):
        self.assertFalse(self.ok("list_reference_resources", {}))
        self.assertFalse(self.ok("some_new_tool", {"topic_id": "TF"}))
        self.assertTrue(self.ok("get_quota", {}))

    def test_audit_has_no_leaks_and_no_unclassified(self):
        rows = isolation_audit.audit()
        self.assertEqual([r["tool"] for r in rows if r["leaks"]], [])
        self.assertEqual([r["tool"] for r in rows if r["class"] == "unclassified"], [])


class TestAllowlist(unittest.TestCase):
    def test_candidates_excluded(self):
        d = tempfile.mkdtemp()
        b, i = os.path.join(d, "b.jsonl"), os.path.join(d, "i.json")
        with open(b, "w") as f:
            for nid, t in (("c1", "TF"), ("c2", "TF"), ("s1", "TF"), ("x1", "TT")):
                f.write(json.dumps({"note_id": nid, "topic_id": t}) + "\n")
        json.dump({"cards": [{"note_id": "c1", "review_status": "已二审"}, {"note_id": "c2", "review_status": "Claude 初审"},
                             {"note_id": "x1", "review_status": "已二审"}]}, open(i, "w"))
        cfg = GatewayConfig({"formal_whitelist": ["TF"], "test": ["TT"], "review_floor": "second_reviewed"})
        r = build_note_allowlist.build(b, i, cfg)
        self.assertEqual(r["note_ids"], ["c1"])
        self.assertEqual(build_note_allowlist.build(b, i, cfg, include_sources=True)["note_ids"], ["c1", "s1"])


if __name__ == "__main__":
    unittest.main()
