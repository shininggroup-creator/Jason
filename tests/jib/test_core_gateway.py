"""Gateway details: config validation, validation mode, review floor, registry, audit log."""
import json
import os
import tempfile
import unittest
from unittest import mock

from _core_fixtures import (FORMAL, GATEWAY_CFG_PATH, QUAR, TEST, TOKEN, FakeBackend, config,
                            note, raw_config, registry_all, gw_of, ledger_registry)
from tools.jib.core import config as cfgmod
from tools.jib.core.config import ConfigError, GatewayConfig, load_config, normalize_review
from tools.jib.core.gateway import GatewayDenied, Registry, RetrievalGateway


class TestConfig(unittest.TestCase):
    def test_overlap_rejected(self):
        with self.assertRaises(ConfigError):
            GatewayConfig(raw_config(quarantine=[FORMAL]))
        with self.assertRaises(ConfigError):
            GatewayConfig(raw_config(test=[FORMAL]))

    def test_invalid_values(self):
        for over in ({"formal_whitelist": []}, {"formal_whitelist": "KB"}, {"formal_whitelist": [""]},
                     {"below_floor_policy": "allow"}, {"review_floor": "whatever"},
                     {"review_floor": "withdrawn"}, {"validation_token_sha256": "short"}):
            with self.assertRaises(ConfigError, msg=over):
                GatewayConfig(raw_config(**over))
        with self.assertRaises(ConfigError):
            GatewayConfig(["not", "a", "dict"])

    def test_load_from_env_and_missing(self):
        with mock.patch.dict(os.environ, {cfgmod.ENV_VAR: GATEWAY_CFG_PATH}):
            self.assertIn(FORMAL, load_config().formal_whitelist)
        with self.assertRaises(ConfigError):
            load_config("/nonexistent/jib/gateway.json")
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            fh.write("{broken")
        try:
            with self.assertRaises(ConfigError):
                load_config(fh.name)
        finally:
            os.unlink(fh.name)

    def test_example_config_is_placeholder_only(self):
        root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        with open(os.path.join(root, "config", "gateway.example.json"), encoding="utf-8") as fh:
            raw = json.load(fh)
        GatewayConfig(raw)  # must be valid
        for k in ("formal_whitelist", "quarantine", "test"):
            for v in raw[k]:
                self.assertTrue(v.startswith("KB_") and v.endswith("_FAKE"), v)

    def test_normalize_review(self):
        self.assertEqual(normalize_review("Claude 已审"), "same_source_reviewed")
        self.assertEqual(normalize_review("已二审（DeepSeek 2026-12-01）"), "second_reviewed")
        self.assertEqual(normalize_review("候选"), "candidate")
        self.assertEqual(normalize_review("已下架"), "withdrawn")
        self.assertEqual(normalize_review(None), "unknown")
        self.assertEqual(normalize_review("随便写的"), "unknown")


class TestValidationMode(unittest.TestCase):
    def setUp(self):
        self.be = FakeBackend(per_topic={QUAR: [note("NQ", [QUAR])], TEST: [note("NT", [TEST])],
                                         FORMAL: [note("N1", [FORMAL])]})

    def test_requires_token(self):
        g = RetrievalGateway(config(), self.be, registry_all(ids=("NQ",)), mode="validation")
        for kw in ({}, {"token": "wrong"}, {"token": ""}, {"authorized": True}):
            with self.assertRaises(GatewayDenied) as cm:
                g.search("q", QUAR, mode="validation", **kw)
            self.assertEqual(cm.exception.reason, "validation_not_authorized")
        self.assertEqual(len(g.search("q", QUAR, mode="validation", token=TOKEN).accepted), 1)
        self.assertEqual(len(g.search("q", TEST, mode="validation", token=TOKEN).accepted), 1)

    def test_authorized_flag_only_when_configured(self):
        g = RetrievalGateway(config(allow_authorized_flag=True), self.be, mode="validation")
        self.assertEqual(len(g.search("q", QUAR, mode="validation", authorized=True).accepted), 1)
        with self.assertRaises(GatewayDenied):
            g.search("q", QUAR, mode="validation", authorized="yes")  # must be exactly True

    def test_no_token_configured_means_no_validation(self):
        g = RetrievalGateway(config(validation_token_sha256=None), self.be, mode="validation")
        with self.assertRaises(GatewayDenied):
            g.search("q", QUAR, mode="validation", token=TOKEN)

    def test_unknown_topic_denied_and_items_checked(self):
        g = RetrievalGateway(config(), self.be, mode="validation")
        with self.assertRaises(GatewayDenied) as cm:
            g.search("q", "KB_UNKNOWN_FAKE", mode="validation", token=TOKEN)
        self.assertEqual(cm.exception.reason, "topic_unknown")
        be = FakeBackend([note("NX", [QUAR, "KB_UNKNOWN_FAKE"]), note("NY", [])])
        res = RetrievalGateway(config(), be, mode="validation").search("q", QUAR, mode="validation", token=TOKEN)
        self.assertEqual(sorted(r["reason"] for r in res.rejected), ["source_empty", "source_mixed_unknown"])

    def test_account_level_denied_in_validation_too(self):
        g = RetrievalGateway(config(), self.be)
        with self.assertRaises(GatewayDenied):
            g.call_tool("search_account_content", {"query": "x"}, mode="validation", token=TOKEN)

    def test_invalid_mode(self):
        with self.assertRaises(ValueError):
            RetrievalGateway(config(), self.be, mode="admin")
        with self.assertRaises(GatewayDenied):
            RetrievalGateway(config(), self.be).search("q", FORMAL, mode="admin")


