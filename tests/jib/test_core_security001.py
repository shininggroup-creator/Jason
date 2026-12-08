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
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
REPO_SETTINGS = os.path.join(ROOT, ".claude", "settings.json")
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
        d = tempfile.mkdtemp()
        self.owners = os.path.join(d, "note_topics.json")
        json.dump({"notes": {"N1": [FORMAL], "NQ1": [QUAR], "NT1": [TEST]}}, open(self.owners, "w"))
        # SECURITY-002（整合）：可写库须显式列出（writable_topics），分享须有绑定笔记和范围的 share_grants
        self.p = cfg_file(write_token_sha256=sha(WRITE_TOK), share_token_sha256=sha(SHARE_TOK),
                          note_topics_file=self.owners, writable_topics=[QUAR],
                          share_grants=[{"note_id": "N1", "share_exclude_audio": False},
                                        {"note_id": "NQ1", "share_exclude_audio": False}])

    def test_unauthorized_create_upload_blocked(self):
        for t, inp in (("save_note", {"title": "x"}), ("create_topic", {"name": "x"}), ("upload_image", {}),
                       ("upload_knowledge_file", {}), ("get_upload_token", {}), ("create_topic_directory", {"topic_id": QUAR}),
                       ("update_topic_directory", {"topic_id": QUAR}), ("follow_topic_blogger", {"topic_id": QUAR})):
            self.assertFalse(allowed(t, inp, self.p), t)
            self.assertFalse(allowed(t, inp, self.p, {hook.TOKEN_ENV: TOKEN}), t + "（验证令牌不能授权写入）")

    def test_write_token_allows_non_formal_create(self):
        w = {hook.WRITE_ENV: WRITE_TOK}
        self.assertTrue(allowed("save_note", {"title": "x", "topic_id": QUAR}, self.p, w))
        self.assertTrue(allowed("update_note", {"note_id": "NQ1"}, self.p, w))
        self.assertTrue(allowed("create_topic", {"name": "x"}, self.p, w))  # 新建库，不涉及已有数据

    def test_write_target_unknown_denied(self):
        # SECURITY-002：写入目标归属不明时默认拒绝
        w = {hook.WRITE_ENV: WRITE_TOK}
        self.assertFalse(allowed("save_note", {"title": "x"}, self.p, w))                         # 无 topic_id
        self.assertFalse(allowed("save_note", {"title": "x", "topic_id": "KB_UNKNOWN"}, self.p, w))
        self.assertFalse(allowed("save_note", {"title": "x", "topic_id": QUAR, "parent_id": "N-UNREG"}, self.p, w))
        self.assertFalse(allowed("save_note", {"title": "x", "topic_id": QUAR, "parent_id": "N1"}, self.p, w))
        self.assertFalse(allowed("save_note", {"title": "x", "topic_id": {"id": QUAR}}, self.p, w))  # 格式无法识别
        self.assertFalse(allowed("update_note", {"note_id": "N-UNREG"}, self.p, w))
        self.assertFalse(allowed("add_note_tags", {"note_id": "NT1", "tags": ["x"]}, self.p, w))     # 测试库笔记
        self.assertFalse(allowed("update_note", {"note_id": "N1"}, self.p, w))                      # 正式笔记
        self.assertFalse(allowed("upload_knowledge_file", {"directory_id": "d"}, self.p, w))       # 无 topic_id
        self.assertFalse(allowed("follow_topic_live", {"topic_id": TEST, "link": "x"}, self.p, w))
        p2 = cfg_file(write_token_sha256=sha(WRITE_TOK))  # 未配置归属表
        self.assertFalse(allowed("update_note", {"note_id": "NQ1"}, p2, w))

    def test_share_target_unknown_or_isolated_denied(self):
        s = {hook.SHARE_ENV: SHARE_TOK}
        self.assertFalse(allowed("share_note", {"note_id": "N-UNREG"}, self.p, s))
        self.assertFalse(allowed("share_note", {"note_id": "NT1"}, self.p, s))
        self.assertFalse(allowed("share_note", {"note_id": "NQ1"}, self.p, s))
        self.assertFalse(allowed("share_note", {}, self.p, s))
        p2 = cfg_file(share_token_sha256=sha(SHARE_TOK))  # 未配置归属表
        self.assertFalse(allowed("share_note", {"note_id": "N1"}, p2, s))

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
    # SECURITY-002（整合）：台账必须带有效期 valid_until；正式模式强制版本校验，未写版本的条目默认补 v1
    out = []
    for e in entries:
        if isinstance(e, dict):
            e = dict(e) if "version" in e else dict(e, version="v1")
            if e["version"] is None:
                del e["version"]
        out.append(e)
    entries = out
    return _ledger_file(entries)


