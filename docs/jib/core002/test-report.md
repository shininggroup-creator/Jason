# JIB-CORE-002 测试报告

编写：dev（Claude 子任务）｜ 日期：2026-12-08 ｜ 环境：Python 3.13.18，Linux，只用标准库
测试数据全部虚构（`tests/jib/fixtures/core002/`，知识库 ID 为 `KB_*_FAKE`，笔记 ID 为 `N-FAKE-*`）。没有调用任何网络接口、付费 API、得到大脑接口或 MCP 工具。

## 一、实际运行的命令和结果

```bash
cd /home/user/Jason && python3 -m unittest discover -s tests/jib
```
```
Ran 224 tests in 0.41s
OK
```

```bash
python3 -m unittest discover -s tests/jib -p "test_core_*.py" -v
```
新增 102 个用例全部 `ok`。原有 122 个用例不受影响，全部通过（122 + 102 = 224）。

| 测试文件 | 用例数 | 覆盖内容 |
|---|---|---|
| `test_core_security.py` | 18 | 任务单第 6 节要求的 10 条安全项 + 绕过路径 |
| `test_core_gateway.py` | 16 | 配置校验、验证模式授权、审核下限与策略、registry、审计日志 |
| `test_core_hook.py` | 10 | hook 拦截规则、默认拒绝、令牌、Bash 规则、子进程真实入口 |
| `test_core_card_schema.py` | 16 | 新旧格式字段、SK/SK-JHS 编号、unknown 规则、promote 规则 |
| `test_core_importer.py` | 11 | 各格式适配、完整性报告、版本、只读、幂等、归属识别 |
| `test_core_index.py` | 13 | 分开计数、两套编号、全量判定、版本冻结、精确/近似查重 |
| `test_core_incremental.py` | 4 | 快照比较、按变化重建、测试引擎接口、写入桩 |
| `test_core_bench.py` | 14 | 哈希锁定、题目隔离、污染检测、四种模式、盲评、预算 |
| **合计** | **102** | |

其他手工验证（命令与输出）：

```bash
python3 -m tools.jib.core.importer tests/jib/fixtures/core002/export <scratch>/store --summary-only
# records_added 10, error_count 0, warning_count 1, incomplete_notes: note:N-FAKE-702
python3 -m tools.jib.core.unified_index <scratch>/store <scratch>/index
# is_full_index false：清单数 10 ≠ 正文完整数 9；1 条笔记 content_complete=false
# SK：卡片 4、唯一编号 3、最高编号 203、覆盖率 0.0148、重复 SK-201
# SK-JHS：卡片 2、唯一编号 2、最高编号 3、缺号 2
echo '{"tool_name":"mcp__Get_GetNote_MCP__search_account_content","tool_input":{"query":"x"}}' | python3 -m tools.jib.core.claude_hook
# JIB hook 阻止：禁止账号级/无范围检索工具 search_account_content（会跨库，可能触及测试库）；exit=2
```

性能抽查：1400 条虚构笔记（514 张卡）建索引用时 7.5 秒（主要是 knowledge_audit 的两两标题比较）。

## 二、任务单要求的安全项与对应用例

