"""CORE-002 security acceptance tests (the ten required items + boundary cases)."""
import io
import json
import os
import shutil
import stat
import tempfile
import unittest

from _core_fixtures import (EXPORT, FORMAL, FORMAL2, GATEWAY_CFG_PATH, QUAR, TEST, TOKEN,
                            FakeBackend, config, gw_of, note, registry_all)
from cards_fixture import V1_GOOD, V1_TITLE, V2_GOOD
from tools.jib.core import claude_hook, importer
from tools.jib.core.card_schema import PromotionError, parse_card, promote
from tools.jib.core.config import sha256_file
from tools.jib.core.gateway import GatewayDenied, RetrievalGateway


def gw(backend, ids=("N1", "N2", "N3", "NQ", "NT"), **cfg):
    return gw_of(backend, registry_all(ids=ids), **cfg)


def tree_hashes(root):
    out = {}
    for d, _, files in os.walk(root):
        for f in files:
            p = os.path.join(d, f)
            out[os.path.relpath(p, root)] = sha256_file(p)
    return out


class TestFormalRetrievalIsolation(unittest.TestCase):
    def test_quarantine_candidate_never_recalled(self):
        be = FakeBackend([note("N1", [FORMAL]), note("NQ", [QUAR], "SK-999｜候选卡｜Candidate")])
        res = gw(be).search("成本", FORMAL)
        self.assertEqual([i["note_id"] for i in res.accepted], ["N1"])
        self.assertIn("source_isolated", [r["reason"] for r in res.rejected])

    def test_test_answers_never_recalled(self):
        be = FakeBackend([note("NT", [TEST], content="虚构测试答案"), note("NT2", [FORMAL, TEST])])
        res = gw(be).search("任何问题", FORMAL)
        self.assertEqual(res.accepted, [])
        self.assertEqual([r["reason"] for r in res.rejected], ["source_isolated", "source_isolated"])

    def test_missing_topic_id_denied(self):
        be = FakeBackend([note("N1", [FORMAL])])
        for bad in (None, "", "  ", [], [""], 123):
            with self.assertRaises(GatewayDenied) as cm:
                gw(be).search("q", bad)
            self.assertEqual(cm.exception.reason, "topic_id_missing")
        self.assertEqual(be.calls, [])

    def test_abnormal_sources_rejected(self):
        cases = {
            "source_empty": note("N1", []),
            "source_missing": note("N2", ...),
            "source_mixed_unknown": note("N3", [FORMAL, "KB_UNKNOWN_FAKE"]),
            "source_unparseable": note("N4", "KB_FORMAL_FAKE"),
            "note_id_missing": {"title": "t", "topics": [FORMAL]},
            "source_mismatch": note("N5", [FORMAL2]),
            "item_unparseable": "not-a-dict",
        }
        be = FakeBackend(list(cases.values()))
        res = gw(be, ids=("N1", "N2", "N3", "N4", "N5")).search("q", FORMAL)
        self.assertEqual(res.accepted, [])
        self.assertEqual(sorted(r["reason"] for r in res.rejected), sorted(cases))
        for r in res.rejected:  # rejected entries only carry hashed ids
            self.assertRegex(r["note_hash"], r"^[0-9a-f]{16}$")

    def test_topic_whitespace_and_non_string_members(self):
        be = FakeBackend([note("N1", [FORMAL, None])])
        res = gw(be).search("q", FORMAL)
        self.assertEqual(res.rejected[0]["reason"], "source_unparseable")


