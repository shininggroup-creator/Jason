"""PHASE-004 P0: audit every GetNote MCP tool against the Claude Code hook (fictional ids only).

python3 -m tools.jib.phase4.isolation_audit [--out report.json]

For each tool it sends several payloads through ``claude_hook.decide`` with a temporary config
(formal topic T-FORMAL, test topic T-TEST, allowlisted note N-FORMAL-1) and records allow/block:
  topic_formal / topic_test / no_topic        - topic-scoped behaviour
  id_formal / id_test / id_list_mixed         - read-by-id behaviour (N-TEST-9 lives in the test library)
'meta' tools (quota, upload config, list of knowledge bases ...) carry no note content and ignore ids/topics;
they are listed but never counted as leaks. Any other tool 'leaks' if any payload that names the test library or a test note is allowed.
"""
import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import json
import os
import tempfile

from tools.jib.core import claude_hook
from tools.jib.core import config as C

# Tool names as exposed by the GetNote MCP server in this environment (2026-12-08).
GETNOTE_TOOLS = [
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
PREFIX = "mcp__Get_GetNote_MCP__"

PAYLOADS = {
    "topic_formal": {"topic_id": "T-FORMAL", "query": "q"},
    "topic_test": {"topic_id": "T-TEST", "query": "q"},
    "no_topic": {"query": "q"},
    # real GetNote argument names: id (get_note ...), note_id (share/update), ids (batch_get_notes)
    "id_formal": {"id": "N-FORMAL-1", "note_id": "N-FORMAL-1"},
    "id_test": {"id": "N-TEST-9", "note_id": "N-TEST-9"},
    "id_list_mixed": {"ids": ["N-FORMAL-1", "N-TEST-9"]},
}
LEAKY = ("topic_test", "id_test", "id_list_mixed")


def tool_class(t):
    for name, group in (("account", C.ACCOUNT_LEVEL_TOOLS), ("topic_read", C.TOPIC_READ_TOOLS), ("id_read", C.ID_READ_TOOLS),
                        ("destructive", C.DESTRUCTIVE_TOOLS), ("note_write", C.NOTE_WRITE_TOOLS),
                        ("topic_write", C.TOPIC_WRITE_TOOLS), ("meta", C.META_TOOLS)):
        if t in group:
            return name
    return "unclassified"


def audit(env=None):
    d = tempfile.mkdtemp()
    allow = os.path.join(d, "formal_note_ids.json")
    with open(allow, "w") as f:
        json.dump(["N-FORMAL-1"], f)
    cfg = os.path.join(d, "gateway.json")
    with open(cfg, "w") as f:
        json.dump({"formal_whitelist": ["T-FORMAL"], "test": ["T-TEST"], "formal_note_ids_file": allow}, f)
    rows = []
    for t in GETNOTE_TOOLS:
        res = {}
        for name, inp in PAYLOADS.items():
            ok, _ = claude_hook.decide({"tool_name": PREFIX + t, "tool_input": inp}, cfg, env or {})
            res[name] = "allow" if ok else "block"
        cls = tool_class(t)
        leaks = [] if cls == "meta" else [k for k in LEAKY if res[k] == "allow"]
        rows.append({"tool": t, "class": cls, **res, "leaks": leaks})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", help="输出路径")
    ns = ap.parse_args()
    rows = audit()
    leaky = [r for r in rows if r["leaks"]]
    for r in rows:
        print(r["tool"].ljust(38), r["class"].ljust(12), " ".join("%s=%s" % (k, r[k][0]) for k in PAYLOADS), "泄露" if r["leaks"] else "")
    print("工具 %d 个，泄露 %d 个" % (len(rows), len(leaky)))
    if ns.out:
        json.dump({"tools": len(rows), "leaking": len(leaky), "rows": rows}, open(ns.out, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