class FormalRetrieval(unittest.TestCase):
    def gw(self, items, registry, **cfg_over):
        pin = {"review_ledger_sha256": getattr(registry, "ledger_sha256", None),
               "review_ledger": getattr(registry, "ledger_path", None)}
        pin.update(cfg_over)
        return RetrievalGateway(config(**pin), FakeBackend(per_topic={FORMAL: items}), registry, mode=M_FORMAL)

    def test_in_code_registry_never_trusted(self):
        # SECURITY-002：代码里直接构造的 Registry，即使声明 trusted=True，也没有哈希，不能放行
        reg = Registry(by_note={"N1": "second_reviewed"}, trusted=True)
        res = self.gw([note("N1", [FORMAL])], reg).search("q", FORMAL)
        self.assertEqual(res.accepted, [])
        self.assertEqual([r["reason"] for r in res.rejected], ["review_record_untrusted"])

    def test_ledger_not_pinned_in_config_rejected(self):
        p, h = ledger_file([{"note_id": "N1", "status": "second_reviewed"}])
        reg = Registry.from_ledger(p, h)
        for over in ({"review_ledger_sha256": None}, {"review_ledger_sha256": "0" * 64}):
            res = self.gw([note("N1", [FORMAL])], reg, **over).search("q", FORMAL)
            self.assertEqual(res.accepted, [], over)
            # 整合后：未固定哈希 -> review_record_untrusted；固定的哈希与台账不符 -> review_ledger_changed
            self.assertIn(res.rejected[0]["reason"], ("review_record_untrusted", "review_ledger_changed"))

    def test_ledger_changed_after_load_rejected(self):
        p, h = ledger_file([{"note_id": "N1", "status": "second_reviewed"}])
        reg = Registry.from_ledger(p, h)
        g = self.gw([note("N1", [FORMAL])], reg)
        self.assertEqual(len(g.search("q", FORMAL).accepted), 1)
        json.dump({"entries": [{"note_id": "N1", "status": "deployed"}, {"note_id": "N2", "status": "deployed"}]},
                  open(p, "w"))
        res = g.search("q2", FORMAL)
        self.assertEqual(res.accepted, [])
        self.assertEqual(res.rejected[0]["reason"], "review_ledger_changed")
        os.remove(p)
        self.assertEqual(g.search("q3", FORMAL).accepted, [])

    def test_malformed_or_conflicting_ledger_refused(self):
        for entries in ([{"note_id": "N1"}], [{"status": "second_reviewed"}], ["N1"],
                        [{"note_id": "N1", "status": "second_reviewed"}, {"note_id": "N1", "status": "candidate"}]):
            p, h = ledger_file(entries)
            with self.assertRaises(C.ConfigError, msg=entries):
                Registry.from_ledger(p, h)

    def test_formal_from_config_loads_pinned_ledger(self):
        p, h = ledger_file([{"note_id": "N1", "status": "second_reviewed"}])
        be = FakeBackend(per_topic={FORMAL: [note("N1", [FORMAL])]})
        g = RetrievalGateway.formal_from_config(config(review_ledger=p, review_ledger_sha256=h), be)
        self.assertEqual(len(g.search("q", FORMAL).accepted), 1)
        with self.assertRaises(C.ConfigError):
            RetrievalGateway.formal_from_config(config(review_ledger=p, review_ledger_sha256="f" * 64), be)
        with self.assertRaises(C.ConfigError):
            RetrievalGateway.formal_from_config(config(review_ledger=None), be)

    def test_self_declared_review_status_not_trusted(self):
        d = tempfile.mkdtemp()
        idx = os.path.join(d, "skill_index.json")
        json.dump({"cards": [{"note_id": "N1", "skill_id": "SK-001", "review_status": "已二审"}]}, open(idx, "w"))
        res = self.gw([note("N1", [FORMAL])], Registry.from_index(idx)).search("q", FORMAL)
        self.assertEqual(res.accepted, [])
        self.assertIn("review_record_untrusted", [r["reason"] for r in res.rejected])

    def test_trusted_ledger_second_reviewed_accepted(self):
        p, h = ledger_file([{"note_id": "N1", "status": "second_reviewed", "version": "v3"}])
        reg = Registry.from_ledger(p, h)
        item = dict(note("N1", [FORMAL]), version="v3")
        self.assertEqual(len(self.gw([item], reg).search("q", FORMAL).accepted), 1)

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
        res = self.gw(items, reg).search("q", FORMAL)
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
        for item in (dict(note("N1", [FORMAL]), version="v4"), note("N1", [FORMAL])):
            res = self.gw([item], reg).search("q", FORMAL)
            self.assertEqual(res.accepted, [], item)

    def test_version_unrecorded_rejected_when_required(self):
        # 整合后版本校验在正式模式强制执行，不再依赖 require_version_match
        p, h = ledger_file([{"note_id": "N1", "status": "second_reviewed", "version": None}])
        reg = Registry.from_ledger(p, h)
        res = self.gw([dict(note("N1", [FORMAL]), version="v1")], reg, require_version_match=False).search("q", FORMAL)
        self.assertEqual(res.accepted, [])

    def test_withdrawn_after_cache_not_served(self):
        p, h = ledger_file([{"note_id": "N1", "status": "second_reviewed"}])
        reg = Registry.from_ledger(p, h)
        g = self.gw([note("N1", [FORMAL])], reg)
        self.assertEqual(len(g.search("q", FORMAL).accepted), 1)
        # 整合后正式模式不使用内存中的登记表对象（改它也无效），撤销通过改写台账完成，缓存命中同样失效
        reg._by_note["N1"] = "deployed"
        json.dump({"valid_until": "2099-12-31", "entries": [{"note_id": "N1", "status": "withdrawn", "version": "v1"}]},
                  open(p, "w"))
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
        from tools.jib.core import security_status as S
        p, h = ledger_file([{"note_id": "N1", "status": "second_reviewed", "version": "v1"}])
        cp = cfg_file(review_ledger=p, review_ledger_sha256=h, require_version_match=True)
        # 整合后四阶段验收：还须 Jason 对当前配置、台账和 settings 的授权记录
        ap = os.path.join(tempfile.mkdtemp(), "approval.json")
        r = S.check(config_path=cp, settings_path=REPO_SETTINGS, approval_path=ap)
        self.assertFalse(r["enabled"])
        self.assertEqual([k for k, v in r["stages"].items() if not v["ok"]], ["approval"])
        S.write_approval_template(ap, cp, REPO_SETTINGS, approved_by="Jason（虚构测试）")
        r = S.check(config_path=cp, settings_path=REPO_SETTINGS, probe=True, approval_path=ap)
        self.assertTrue(r["enabled"], r["blockers"])
        self.assertEqual(r["probes"], {"hook": [], "gateway": []})

    def test_matcher_must_really_match(self):
        # SECURITY-002：旧示例 "mcp__.*getnote.*" 区分大小写，匹配不到 mcp__Get_GetNote_MCP__*，Hook 实际不会被调用
        from tools.jib.core import security_status as S
        d = tempfile.mkdtemp()
        sp = os.path.join(d, "settings.json")
        json.dump({"hooks": {"PreToolUse": [{"matcher": "mcp__.*getnote.*|Bash",
                                              "hooks": [{"type": "command", "command": "python3 -m tools.jib.core.claude_hook"}]}]}},
                  open(sp, "w"))
        self.assertFalse(S._hook_registered(sp))
        self.assertTrue(any("matcher 不覆盖" in f for f in S.probe_hook(sp, project_dir=ROOT)))