class TestBypassPaths(unittest.TestCase):
    def test_get_note_checks_ownership(self):
        be = FakeBackend(notes={"NT": note("NT", [TEST]), "N1": note("N1", [FORMAL])})
        g = gw(be)
        self.assertEqual(g.get_note("NT", FORMAL).accepted, [])
        self.assertEqual(g.get_note("NT", FORMAL).rejected[0]["reason"], "source_isolated")
        self.assertEqual(g.get_note("N1", FORMAL).accepted[0]["note_id"], "N1")
        with self.assertRaises(GatewayDenied):
            g.get_note("NT", TEST)          # claimed topic must be whitelisted
        with self.assertRaises(GatewayDenied):
            g.get_note("N1")                # no topic -> denied
        with self.assertRaises(GatewayDenied):
            g.get_note("", FORMAL)

    def test_get_note_id_substitution(self):
        be = FakeBackend(notes={"N1": note("N-OTHER", [FORMAL])})
        res = gw(be).get_note("N1", FORMAL)
        self.assertEqual(res.rejected[0]["reason"], "note_id_mismatch")

    def test_cross_library_one_bad_topic_denies_all(self):
        be = FakeBackend([note("N1", [FORMAL])])
        for topics in ([FORMAL, QUAR], [FORMAL, TEST], [FORMAL, "KB_UNKNOWN_FAKE"]):
            with self.assertRaises(GatewayDenied):
                gw(be).search("q", topics)
        self.assertEqual(be.calls, [])
        ok = gw(be).search("q", [FORMAL, FORMAL2])
        self.assertEqual(len(ok.accepted), 1)  # deduplicated across the two topics

    def test_account_level_tools_denied(self):
        be = FakeBackend()
        g = gw(be)
        for tool in ("search_account_content", "list_notes", "list_sprouts", "get_sprout",
                     "user_notes", "sprouts", "mcp__Get_GetNote_MCP__search_account_content"):
            with self.assertRaises(GatewayDenied) as cm:
                g.call_tool(tool, {"query": "x", "topic_id": FORMAL})
            self.assertEqual(cm.exception.reason, "account_level_forbidden")
        with self.assertRaises(GatewayDenied):
            g.search_account_content("x")
        with self.assertRaises(GatewayDenied) as cm:
            g.call_tool("delete_note", {"note_id": "N1"})
        self.assertEqual(cm.exception.reason, "tool_not_allowed")
        self.assertEqual(be.calls, [])

    def test_backend_not_exposed(self):
        be = FakeBackend()
        g = gw(be)
        for name in dir(g):
            if not name.startswith("_"):
                self.assertIsNot(getattr(g, name), be, name)
        self.assertFalse(hasattr(g, "backend"))
        with self.assertRaises(GatewayDenied):
            g._call("search_account_content")  # even the private caller refuses

    def test_validation_cache_never_leaks_to_formal(self):
        be = FakeBackend(per_topic={QUAR: [note("NQ", [QUAR])], FORMAL: [note("N1", [FORMAL])]})
        shared = {}
        reg = registry_all(ids=("N1", "NQ"))
        g = gw_of(be, reg, cache=shared)
        gv = gw_of(be, reg, mode="validation", cache=shared)  # even a shared cache dict stays keyed by mode
        v = gv.search("q", QUAR, mode="validation", token=TOKEN)
        self.assertEqual([i["note_id"] for i in v.accepted], ["NQ"])
        with self.assertRaises(GatewayDenied) as cm:  # SECURITY-002: one instance never switches mode
            g.search("q", QUAR, mode="validation", token=TOKEN)
        self.assertEqual(cm.exception.reason, "mode_switch_forbidden")
        with self.assertRaises(GatewayDenied):
            g.search("q", QUAR, mode="formal")
        f = g.search("q", FORMAL, mode="formal")
        self.assertEqual([i["note_id"] for i in f.accepted], ["N1"])
        self.assertTrue(all(k[1] in ("formal", "validation") for k in shared))
        # poison the formal cache entry with an isolated item: the re-check must drop it
        fkey = next(k for k in shared if k[1] == "formal")
        shared[fkey].accepted.append(note("NQ", [QUAR]))
        again = g.search("q", FORMAL, mode="formal")
        self.assertTrue(again.from_cache)
        self.assertEqual([i["note_id"] for i in again.accepted], ["N1"])
        self.assertIn("source_isolated", [r["reason"] for r in again.rejected])

    def test_cached_results_are_copies(self):
        be = FakeBackend([note("N1", [FORMAL])])
        g = gw(be)
        r1 = g.search("q", FORMAL)
        r1.accepted[0]["topics"].append(TEST)
        r2 = g.search("q", FORMAL)
        self.assertEqual(r2.accepted[0]["topics"], [FORMAL])


