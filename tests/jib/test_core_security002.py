"""JIB-RECON-SECURITY-002：最终安全加固与部署验收（全部为虚构数据和模拟后端，不调用真实接口）。

整合说明：本文件来自 1616cb2，已按与 d8ab145 整合后的设计调整——笔记归属用 note_topics_file（归属表），
可写库用显式的 writable_topics，save_note 必须带 topic_id，隔离库笔记不可分享，同一网关实例不能切换模式。"""
import hashlib
import json
import os
import sys
import tempfile
import unittest

from _core_fixtures import (FORMAL, QUAR, TEST, TOKEN, FakeBackend, config, ledger_config, ledger_file, note,
                            raw_config, registry_all)
from tools.jib.core import claude_hook as hook
from tools.jib.core import config as C
from tools.jib.core.gateway import FORMAL as M_FORMAL, GatewayDenied, Registry, RetrievalGateway

P = "mcp__Get_GetNote_MCP__"
WRITE_TOK, SHARE_TOK = "fake-write-token", "fake-share-token"
sha = lambda s: hashlib.sha256(s.encode()).hexdigest()
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def accepted_ids(res):
    return [i["note_id"] for i in res.accepted]


def reasons(res):
    return [r["reason"] for r in res.rejected]


# ---------------------------------------------------------------------------
# 一、强制可信审核台账
# ---------------------------------------------------------------------------