| # | 安全项 | 用例 | 结果 |
|---|---|---|---|
| 1 | 正式检索召回不到隔离库候选卡 | `security.TestFormalRetrievalIsolation.test_quarantine_candidate_never_recalled` | 通过 |
| 2 | 正式检索召回不到测试答案（假后端故意返回测试库条目） | `test_test_answers_never_recalled`；`bench.test_four_modes_and_record`（测试库内容没有进入作答器） | 通过 |
| 3 | 缺少知识库 ID 时拒绝正式检索 | `test_missing_topic_id_denied`（None、空串、空白、空列表、`[""]`、数字；后端零调用） | 通过 |
| 4 | 来源异常（topics 为空、多库混合、字段缺失）拒绝进入正式上下文 | `test_abnormal_sources_rejected`（7 种）、`test_topic_whitespace_and_non_string_members` | 通过 |
| 5 | 未验证的技能无法自动升级 | `test_unverified_skill_cannot_auto_promote`（8 种无效证据）及 `card_schema.TestPromote` 5 个 | 通过 |
| 6 | 重复导入不产生重复技能卡 | `test_reimport_no_duplicate_cards`、`importer.test_same_sha_other_name_skipped`、`test_whitespace_only_change_is_not_new_card` | 通过 |
| 7 | 新旧两种格式都能正确解析 | `test_old_and_new_formats_parse` 及 `card_schema.TestParse` 11 个 | 通过 |
| 8 | 原始数据不变；raw 文件只读 | `test_raw_data_unchanged_and_readonly`（导入前后整树 sha256 一致；raw 全部 0444 且按 sha256 寻址）、`importer.test_raw_readonly_and_source_unchanged`（mtime 不变） | 通过 |
| 9 | hook 阻止账号级检索和不在白名单的 topic_id | `security.TestHookSecurity` 2 个及 `test_core_hook.py` 10 个 | 通过 |
| 10 | 验证模式的缓存不泄漏到正式模式 | `test_validation_cache_never_leaks_to_formal`（共享缓存；还人为向正式缓存注入隔离条目，复查时被拦下） | 通过 |

额外的边界用例：按 ID 读取的归属校验和 ID 替换（`test_get_note_checks_ownership`、`test_get_note_id_substitution`）；跨库检索一票否决（`test_cross_library_one_bad_topic_denies_all`）；账号级工具在网关和验证模式下都拒绝；backend 不作为公开属性暴露；缓存返回副本，调用方修改不影响缓存；审计日志不含 ID、查询词、令牌；配置重叠或无效时拒绝；`authorized="yes"` 这类非 True 值不算授权；已下架在 flag 策略下仍拒绝；registry 中同一编号多条时取最低状态。

## 三、补充需求（JIB-OPENAPI-001）的验证

| 需求 | 用例 |
|---|---|
| SK 与 SK-JHS 分开统计缺号和重复 | `card_schema.test_two_series_kept_apart`、`index.test_counts_are_separate`、`test_fixture_pipeline_outputs` |
| 规范化备份 JSONL；note_id 一律字符串；content_complete=false 列出且不能标全量 | `importer.test_all_formats`、`test_backup_jsonl_rules`（19 位整数 ID 原样转字符串）、`index.test_full_only_when_all_conditions_hold` |
| 精确重复（可配置标准化）/ 近似重复（阈值可配置） | `index.TestDedup` 5 个 |
| version 字段、is_full_index 判定、v0.1 不覆盖 | `test_full_only_when_all_conditions_hold`（7 种不满足情况）、`test_frozen_history_not_overwritten` |
| 增量检测、自动重建、测试引擎接口、写入桩抛 NotEnabled | `test_core_incremental.py` 4 个 |

## 四、发现并已修正的问题（开发过程中由测试暴露）

1. hook 工具名正则要求服务器名首字符不是下划线，导致 `mcp__getnote__...` 这类名字识别失败（会漏拦）。已改正则并加用例。
2. 导出目录嵌套 `kb/topics/<ID>/` 时，归属识别取了外层目录名。已改为最内层优先。
3. 备份 JSONL 中只要有一行缺 `content_complete`，整份文件就不按备份格式校验，缺字段会被放过。已改为前 20 行任一行符合就按备份格式校验全部行。
4. 污染检测把评分标准和参考答案拼成一段算重合度，只泄漏参考答案时比例被稀释、漏报；标点不同也会漏报。已改为两者分别比对，并在比对前去掉标点。

## 五、未覆盖或有限覆盖

- 本环境以 root 运行，root 不受文件权限限制，所以"向 0444 文件写入会失败"这一断言在本环境被跳过（用例中按 `os.geteuid() != 0` 判断）；0444 权限位本身已断言。
- hook 在真实 Claude Code 会话中的触发没有在本任务中验证（不修改 `.claude/settings.json`）；只验证了脚本对 hook 协议输入输出的处理（含子进程真实入口）。
- 真实得到大脑导出、真实备份 JSONL 的集成运行没有做，由主会话在私有目录完成。