class TestPromotionAndParsing(unittest.TestCase):
    def test_unverified_skill_cannot_auto_promote(self):
        card = parse_card(V2_GOOD)
        self.assertEqual(card["review_status"], "Claude 已审")
        self.assertEqual(card["test_status"], "unknown")
        for ev in (None, {}, {"reviewer": "DeepSeek"}, {"date": "2026-12-01"},
                   {"reviewer": "Claude", "date": "2026-12-01"},
                   {"reviewer": "DeepSeek", "date": "2026-12-01", "same_source": True},
                   {"reviewer": "DeepSeek", "date": "not-a-date"},
                   {"reviewer": "DeepSeek", "date": "2999-01-01"}):
            with self.assertRaises(PromotionError):
                promote(card, "review_status", "second_reviewed", ev)
        with self.assertRaises(PromotionError):
            promote(card, "test_status", "capability_passed", None)
        self.assertEqual(card["review_status"], "Claude 已审")  # untouched

    def test_old_and_new_formats_parse(self):
        new = parse_card(V2_GOOD)
        old = parse_card(V1_GOOD, V1_TITLE)
        self.assertEqual((new["format"], new["skill_id"], new["evidence_grade"]), ("new", "SK-201", "B"))
        self.assertEqual((old["format"], old["skill_id"], old["evidence_grade"]), ("old", "SK-090", "unknown"))


class TestImportSafety(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.src = os.path.join(self.tmp, "export")
        shutil.copytree(EXPORT, self.src)
        self.store = os.path.join(self.tmp, "store")

    def tearDown(self):
        for d, _, files in os.walk(self.tmp):
            for f in files:
                os.chmod(os.path.join(d, f), 0o644)
        shutil.rmtree(self.tmp)

    def test_reimport_no_duplicate_cards(self):
        from tools.jib.core.unified_index import build_from_store
        importer.import_dir(self.src, self.store)
        first = build_from_store(self.store)
        rep2 = importer.import_dir(self.src, self.store)
        self.assertEqual(rep2["stats"]["records_added"], 0)
        self.assertEqual(rep2["stats"]["files_skipped_same_sha"], rep2["stats"]["files_seen"])
        second = build_from_store(self.store)
        self.assertEqual(first["stats"]["cards_total"], second["stats"]["cards_total"])
        self.assertEqual(len(importer.load_records(self.store, current_only=False)), 10)

    def test_raw_data_unchanged_and_readonly(self):
        before = tree_hashes(self.src)
        importer.import_dir(self.src, self.store)
        self.assertEqual(before, tree_hashes(self.src))
        raw = os.path.join(self.store, "raw")
        n = 0
        for d, _, files in os.walk(raw):
            for f in files:
                p = os.path.join(d, f)
                n += 1
                self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o444)
                self.assertEqual(os.path.basename(d), sha256_file(p))  # content-addressed
        self.assertEqual(n, len(before))


class TestHookSecurity(unittest.TestCase):
    def run_hook(self, payload, env=None):
        err = io.StringIO()
        code = claude_hook.main(io.StringIO(json.dumps(payload)), err, GATEWAY_CFG_PATH, env or {})
        return code, err.getvalue()

    def test_hook_blocks_account_level(self):
        for t in ("search_account_content", "list_notes", "list_sprouts"):
            code, err = self.run_hook({"tool_name": "mcp__Get_GetNote_MCP__" + t, "tool_input": {"query": "x"}})
            self.assertEqual(code, 2, t)
            self.assertIn(t, err)

    def test_hook_blocks_non_whitelisted_topic(self):
        name = "mcp__Get_GetNote_MCP__search_knowledge_base"
        for topic in (QUAR, TEST, "KB_UNKNOWN_FAKE", None, [FORMAL, TEST]):
            code, _ = self.run_hook({"tool_name": name, "tool_input": {"topic_id": topic, "query": "q"}})
            self.assertEqual(code, 2, topic)
        # SECURITY-001：正式库也不能直接检索，必须经网关逐条过滤
        code, _ = self.run_hook({"tool_name": name, "tool_input": {"topic_id": FORMAL, "query": "q"}})
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()


class TestDictShapedTopics(unittest.TestCase):
    """Real GetNote payloads carry topics as [{"id","name"}]; ownership checks must still hold."""

    def test_dict_topics_formal_allowed_and_isolated_rejected(self):
        from _core_fixtures import FakeBackend, note
        be = FakeBackend(search_results=[
            note("N1", [{"id": FORMAL, "name": "虚构正式库"}]),
            note("NQ", [{"id": QUAR, "name": "虚构隔离库"}]),
            note("NT", [{"id": FORMAL, "name": "x"}, {"id": TEST, "name": "y"}]),
            note("N2", [{"name": "缺少id"}]),
        ])
        res = gw(be).search("q", topic_id=FORMAL, mode="formal")
        ids = [i["note_id"] for i in res.accepted]
        self.assertEqual(ids, ["N1"])
        reasons = sorted(r["reason"] for r in res.rejected)
        self.assertIn("source_isolated", reasons)
        self.assertIn("source_unparseable", reasons)
