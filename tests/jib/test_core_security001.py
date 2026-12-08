"""JIB-RECON-SECURITY-001：部署前安全验收（全部为虚构数据和模拟后端，不调用真实接口）。"""
import hashlib
import io
import json
import os
import tempfile
import unittest

from _core_fixtures import FORMAL, QUAR, TEST, TOKEN, FakeBackend, config, note, raw_config
from _core_fixtures import ledger_file as _ledger_file
from tools.jib.core import claude_hook as hook
from tools.jib.core import config as C
from tools.jib.core.gateway import FORMAL as M_FORMAL, GatewayDenied, Registry, RetrievalGateway

P = "mcp__Get_GetNote_MCP__"
WRITE_TOK, SHARE_TOK = "fake-write-token", "fake-share-token"
sha = lambda s: hashlib.sha256(s.encode()).hexdigest()

# 得到大脑 MCP 实际提供的 52 个工具（2026-12-08 会话中的工具清单）
ALL_52 = [
    "add_note_tags", "batch_add_notes_to_topic", "batch_get_notes", "create_topic", "create_topic_directory",
    "delete_note", "delete_note_tag", "delete_topic_directory", "follow_topic_blogger", "follow_topic_live",
    "get_blogger_content_detail", "get_knowledge_file_capabilities", "get_knowledge_file_upload_operation",
    "get_knowledge_file_upload_token", "get_live_detail", "get_note", "get_note_attachments", "get_note_chapters",
    "get_note_marks", "get_note_original", "get_note_outline", "get_note_quick_note", "get_note_task_progress",
    "get_note_timeline", "get_note_todos", "get_note_transcript", "get_quota", "get_sprout", "get_upload_config",
    "get_upload_operation", "get_upload_token", "list_knowledge_base_blogger_contents",
    "list_knowledge_base_bloggers", "list_knowledge_base_directories", "list_knowledge_base_lives",
    "list_knowledge_base_notes", "list_knowledge_bases", "list_notes", "list_reference_resources", "list_sprouts",
    "list_subscribed_knowledge_bases", "read_note_section", "remove_note_from_topic", "save_note",
    "search_account_content", "search_knowledge_base", "search_workplace_knowledge", "share_note", "update_note",
    "update_topic_directory", "upload_image", "upload_knowledge_file",
]


def cfg_file(**over):
    d = tempfile.mkdtemp()
    p = os.path.join(d, "g.json")
    raw = raw_config(**over)
    json.dump(raw, open(p, "w"))
    return p


def allowed(tool, inp, cfgp, env=None):
    return hook.decide({"tool_name": P + tool, "tool_input": inp}, cfgp, env or {})[0]


class ToolClassification(unittest.TestCase):
    def test_52_tools_each_in_exactly_one_class(self):
        self.assertEqual(len(ALL_52), 52)
        for t in ALL_52:
            hits = [k for k, v in C.TOOL_CLASSES.items() if t in v]
            self.assertEqual(len(hits), 1, (t, hits))

    def test_writes_not_meta(self):
        for t in ("save_note", "create_topic", "create_topic_directory", "update_topic_directory",
                  "follow_topic_blogger", "follow_topic_live", "upload_image", "upload_knowledge_file",
                  "get_upload_token", "get_knowledge_file_upload_token", "search_workplace_knowledge"):
            self.assertNotIn(t, C.META_TOOLS, t)

    def test_share_is_separate(self):
        self.assertNotIn("share_note", C.ID_READ_TOOLS)
        self.assertIn("share_note", C.SHARE_TOOLS)