class TrustedLedgerEnforced(unittest.TestCase):
    def test_direct_registry_untrusted_by_default(self):
        self.assertFalse(Registry(by_note={"N1": "second_reviewed"}).trusted)
        self.assertFalse(Registry().trusted)

    def test_formal_ignores_handmade_registry_without_ledger(self):
        reg = Registry(by_note={"N1": "second_reviewed"})
        reg.trusted = True  # 手工把自建登记表标成可信：正式模式也不认
        res = RetrievalGateway(config(), FakeBackend([note("N1", [FORMAL])]), reg).search("q", FORMAL)
        self.assertEqual(res.accepted, [])
        self.assertIn("review_record_untrusted", reasons(res))

    def test_formal_uses_ledger_not_passed_registry(self):
        # 台账只登记了 N1；外部传入的登记表说 N2 已二审，也不能放行 N2
        cfg = ledger_config(ids=("N1",))
        reg = Registry(by_note={"N1": "second_reviewed", "N2": "second_reviewed"})
        res = RetrievalGateway(cfg, FakeBackend([note("N1", [FORMAL]), note("N2", [FORMAL])]), reg).search("q", FORMAL)
        self.assertEqual(accepted_ids(res), ["N1"])

    def test_self_declared_and_title_never_count(self):
        cfg = ledger_config(ids=("N1",))
        items = [dict(note("N2", [FORMAL]), review_status="已二审"),
                 note("N3", [FORMAL], title="【技能卡 SK-001】已二审")]
        res = RetrievalGateway(cfg, FakeBackend(items)).search("q", FORMAL)
        self.assertEqual(res.accepted, [])

    def test_ledger_missing_corrupt_expired_or_tampered_denies_all(self):
        item = note("N1", [FORMAL])
        cases = {}
        p, h = ledger_file([{"note_id": "N1", "status": "second_reviewed", "version": "v1"}])
        os.remove(p)
        cases["missing"] = config(review_ledger=p, review_ledger_sha256=h)
        p, h = ledger_file([{"note_id": "N1", "status": "second_reviewed", "version": "v1"}])
        with open(p, "a") as fh:
            fh.write(" ")
        cases["tampered"] = config(review_ledger=p, review_ledger_sha256=h)
        d = tempfile.mkdtemp()
        p = os.path.join(d, "ledger.json")
        open(p, "w").write("{broken")
        cases["corrupt"] = config(review_ledger=p, review_ledger_sha256=hashlib.sha256(b"{broken").hexdigest())
        cases["expired"] = ledger_config(ids=("N1",), valid_until="2000-01-01")
        cases["no_expiry"] = ledger_config(ids=("N1",), valid_until=None)
        cases["bad_expiry"] = ledger_config(ids=("N1",), valid_until="明年")
        p, h = ledger_file("not-a-list")
        cases["bad_entries"] = config(review_ledger=p, review_ledger_sha256=h)
        cases["no_pin"] = config(review_ledger=p)
        for name, cfg in cases.items():
            res = RetrievalGateway(cfg, FakeBackend([item])).search("q", FORMAL)
            self.assertEqual(res.accepted, [], name)
            self.assertTrue(any(r.startswith("review_ledger_") or r == "review_record_untrusted" for r in reasons(res)),
                            (name, reasons(res)))

    def test_formal_floor_policy_version_cannot_be_loosened(self):
        entries = [{"note_id": "N-OK", "status": "second_reviewed", "version": "v1"},
                   {"note_id": "N-LOW", "status": "candidate", "version": "v1"},
                   {"note_id": "N-SAME", "status": "same_source_reviewed", "version": "v1"},
                   {"note_id": "N-NOVER", "status": "second_reviewed"}]
        cfg = ledger_config(entries=entries, review_floor="候选", below_floor_policy="flag",
                            require_version_match=False)
        items = [note(n, [FORMAL]) for n in ("N-OK", "N-LOW", "N-SAME", "N-NOVER")]
        res = RetrievalGateway(cfg, FakeBackend(items)).search("q", FORMAL)
        self.assertEqual(accepted_ids(res), ["N-OK"])
        self.assertEqual(res.flagged, [])
        self.assertIn("version_unrecorded", reasons(res))

    def test_revocation_reaches_long_running_gateway_and_cache(self):
        p, h = ledger_file([{"note_id": "N1", "status": "second_reviewed", "version": "v1"}])
        g = RetrievalGateway(config(review_ledger=p, review_ledger_sha256=h), FakeBackend([note("N1", [FORMAL])]))
        self.assertEqual(accepted_ids(g.search("q", FORMAL)), ["N1"])
        # Jason 撤销审核：台账被改写。旧实例里固定的哈希不再匹配 -> 缓存命中也一律拒绝
        with open(p, "w") as fh:
            json.dump({"valid_until": "2099-12-31",
                       "entries": [{"note_id": "N1", "status": "withdrawn", "version": "v1"}]}, fh)
        res = g.search("q", FORMAL)
        self.assertTrue(res.from_cache)
        self.assertEqual(res.accepted, [])

    def test_revocation_with_repinned_ledger_applies_to_cache(self):
        # 台账和配置同时更新（新哈希），共享缓存里旧的“已放行”结果也不再生效
        cache = {}
        be = FakeBackend([note("N1", [FORMAL])])
        g1 = RetrievalGateway(ledger_config(ids=("N1",)), be, cache=cache)
        self.assertEqual(accepted_ids(g1.search("q", FORMAL)), ["N1"])
        g2 = RetrievalGateway(ledger_config(ids=("N1",), status="withdrawn"), be, cache=cache)
        res = g2.search("q", FORMAL)
        self.assertTrue(res.from_cache)
        self.assertEqual(res.accepted, [])

    def test_validation_results_marked_and_isolated_from_formal(self):
        be = FakeBackend(per_topic={QUAR: [note("NQ", [QUAR])], FORMAL: [note("N1", [FORMAL]), note("N2", [FORMAL])]})
        cfg = ledger_config(ids=("N1",))
        sim = registry_all(ids=("NQ", "N1", "N2"))
        v = RetrievalGateway(cfg, be, sim, mode="validation")
        r = v.search("q", QUAR, token=TOKEN)
        self.assertEqual(accepted_ids(r), ["NQ"])
        self.assertTrue(all(i.get("_validation_only") for i in r.accepted))
        with self.assertRaises(GatewayDenied):  # 验证实例不能切换到正式模式
            v.search("q", FORMAL, mode=M_FORMAL)
        # 正式实例即使拿到模拟登记表也只按台账过滤（N2 不在台账里）
        f = RetrievalGateway(cfg, be, sim).search("q", FORMAL)
        self.assertEqual(accepted_ids(f), ["N1"])
        self.assertFalse(any(i.get("_validation_only") for i in f.accepted))


# ---------------------------------------------------------------------------
# 二、写入和分享权限
# ---------------------------------------------------------------------------


