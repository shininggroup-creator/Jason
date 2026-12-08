"""JIB-CORE-002: knowledge governance and retrieval-safety engine.

Modules (pure Python 3 standard library, no network, no paid API):
  config         gateway config loading (``JIB_GATEWAY_CONFIG`` / ``~/.jib/gateway.json``)
  gateway        RetrievalGateway: formal / validation retrieval with ownership checks
  claude_hook    Claude Code PreToolUse hook blocking account-level GetNote tools
  importer       offline import of exported notes into a read-only raw store
  card_schema    unified skill-card schema (old / new format) and guarded promote()
  unified_index  skill_index / audit / duplicate / missing-id / source-quality reports
  bench_engine   locked, isolated, blind benchmark runner with injectable answerer/grader

Nothing here deletes data. Real knowledge-base ids live only in the local config file.
"""

__version__ = "0.1.0"