class HookAuthorization(unittest.TestCase):
    def setUp(self):
        # SECURITY-002：分享还须绑定具体笔记和范围（share_grants）
        self.p = cfg_file(write_token_sha256=sha(WRITE_TOK), share_token_sha256=sha(SHARE_TOK),
                          share_grants=[{"note_id": "N1", "share_exclude_audio": False}])

    def test_unauthorized_create_upload_blocked(self):
        for t, inp in (("save_note", {"title": "x"}), ("create_topic", {"name": "x"}), ("upload_image", {}),
                       ("upload_knowledge_file", {}), ("get_upload_token", {}), ("create_topic_directory", {"topic_id": QUAR}),
                       ("update_topic_directory", {"topic_id": QUAR}), ("follow_topic_blogger", {"topic_id": QUAR})):
            self.assertFalse(allowed(t, inp, self.p), t)
            self.assertFalse(allowed(t, inp, self.p, {hook.TOKEN_ENV: TOKEN}), t + "（验证令牌不能授权写入）")

    def test_write_token_allows_non_formal_create(self):
        self.assertTrue(allowed("save_note", {"title": "x"}, self.p, {hook.WRITE_ENV: WRITE_TOK}))

    def test_formal_structure_not_modified_even_with_write_token(self):
        self.assertFalse(allowed("update_topic_directory", {"topic_id": FORMAL}, self.p, {hook.WRITE_ENV: WRITE_TOK}))
        self.assertFalse(allowed("create_topic_directory", {"topic_id": FORMAL}, self.p, {hook.WRITE_ENV: WRITE_TOK}))

    def test_unauthorized_modify_blocked(self):
        self.assertFalse(allowed("update_note", {"note_id": "N9"}, self.p, {hook.TOKEN_ENV: TOKEN}))
        self.assertFalse(allowed("batch_add_notes_to_topic", {"topic_id": QUAR, "note_ids": ["N9"]}, self.p))

    def test_unauthorized_share_blocked(self):
        for env in ({}, {hook.TOKEN_ENV: TOKEN}, {hook.WRITE_ENV: WRITE_TOK}):
            self.assertFalse(allowed("share_note", {"note_id": "N1"}, self.p, env), env)
        self.assertTrue(allowed("share_note", {"note_id": "N1"}, self.p, {hook.SHARE_ENV: SHARE_TOK}))

    def test_share_blocked_when_no_share_rule_configured(self):
        p = cfg_file()
        self.assertFalse(allowed("share_note", {"note_id": "N1"}, p, {hook.SHARE_ENV: SHARE_TOK}))

    def test_delete_always_blocked(self):
        env = {hook.TOKEN_ENV: TOKEN, hook.WRITE_ENV: WRITE_TOK, hook.SHARE_ENV: SHARE_TOK}
        for t in ("delete_note", "delete_note_tag", "delete_topic_directory", "remove_note_from_topic"):
            self.assertFalse(allowed(t, {"note_id": "N1", "topic_id": QUAR}, self.p, env), t)

    def test_direct_formal_reads_closed(self):
        # Hook 只能在调用前放行或拒绝，无法逐条过滤返回结果：正式模式下直接读取一律关闭，必须走网关
        self.assertFalse(allowed("search_knowledge_base", {"topic_id": FORMAL, "query": "q"}, self.p))
        self.assertFalse(allowed("list_knowledge_base_notes", {"topic_id": FORMAL}, self.p))
        self.assertFalse(allowed("get_note", {"id": "N1"}, self.p))
        self.assertFalse(allowed("search_workplace_knowledge", {"query": "q"}, self.p))

    def test_validation_mode_reads_allowed_but_isolated(self):
        env = {hook.TOKEN_ENV: TOKEN}
        self.assertTrue(allowed("search_knowledge_base", {"topic_id": QUAR, "query": "q"}, self.p, env))
        self.assertFalse(allowed("search_knowledge_base", {"topic_id": "KB_UNKNOWN", "query": "q"}, self.p, env))
        self.assertFalse(allowed("search_account_content", {"query": "q"}, self.p, env))

    def test_bash_direct_api_blocked(self):
        for cmd in ("curl https://example.invalid/open/api/v1/resource/recall/knowledge -d x",
                    "curl https://example.invalid/open/api/v1/resource/note/detail?id=1"):
            self.assertFalse(hook.decide({"tool_name": "Bash", "tool_input": {"command": cmd}}, self.p, {})[0], cmd)

    def test_bad_config_denies_everything(self):
        bad = os.path.join(tempfile.mkdtemp(), "g.json")
        open(bad, "w").write("{broken")
        for t in ("get_quota", "save_note", "share_note", "get_note"):
            self.assertFalse(allowed(t, {"note_id": "N1"}, bad), t)


def ledger_file(entries):
    # SECURITY-002：台账必须带有效期（valid_until）
    return _ledger_file(entries)