class TestReviewFloor(unittest.TestCase):
    def items(self):
        return [note("N-OK", [FORMAL]), note("N-LOW", [FORMAL]), note("N-UNK", [FORMAL]),
                note("N-WD", [FORMAL]), dict(note("N-SELF", [FORMAL]), review_status="已部署")]

    def reg(self):
        return ledger_registry({"N-OK": "已二审", "N-LOW": "候选", "N-WD": "已下架"})

    def test_default_reject(self):
        res = gw_of(FakeBackend(self.items()), self.reg()).search("q", FORMAL)
        self.assertEqual([i["note_id"] for i in res.accepted], ["N-OK"])
        reasons = sorted(r["reason"] for r in res.rejected)
        # SECURITY-002: notes absent from the trusted ledger (incl. self-declared 已部署) are review_unrecorded
        self.assertEqual(reasons, ["review_below_floor:candidate", "review_unrecorded",
                                   "review_unrecorded", "review_withdrawn"])

    def test_flag_policy(self):
        g = gw_of(FakeBackend(self.items()), self.reg(), below_floor_policy="flag")
        res = g.search("q", FORMAL)
        # flag only relaxes recorded-but-low items; unrecorded ones are still rejected in formal mode
        self.assertEqual(sorted(i["note_id"] for i in res.accepted), ["N-LOW", "N-OK"])
        self.assertEqual(len(res.flagged), 1)
        self.assertEqual(sorted(r["reason"] for r in res.rejected),
                         ["review_unrecorded", "review_unrecorded", "review_withdrawn"])
        low = next(i for i in res.accepted if i["note_id"] == "N-LOW")
        self.assertEqual(low["_flags"], ["review_below_floor:candidate"])

    def test_lower_floor(self):
        g = gw_of(FakeBackend(self.items()), self.reg(), review_floor="候选")
        self.assertEqual(sorted(i["note_id"] for i in g.search("q", FORMAL).accepted), ["N-LOW", "N-OK"])

    def test_registry_from_index_and_skill_lookup(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "skill_index.json")
            with open(p, "w", encoding="utf-8") as fh:
                json.dump({"cards": [
                    {"note_id": "N-A", "skill_id": "SK-201", "review_status": "已二审"},
                    {"note_id": "N-B", "skill_id": "SK-201", "review_status": "候选"},
                    {"note_id": "unknown", "skill_id": "SK-JHS-003", "review_status": "已二审"}]}, fh)
            reg = Registry.from_index(p)
        self.assertEqual(reg.status({"note_id": "N-A"}), "second_reviewed")
        # duplicated skill id -> lowest status wins (fail-closed)
        self.assertEqual(reg.status({"note_id": "N-Z", "title": "SK-201｜x｜y"}), "candidate")
        self.assertEqual(reg.status({"note_id": "N-Z", "title": "SK-JHS-003｜x｜y"}), "second_reviewed")
        self.assertEqual(reg.status({"note_id": "N-Z", "title": "无编号"}), "unknown")


class TestAuditLog(unittest.TestCase):
    def test_jsonl_hashed_only(self):
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "sub", "audit.jsonl")
            be = FakeBackend([note("N-SECRET-1", [FORMAL]), note("N-SECRET-2", [TEST])])
            g = gw_of(be, registry_all(ids=("N-SECRET-1",)), audit_log=log)
            g.search("机密查询词", FORMAL)
            with self.assertRaises(GatewayDenied):
                g.search("机密查询词", TEST)
            gv = RetrievalGateway(config(audit_log=log), be, mode="validation")
            with self.assertRaises(GatewayDenied):
                gv.search("机密查询词", QUAR, mode="validation", token="bad")
            with open(log, encoding="utf-8") as fh:
                text = fh.read()
            # SECURITY-002: validation runs write their own audit file
            vlog = os.path.join(d, "sub", "audit.validation.jsonl")
            with open(vlog, encoding="utf-8") as fh:
                vtext = fh.read()
        lines = [json.loads(l) for l in text.splitlines()]
        self.assertEqual([(l["mode"], l["outcome"]) for l in lines],
                         [("formal", "allowed"), ("formal", "denied")])
        vlines = [json.loads(l) for l in vtext.splitlines()]
        self.assertEqual([(l["mode"], l["outcome"]) for l in vlines], [("validation", "denied")])
        text += vtext
        self.assertEqual(lines[1]["reason"], "topic_isolated")
        for secret in ("N-SECRET", "机密查询词", FORMAL, TEST, QUAR, TOKEN):
            self.assertNotIn(secret, text)
        self.assertEqual(len(lines[0]["accepted"]), 1)
        self.assertEqual(lines[0]["rejected"][0]["reason"], "source_isolated")


if __name__ == "__main__":
    unittest.main()