def hook_cfg(**over):
    d = tempfile.mkdtemp()
    formal_ids = os.path.join(d, "formal_ids.json")
    json.dump({"note_ids": ["NF1"]}, open(formal_ids, "w"))
    owners = os.path.join(d, "note_topics.json")
    json.dump({"notes": {"NW1": [QUAR], "NW2": [QUAR], "NF1": [FORMAL], "NF2": [FORMAL], "NT1": [TEST]}},
              open(owners, "w"))
    base = dict(write_token_sha256=sha(WRITE_TOK), share_token_sha256=sha(SHARE_TOK),
                formal_note_ids_file=formal_ids, note_topics_file=owners, writable_topics=[QUAR],
                share_grants=[{"note_id": "NF1", "share_exclude_audio": True}])
    base.update(over)
    p = os.path.join(d, "g.json")
    json.dump(raw_config(**base), open(p, "w"))
    return p


def ok(tool, inp, cfgp, env=None):
    return hook.decide({"tool_name": P + tool, "tool_input": inp}, cfgp, env if env is not None else {})[0]


W = {hook.WRITE_ENV: WRITE_TOK}


class WriteOwnership(unittest.TestCase):
    def setUp(self):
        self.p = hook_cfg()

    def test_token_alone_does_not_prove_ownership(self):
        self.assertFalse(ok("update_note", {"note_id": "N-UNKNOWN", "content": "x"}, self.p, W))
        self.assertFalse(ok("add_note_tags", {"note_id": "N-UNKNOWN", "tags": ["x"]}, self.p, W))
        self.assertTrue(ok("update_note", {"note_id": "NW1", "content": "x"}, self.p, W))

    def test_formal_and_test_notes_never_modified(self):
        self.assertFalse(ok("update_note", {"note_id": "NF1", "content": "x"}, self.p, W))
        self.assertFalse(ok("update_note", {"note_id": "NF2", "content": "x"}, self.p, W))
        self.assertFalse(ok("add_note_tags", {"note_id": "NT1", "tags": ["x"]}, self.p, W))

    def test_ownership_unconfirmable_denies(self):
        p = hook_cfg(note_topics_file=None)
        self.assertFalse(ok("update_note", {"note_id": "NW1"}, p, W))
        p = hook_cfg(note_topics_file="/nonexistent/note_topics.json")
        self.assertFalse(ok("update_note", {"note_id": "NW1"}, p, W))

    def test_no_writable_topics_means_no_writes(self):
        p = hook_cfg(writable_topics=None)
        self.assertFalse(ok("update_note", {"note_id": "NW1"}, p, W))
        self.assertFalse(ok("save_note", {"title": "x", "topic_id": QUAR}, p, W))

    def test_malformed_ids_denied(self):
        for inp in ({"note_id": ""}, {"note_id": []}, {"note_id": ["NW1", {"x": 1}]}, {"note_id": True}):
            self.assertFalse(ok("update_note", inp, self.p, W), inp)

    def test_mixed_ids_denied(self):
        self.assertFalse(ok("batch_add_notes_to_topic", {"topic_id": QUAR, "note_ids": ["NW1", "N-X"]}, self.p, W))
        self.assertTrue(ok("batch_add_notes_to_topic", {"topic_id": QUAR, "note_ids": ["NW1", "NW2"]}, self.p, W))

    def test_save_note_parent_must_be_owned(self):
        q = {"title": "x", "topic_id": QUAR}
        self.assertFalse(ok("save_note", dict(q, parent_id="N-X"), self.p, W))
        self.assertFalse(ok("save_note", dict(q, parent_id="NF1"), self.p, W))
        self.assertTrue(ok("save_note", dict(q, parent_id="NW1"), self.p, W))
        self.assertFalse(ok("save_note", {"title": "x"}, self.p, W))  # 整合后：不带 topic_id 归属不明，拒绝

    def test_topic_id_missing_or_wrong_cannot_bypass(self):
        for t in ("create_topic_directory", "update_topic_directory", "follow_topic_blogger", "follow_topic_live",
                  "batch_add_notes_to_topic"):
            base = {"note_ids": ["NW1"]} if t == "batch_add_notes_to_topic" else {}
            self.assertFalse(ok(t, base, self.p, W), t + " 缺 topic_id")
            self.assertFalse(ok(t, dict(base, topic_id=""), self.p, W), t + " 空 topic_id")
            self.assertFalse(ok(t, dict(base, topic_id=[]), self.p, W), t + " 空列表")
            self.assertFalse(ok(t, dict(base, topic_id=FORMAL), self.p, W), t + " 正式库")
            self.assertFalse(ok(t, dict(base, topic_id=TEST), self.p, W), t + " 测试库")
            self.assertFalse(ok(t, dict(base, topic_id="KB_UNKNOWN"), self.p, W), t + " 未登记")
            self.assertFalse(ok(t, dict(base, topic_id=[QUAR, FORMAL]), self.p, W), t + " 混合")
            self.assertTrue(ok(t, dict(base, topic_id=QUAR), self.p, W), t)

    def test_save_note_topic_checked(self):
        for t in (FORMAL, TEST, "KB_UNKNOWN", ""):
            self.assertFalse(ok("save_note", {"title": "x", "topic_id": t}, self.p, W), t)
        self.assertTrue(ok("save_note", {"title": "x", "topic_id": QUAR}, self.p, W))

    def test_test_library_never_writable_even_if_configured(self):
        with self.assertRaises(C.ConfigError):
            C.GatewayConfig(raw_config(writable_topics=[TEST]))

    def test_formal_writable_topic_still_blocked_in_safe_mode(self):
        p = hook_cfg(writable_topics=[QUAR, FORMAL])
        self.assertFalse(ok("create_topic_directory", {"topic_id": FORMAL}, p, W))

    def test_delete_and_permission_still_blocked(self):
        env = {hook.TOKEN_ENV: TOKEN, hook.WRITE_ENV: WRITE_TOK, hook.SHARE_ENV: SHARE_TOK}
        for t in ("delete_note", "delete_note_tag", "delete_topic_directory", "remove_note_from_topic"):
            self.assertFalse(ok(t, {"note_id": "NW1", "topic_id": QUAR}, self.p, env), t)