class FormalRetrieval(unittest.TestCase):
    def gw(self, items, registry, ledger=None, **cfg_over):
        # SECURITY-002：正式模式只认配置里固定哈希的台账；传入的 registry 在正式模式下被忽略
        if ledger is None and getattr(registry, "_ledger", None):
            ledger = registry._ledger
        if ledger:
            cfg_over.update(review_ledger=ledger[0], review_ledger_sha256=ledger[1])
        return RetrievalGateway(config(**cfg_over), FakeBackend(per_topic={FORMAL: items}), registry, mode=M_FORMAL)

    def test_self_declared_review_status_not_trusted(self):
        d = tempfile.mkdtemp()
        idx = os.path.join(d, "skill_index.json")
        json.dump({"cards": [{"note_id": "N1", "skill_id": "SK-001", "review_status": "已二审"}]}, open(idx, "w"))
        res = self.gw([note("N1", [FORMAL])], Registry.from_index(idx)).search("q", FORMAL)
        self.assertEqual(res.accepted, [])
        # SECURITY-002：没有可信台账时理由改为 review_ledger_unconfigured（自述状态从不被采信）
        self.assertIn("review_ledger_unconfigured", [r["reason"] for r in res.rejected])

    def test_trusted_ledger_second_reviewed_accepted(self):
        p, h = ledger_file([{"note_id": "N1", "status": "second_reviewed", "version": "v3"}])
        reg = Registry.from_ledger(p, h)
        item = dict(note("N1", [FORMAL]), version="v3")
        self.assertEqual(len(self.gw([item], reg, (p, h)).search("q", FORMAL).accepted), 1)

    def test_ledger_tampered_rejected(self):
        p, h = ledger_file([{"note_id": "N1", "status": "second_reviewed"}])
        with open(p, "a") as f:
            f.write(" ")
        with self.assertRaises(C.ConfigError):
            Registry.from_ledger(p, h)

    def test_candidate_unknown_withdrawn_rejected(self):
        p, h = ledger_file([{"note_id": "N1", "status": "candidate"}, {"note_id": "N2", "status": "withdrawn"},
                            {"note_id": "N3", "status": "same_source_reviewed"}])
        reg = Registry.from_ledger(p, h)
        items = [note(n, [FORMAL]) for n in ("N1", "N2", "N3", "N4")]
        res = self.gw(items, reg, (p, h)).search("q", FORMAL)
        self.assertEqual(res.accepted, [])
        self.assertEqual(len(res.rejected), 4)

    def test_title_impersonation_rejected(self):
        # 候选笔记借用已审技能卡的标题，不能借到审核状态
        reg = Registry(by_note={"N1": "second_reviewed"}, by_skill={"SK-001": "second_reviewed"})
        fake = note("N-CANDIDATE", [FORMAL], title="【技能卡 SK-001】已二审 · 竞争性假设")
        res = self.gw([fake], reg).search("q", FORMAL)
        self.assertEqual(res.accepted, [])

    def test_version_mismatch_rejected(self):
        p, h = ledger_file([{"note_id": "N1", "status": "second_reviewed", "version": "v3"}])
        reg = Registry.from_ledger(p, h)
        for item in (dict(note("N1", [FORMAL]), version="v4"), note("N1", [FORMAL], version=None)):
            res = self.gw([item], reg, (p, h)).search("q", FORMAL)
            self.assertEqual(res.accepted, [], item)

    def test_version_unrecorded_rejected_when_required(self):
        p, h = ledger_file([{"note_id": "N1", "status": "second_reviewed"}])
        reg = Registry.from_ledger(p, h)
        res = self.gw([dict(note("N1", [FORMAL]), version="v1")], reg, (p, h)).search("q", FORMAL)
        self.assertEqual(res.accepted, [])

    def test_withdrawn_after_cache_not_served(self):
        # SECURITY-002：撤销通过改写台账完成；旧实例的缓存命中也必须重新按台账过滤
        p, h = ledger_file([{"note_id": "N1", "status": "second_reviewed", "version": "v1"}])
        g = self.gw([note("N1", [FORMAL])], None, (p, h))
        self.assertEqual(len(g.search("q", FORMAL).accepted), 1)
        json.dump({"valid_until": "2099-12-31", "entries": [{"note_id": "N1", "status": "withdrawn"}]}, open(p, "w"))
        self.assertEqual(g.search("q", FORMAL).accepted, [])

    def test_quarantine_candidate_via_get_note_rejected(self):
        reg = Registry(by_note={"C1": "second_reviewed"})
        g = RetrievalGateway(config(), FakeBackend(notes={"C1": note("C1", [FORMAL, QUAR])}), reg)
        self.assertEqual(g.get_note("C1", FORMAL).accepted, [])
        with self.assertRaises(GatewayDenied):
            g.get_note("C1", QUAR)


class DeploymentStatus(unittest.TestCase):
    def test_not_enabled_without_config(self):
        from tools.jib.core import security_status as S
        r = S.check(config_path="/nonexistent.json", settings_path="/nonexistent-settings.json")
        self.assertFalse(r["enabled"])
        self.assertIn("不得宣称已安全部署", S.render(r))

    def test_not_enabled_without_hook_or_ledger(self):
        from tools.jib.core import security_status as S
        r = S.check(config_path=cfg_file(), settings_path="/nonexistent-settings.json")
        self.assertFalse(r["enabled"])
        self.assertTrue(any("审核台账" in x for x in r["blockers"]))
        self.assertTrue(any("Hook" in x for x in r["blockers"]))

    def test_enabled_only_when_everything_in_place(self):
        # SECURITY-002：配置齐全且 Hook 已登记仍不够，还须 Hook 实际运行、网关验证和 Jason 授权（见 test_core_security002）
        from tools.jib.core import security_status as S
        p, h = ledger_file([{"note_id": "N1", "status": "second_reviewed", "version": "v1"}])
        cp = cfg_file(review_ledger=p, review_ledger_sha256=h, require_version_match=True)
        d = tempfile.mkdtemp()
        sp = os.path.join(d, "settings.json")
        json.dump({"hooks": {"PreToolUse": [{"matcher": "mcp__.*getnote.*|Bash",
                                              "hooks": [{"type": "command", "command": "python3 -m tools.jib.core.claude_hook"}]}]}},
                  open(sp, "w"))
        r = S.check(config_path=cp, settings_path=sp, approval_path="/nonexistent-approval.json")
        self.assertTrue(r["stages"]["config"]["ok"], r["blockers"])
        self.assertTrue(r["stages"]["gateway"]["ok"], r["blockers"])
        self.assertFalse(r["enabled"])  # 无 Jason 授权记录、Hook 命令未在本目录实际跑通


if __name__ == "__main__":
    unittest.main()
