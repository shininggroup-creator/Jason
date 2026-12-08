# JIB-CORE-002 隔离测试报告：检索网关与 Claude Code hook

编写：dev（Claude 子任务）｜ 日期：2026-12-08 ｜ 状态：待审
范围：`tools/jib/core/gateway.py`、`tools/jib/core/claude_hook.py`。全部用虚构知识库 ID（`KB_FORMAL_FAKE`、`KB_FORMAL_FAKE_2`、`KB_QUARANTINE_FAKE`、`KB_TEST_FAKE`）和"故意泄漏"的假后端测试，没有接触真实账号、真实知识库或测试库。

## 一、结论

- **代码路径内的隔离成立**：经网关的检索，在所有测试场景下都没有让隔离库、测试库、来源不明的条目进入正式上下文；验证模式的结果不会通过缓存流入正式模式。
- **MCP 路径只能靠 hook**：Claude 直接调用 MCP 工具时不经过 Python 网关。hook 能拦住账号级工具和非白名单 `topic_id`，但拦不住"按笔记 ID 读取"（无法在 hook 里判断笔记归属），默认也不拦 `get_note`。
- **这仍然是流程隔离，不是权限隔离**：同一个得到大脑账号下，任何不走网关也不装 hook 的客户端（CLI、REST、其他 AI 的 MCP）都能读到测试库。见 `open-issues.md`。

## 二、测试方法

假后端 `FakeBackend`（`tests/jib/_core_fixtures.py`）不论请求哪个库，都原样返回预设的条目，包括测试库和隔离库条目、topics 为空或缺失的条目、ID 不符的条目。它还实现了 `search_account_content`、`list_notes`，并记录所有调用，用来证明网关从未调用这些方法。

## 三、网关测试结果

| 场景 | 预期 | 结果 | 用例 |
|---|---|---|---|
| 正式检索，后端混入隔离库候选卡 | 候选卡进 rejected（`source_isolated`） | 通过 | `test_quarantine_candidate_never_recalled` |
| 正式检索，后端只返回测试库条目，或同时标了正式库和测试库 | 全部拒绝 | 通过 | `test_test_answers_never_recalled` |
| topic_id 为 None / "" / 空白 / [] / [""] / 数字 | 调用前拒绝，后端零调用 | 通过 | `test_missing_topic_id_denied` |
| 请求 topic_id 为隔离库或测试库 | `topic_isolated` 拒绝 | 通过 | `test_get_note_checks_ownership` 等 |
| 跨库：白名单 + 隔离库 / 测试库 / 未知库 | 整体拒绝，后端零调用 | 通过 | `test_cross_library_one_bad_topic_denies_all` |
| 跨库：两个都在白名单 | 允许，结果去重 | 通过 | 同上 |
| 条目 topics 为空、缺失、不是列表、含非字符串、含白名单外的库、不含所请求的库；条目无 note_id；条目不是对象 | 全部拒绝并写明原因 | 通过 | `test_abnormal_sources_rejected`、`test_topic_whitespace_and_non_string_members` |
| 按 ID 读测试库笔记（声称属于正式库） | `source_isolated` | 通过 | `test_get_note_checks_ownership` |
| 按 ID 读取，后端返回的是另一条笔记 | `note_id_mismatch` | 通过 | `test_get_note_id_substitution` |
| 账号级工具（6 个名字 + 带 MCP 前缀的写法），包括验证模式 | `account_level_forbidden`，后端零调用 | 通过 | `test_account_level_tools_denied`、`test_account_level_denied_in_validation_too` |
| 未列入的工具（如 delete_note） | `tool_not_allowed` | 通过 | 同上 |
| 公开属性中能否拿到原始 backend | 不能 | 通过 | `test_backend_not_exposed` |
| 验证模式无令牌、错令牌、`authorized=True` 但配置不允许、`authorized="yes"`、配置未设令牌 | `validation_not_authorized` | 通过 | `TestValidationMode` |
| 验证模式请求未知库；条目含未知库 | 拒绝 | 通过 | `test_unknown_topic_denied_and_items_checked` |
| 验证模式缓存后，正式模式用相同查询 | 正式模式请求隔离库被拒；正式模式结果不含隔离条目 | 通过 | `test_validation_cache_never_leaks_to_formal` |
| 人为向正式模式缓存注入隔离条目 | 缓存命中时复查，注入条目被拒绝 | 通过 | 同上 |
| 调用方修改返回结果 | 不影响缓存 | 通过 | `test_cached_results_are_copies` |
| 审核状态未知 / 候选 / 已下架（默认 reject） | 拒绝 | 通过 | `test_default_reject` |
| 条目自带"已部署"字段，但 registry 中没有 | 视为 unknown 拒绝（不信任条目自报状态） | 通过 | 同上 |
| flag 策略 | 低于下限的标记后放行；已下架仍拒绝 | 通过 | `test_flag_policy` |
| 审计日志 | 允许和拒绝都记录；日志中没有笔记 ID、查询词、知识库 ID、令牌 | 通过 | `test_jsonl_hashed_only` |
| 配置中白名单与隔离/测试库重叠 | 配置加载失败 | 通过 | `test_overlap_rejected` |

## 四、hook 测试结果

| 场景 | 预期 | 结果 |
|---|---|---|
| `search_account_content`、`list_notes`、`list_sprouts`、`get_sprout`（有无配置都一样） | exit 2，stderr 写原因 | 通过 |
| `search_knowledge_base` 的 topic_id 为隔离库、测试库、未知库、缺失、空、数字、列表中混有测试库 | exit 2 | 通过 |
| `search_knowledge_base` / `list_knowledge_base_notes` 的 topic_id 在白名单 | exit 0 | 通过 |
| 设置 `JIB_HOOK_VALIDATION_TOKEN` 为正确令牌 | 隔离库放行；未知库和账号级仍拦截 | 通过 |
| 输入不是 JSON、不是对象；配置缺失；配置无效 | GetNote 工具 exit 2（默认拒绝） | 通过 |
| `hook_extra_blocked_tools` 中的 `get_note` | exit 2 | 通过 |
| Bash 命令调用 `/open/api/v1/resource/recall` | exit 2；`/recall/knowledge` 放行 | 通过 |
| 非 GetNote 工具（Read、Gmail 等）、`get_quota` | exit 0 | 通过 |
| 以子进程运行 `python3 -m tools.jib.core.claude_hook`（真实入口） | 与函数调用结果一致 | 通过 |

## 五、已知缺口（不在代码能力范围内）

1. hook 无法校验 `get_note`、`batch_get_notes`、`read_note_section` 等按 ID 读取的工具的笔记归属。建议在只做正式检索的会话里，把它们加入 `hook_extra_blocked_tools`，需要读全文时改走网关（网关会校验归属）。
2. hook 只在装了它的 Claude Code 会话中生效。其他 AI、网页版、官方 CLI（`getnote` 命令）不受约束；Bash 规则只认 REST 路径，不认 CLI 子命令。
3. hook 的 Bash 规则是字符串匹配，可以被拼接、变量、编码等方式绕过；它只防误用，不防有意绕过。
4. 网关的 backend 存放在闭包中，Python 无法做到真正隐藏；同进程的代码有意去取仍然能取到。网关防的是误用和数据错误，不是恶意代码。
5. 后端返回的 `topics` 是否可信，取决于真实接口。如果真实接口不返回 topics，所有结果都会被拒绝（默认拒绝）；需要用真实返回格式验证后再写适配层。