class ShareGrants(unittest.TestCase):
    def setUp(self):
        self.p = hook_cfg()
        self.env = {hook.SHARE_ENV: SHARE_TOK}

    def test_share_bound_to_target_and_scope(self):
        self.assertTrue(ok("share_note", {"note_id": "NF1", "share_exclude_audio": True}, self.p, self.env))
        self.assertFalse(ok("share_note", {"note_id": "NF2", "share_exclude_audio": True}, self.p, self.env))
        self.assertFalse(ok("share_note", {"note_id": "NF1", "share_exclude_audio": False}, self.p, self.env))
        self.assertFalse(ok("share_note", {"note_id": "NF1"}, self.p, self.env))  # 范围不明：默认含录音
        self.assertFalse(ok("share_note", {"note_id": "NF1", "share_exclude_audio": True, "extra": 1}, self.p,
                            self.env))
        self.assertFalse(ok("share_note", {"note_id": ["NF1"], "share_exclude_audio": True}, self.p, self.env))

    def test_share_needs_token_and_grants(self):
        self.assertFalse(ok("share_note", {"note_id": "NF1", "share_exclude_audio": True}, self.p, W))
        p = hook_cfg(share_grants=None)
        self.assertFalse(ok("share_note", {"note_id": "NF1", "share_exclude_audio": True}, p, self.env))

    def test_isolated_or_unattributed_note_not_shared_even_with_grant(self):
        p = hook_cfg(share_grants=[{"note_id": "NW1", "share_exclude_audio": True},
                                   {"note_id": "N-UNREG", "share_exclude_audio": True}])
        self.assertFalse(ok("share_note", {"note_id": "NW1", "share_exclude_audio": True}, p, self.env))
        self.assertFalse(ok("share_note", {"note_id": "N-UNREG", "share_exclude_audio": True}, p, self.env))

    def test_bad_grants_config_rejected(self):
        for bad in ([{"note_id": ""}], [{"share_exclude_audio": True}], "NW1", [{"note_id": "N", "x": 1}]):
            with self.assertRaises(C.ConfigError, msg=str(bad)):
                C.GatewayConfig(raw_config(share_grants=bad))


# ---------------------------------------------------------------------------
# 三、真实运行路径验收（security_status 四个阶段）
# ---------------------------------------------------------------------------


