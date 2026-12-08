"""Claude Code PreToolUse hook tests."""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

from _core_fixtures import FORMAL, FORMAL2, GATEWAY_CFG_PATH, QUAR, TEST, TOKEN, raw_config
from _helpers import ROOT
from tools.jib.core import claude_hook as hook

SKB = "mcp__Get_GetNote_MCP__search_knowledge_base"


def run(payload, cfg=GATEWAY_CFG_PATH, env=None, raw=None):
    err = io.StringIO()
    code = hook.main(io.StringIO(raw if raw is not None else json.dumps(payload)), err, cfg, env or {})
    return code, err.getvalue()


class TestHook(unittest.TestCase):
    def test_tool_name_parsing(self):
        self.assertEqual(hook.getnote_tool("mcp__Get_GetNote_MCP__list_notes"), "list_notes")
        self.assertEqual(hook.getnote_tool("mcp__getnote__get_sprout"), "get_sprout")
        self.assertIsNone(hook.getnote_tool("mcp__Gmail__search_threads"))
        self.assertIsNone(hook.getnote_tool("Read"))

    def test_account_level_blocked_even_without_config(self):
        for t in ("search_account_content", "list_notes", "list_sprouts", "get_sprout"):
            code, err = run({"tool_name": "mcp__Get_GetNote_MCP__" + t, "tool_input": {}}, cfg="/nonexistent.json")
            self.assertEqual(code, 2)
            self.assertIn("账号级", err)

    def test_whitelisted_topics_allowed(self):
        # SECURITY-001：白名单不能单独放行检索结果；正式模式直接检索拦截，只有验证模式可以直接调用
        self.assertEqual(run({"tool_name": SKB, "tool_input": {"topic_id": FORMAL}})[0], 2)
        v = {hook.TOKEN_ENV: TOKEN}
        self.assertEqual(run({"tool_name": SKB, "tool_input": {"topic_id": [FORMAL, FORMAL2]}}, env=v)[0], 0)
        lkn = "mcp__Get_GetNote_MCP__list_knowledge_base_notes"
        self.assertEqual(run({"tool_name": lkn, "tool_input": {"topic_id": FORMAL}})[0], 2)
        self.assertEqual(run({"tool_name": lkn, "tool_input": {"topic_id": TEST}})[0], 2)

    def test_missing_or_bad_topic(self):
        for ti in ({}, {"topic_id": ""}, {"topic_id": 5}, {"topic_id": []}, {"topic_id": [FORMAL, ""]}):
            self.assertEqual(run({"tool_name": SKB, "tool_input": ti})[0], 2, ti)
        self.assertEqual(run({"tool_name": SKB, "tool_input": "not-a-dict"})[0], 2)

    def test_validation_token_env(self):
        p = {"tool_name": SKB, "tool_input": {"topic_id": QUAR}}
        self.assertEqual(run(p, env={hook.TOKEN_ENV: "wrong"})[0], 2)
        self.assertEqual(run(p, env={hook.TOKEN_ENV: TOKEN})[0], 0)
        p2 = {"tool_name": SKB, "tool_input": {"topic_id": "KB_UNKNOWN_FAKE"}}
        self.assertEqual(run(p2, env={hook.TOKEN_ENV: TOKEN})[0], 2)
        # account-level stays blocked even with the token
        p3 = {"tool_name": "mcp__Get_GetNote_MCP__search_account_content", "tool_input": {}}
        self.assertEqual(run(p3, env={hook.TOKEN_ENV: TOKEN})[0], 2)

    def test_fail_closed(self):
        self.assertEqual(run(None, raw="{not json")[0], 2)
        self.assertEqual(run(None, raw="[1,2]")[0], 2)
        self.assertEqual(run({"tool_name": SKB, "tool_input": {"topic_id": FORMAL}}, cfg="/nonexistent.json")[0], 2)
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump(raw_config(quarantine=[FORMAL]), fh)  # invalid: overlap
        try:
            self.assertEqual(run({"tool_name": SKB, "tool_input": {"topic_id": FORMAL}}, cfg=fh.name)[0], 2)
        finally:
            os.unlink(fh.name)

    def test_other_tools_pass(self):
        self.assertEqual(run({"tool_name": "Read", "tool_input": {"file_path": "/x"}})[0], 0)
        self.assertEqual(run({"tool_name": "mcp__Get_GetNote_MCP__get_quota", "tool_input": {}})[0], 0)

    def test_extra_blocked_tools(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump(raw_config(hook_extra_blocked_tools=["get_note", "batch_get_notes"]), fh)
        try:
            code, _ = run({"tool_name": "mcp__Get_GetNote_MCP__get_note", "tool_input": {"note_id": "N1"}}, cfg=fh.name)
            self.assertEqual(code, 2)
        finally:
            os.unlink(fh.name)

    def test_bash_account_recall_endpoint(self):
        bad = "curl -s https://example.invalid/open/api/v1/resource/recall -d '{}'"
        # SECURITY-001：按库召回接口同样绕过网关的逐条过滤，也要拦截
        kb = "curl -s https://example.invalid/open/api/v1/resource/recall/knowledge -d '{}'"
        self.assertEqual(run({"tool_name": "Bash", "tool_input": {"command": bad}})[0], 2)
        self.assertEqual(run({"tool_name": "Bash", "tool_input": {"command": kb}})[0], 2)
        self.assertEqual(run({"tool_name": "Bash", "tool_input": {"command": "ls"}})[0], 0)

    def test_subprocess_entrypoint(self):
        env = dict(os.environ, JIB_GATEWAY_CONFIG=GATEWAY_CFG_PATH, PYTHONPATH=ROOT)
        env.pop(hook.TOKEN_ENV, None)
        for payload, want in (({"tool_name": "mcp__Get_GetNote_MCP__search_account_content",
                                "tool_input": {"query": "x"}}, 2),
                              ({"tool_name": SKB, "tool_input": {"topic_id": TEST}}, 2),
                              # SECURITY-001：正式模式下直接检索也拦截（必须经网关逐条过滤）
                              ({"tool_name": SKB, "tool_input": {"topic_id": FORMAL}}, 2),
                              ({"tool_name": "mcp__Get_GetNote_MCP__get_quota", "tool_input": {}}, 0)):
            p = subprocess.run([sys.executable, "-m", "tools.jib.core.claude_hook"], input=json.dumps(payload),
                               capture_output=True, text=True, env=env, cwd=ROOT, timeout=30)
            self.assertEqual(p.returncode, want, p.stderr)
            if want == 2:
                self.assertIn("JIB hook", p.stderr)


if __name__ == "__main__":
    unittest.main()