class RealExecutionPath(unittest.TestCase):
    """SECURITY-002：按 Claude Code 的方式实际执行仓库 .claude/settings.json 里注册的 Hook 命令（子进程、
    stdin 传 JSON、CLAUDE_PROJECT_DIR），而不是只读配置文件。"""

    def run_hook(self, payload, cfgp=None, extra_env=None):
        import subprocess
        settings = json.load(open(REPO_SETTINGS, encoding="utf-8"))
        cmd = settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        env = {k: v for k, v in os.environ.items() if not k.startswith("JIB_")}
        env["CLAUDE_PROJECT_DIR"] = ROOT
        if cfgp:
            env["JIB_GATEWAY_CONFIG"] = cfgp
        env.update(extra_env or {})
        r = subprocess.run(["bash", "-c", cmd], input=json.dumps(payload), capture_output=True, text=True,
                           env=env, cwd=tempfile.gettempdir(), timeout=30)
        return r.returncode, r.stderr

    def test_probes_pass_without_config(self):
        from tools.jib.core import security_status as S
        self.assertEqual(S.probe_hook(REPO_SETTINGS, project_dir=ROOT, config_path="/nonexistent.json"), [])

    def test_probes_pass_with_config(self):
        from tools.jib.core import security_status as S
        self.assertEqual(S.probe_hook(REPO_SETTINGS, project_dir=ROOT, config_path=cfg_file()), [])

    def test_write_and_share_tokens_through_subprocess(self):
        d = tempfile.mkdtemp()
        owners = os.path.join(d, "note_topics.json")
        json.dump({"notes": {"NQ1": [QUAR], "N1": [FORMAL]}}, open(owners, "w"))
        cp = cfg_file(write_token_sha256=sha(WRITE_TOK), share_token_sha256=sha(SHARE_TOK), note_topics_file=owners,
                      writable_topics=[QUAR], share_grants=[{"note_id": "N1", "share_exclude_audio": False},
                                                            {"note_id": "NQ1", "share_exclude_audio": False}])
        w = {"JIB_HOOK_WRITE_TOKEN": WRITE_TOK}
        code, err = self.run_hook({"tool_name": P + "save_note", "tool_input": {"title": "x"}}, cp, w)
        self.assertEqual(code, 2)
        self.assertIn("归属不明", err)
        self.assertEqual(self.run_hook({"tool_name": P + "save_note", "tool_input": {"title": "x", "topic_id": QUAR}}, cp, w)[0], 0)
        self.assertEqual(self.run_hook({"tool_name": P + "update_note", "tool_input": {"note_id": "N-UNREG"}}, cp, w)[0], 2)
        self.assertEqual(self.run_hook({"tool_name": P + "share_note", "tool_input": {"note_id": "N1"}}, cp, w)[0], 2)
        s = {"JIB_HOOK_SHARE_TOKEN": SHARE_TOK}
        self.assertEqual(self.run_hook({"tool_name": P + "share_note", "tool_input": {"note_id": "N1"}}, cp, s)[0], 0)
        self.assertEqual(self.run_hook({"tool_name": P + "share_note", "tool_input": {"note_id": "NQ1"}}, cp, s)[0], 2)

    def test_gateway_probe(self):
        from tools.jib.core import security_status as S
        self.assertEqual(S.probe_gateway(), [])


if __name__ == "__main__":
    unittest.main()