def deploy_fixture(register_hook=True, hook_cmd=None, approve=True, ledger_entries=None):
    from tools.jib.core import security_status as S
    d = tempfile.mkdtemp()
    entries = ledger_entries if ledger_entries is not None else \
        [{"note_id": "N1", "status": "second_reviewed", "version": "v1"}]
    lp, lh = ledger_file(entries)
    cp = os.path.join(d, "gateway.json")
    json.dump(raw_config(review_ledger=lp, review_ledger_sha256=lh, require_version_match=True,
                         learning_safe_mode=True), open(cp, "w"))
    sp = os.path.join(d, "settings.json")
    cmd = hook_cmd or "cd %s && %s -m tools.jib.core.claude_hook" % (REPO, sys.executable)
    hooks = {"PreToolUse": [{"matcher": "mcp__Get_GetNote_MCP__.*|Bash", "hooks": [{"type": "command", "command": cmd}]}]} \
        if register_hook else {}
    json.dump({"hooks": hooks}, open(sp, "w"))
    ap = os.path.join(d, "approval.json")
    if approve:
        S.write_approval_template(ap, cp, sp, approved_by="Jason（虚构测试）")
    return cp, sp, ap, lp


class DeploymentStages(unittest.TestCase):
    def S(self):
        from tools.jib.core import security_status as S
        return S

    def test_four_stages_reported_separately(self):
        cp, sp, ap, _ = deploy_fixture()
        r = self.S().check(cp, sp, approval_path=ap)
        self.assertEqual(set(r["stages"]), {"config", "hook_runtime", "gateway", "approval"})
        for k, st in r["stages"].items():
            self.assertTrue(st["ok"], (k, st))
        self.assertTrue(r["enabled"], r["blockers"])
        out = self.S().render(r)
        for label in ("配置检查", "Hook 实际运行验证", "正式检索网关验证", "Jason 部署授权"):
            self.assertIn(label, out)

    def test_config_present_but_hook_never_runs(self):
        # Hook 已登记，但命令跑不起来（模块不存在）：配置齐全也不得宣称已安全部署
        cp, sp, ap, _ = deploy_fixture(hook_cmd="%s -m tools.jib.core.claude_hook_missing  # tools.jib.core.claude_hook"
                                       % sys.executable)
        r = self.S().check(cp, sp, approval_path=ap)
        self.assertTrue(r["stages"]["config"]["ok"])
        self.assertFalse(r["stages"]["hook_runtime"]["ok"])
        self.assertFalse(r["enabled"])
        self.assertIn("不得宣称已安全部署", self.S().render(r))

    def test_hook_that_allows_everything_fails(self):
        cp, sp, ap, _ = deploy_fixture(hook_cmd="true  # tools.jib.core.claude_hook")
        r = self.S().check(cp, sp, approval_path=ap)
        self.assertFalse(r["stages"]["hook_runtime"]["ok"])

    def test_hook_that_blocks_everything_fails(self):
        cp, sp, ap, _ = deploy_fixture(hook_cmd="exit 2  # tools.jib.core.claude_hook")
        r = self.S().check(cp, sp, approval_path=ap)
        self.assertFalse(r["stages"]["hook_runtime"]["ok"])

    def test_hook_not_registered(self):
        cp, sp, ap, _ = deploy_fixture(register_hook=False)
        r = self.S().check(cp, sp, approval_path=ap)
        self.assertFalse(r["stages"]["hook_runtime"]["ok"])
        self.assertFalse(r["enabled"])

    def test_gateway_stage_needs_usable_ledger_entry(self):
        cp, sp, ap, _ = deploy_fixture(ledger_entries=[{"note_id": "N1", "status": "candidate", "version": "v1"}])
        r = self.S().check(cp, sp, approval_path=ap)
        self.assertFalse(r["stages"]["gateway"]["ok"])

    def test_no_approval_or_stale_approval(self):
        cp, sp, ap, lp = deploy_fixture(approve=False)
        r = self.S().check(cp, sp, approval_path=ap)
        self.assertFalse(r["stages"]["approval"]["ok"])
        self.assertFalse(r["enabled"])
        cp, sp, ap, lp = deploy_fixture()
        cfg = json.load(open(cp))
        cfg["learning_safe_mode"] = True
        cfg["audit_salt"] = "changed-after-approval"
        json.dump(cfg, open(cp, "w"))
        r = self.S().check(cp, sp, approval_path=ap)
        self.assertFalse(r["stages"]["approval"]["ok"])  # 授权后配置被改动：授权失效

    def test_config_stage_failure_skips_nothing_silently(self):
        from tools.jib.core import security_status as S
        r = S.check("/nonexistent.json", "/nonexistent-settings.json", approval_path="/nonexistent-approval.json")
        self.assertFalse(r["enabled"])
        self.assertFalse(any(st["ok"] for st in r["stages"].values()))


if __name__ == "__main__":
    unittest.main()
