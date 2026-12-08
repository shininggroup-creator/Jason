# JIB-CORE-002 运行说明：知识治理与检索安全引擎（`tools/jib/core/`）

编写：dev（Claude 子任务，代 Codex 开发）｜ 日期：2026-12-08 ｜ 状态：**待审**（Claude 主会话架构审核）
合并实现了 JIB-OPENAPI-001 的补充需求（SK-JHS 编号、规范化 JSONL、精确/近似查重、索引版本与全量判定、增量自动化）。

## 通用说明

- 只用 Python 3 标准库（实测 3.13），不联网，不调用付费 API，不调用得到大脑接口或 MCP。
- 在仓库根目录运行 `python3 -m tools.jib.core.<模块>`；其他目录运行时先设 `PYTHONPATH=<仓库根目录>`。
- 不实现任何删除操作。原始导出文件只读，导入时只复制。
- 真实知识库 ID 只写在本机配置文件里，不进仓库。本仓库只有占位示例 `config/gateway.example.json`。
- 建议把导入库、索引、审计日志、测试记录都放在仓库外，例如 `~/.jib/store`、`~/.jib/index/v1.0`。`.gitignore` 已追加 `.jib/`、`gateway.json`、`jib_store/`、`jib_index/`、`bench_runs/`。

| 模块 | 作用 |
|---|---|
| `config` | 读取并校验网关配置；账号级工具清单；审核等级阶梯；哈希工具 |
| `gateway` | 检索安全网关 `RetrievalGateway`（formal / validation） |
| `claude_hook` | Claude Code PreToolUse hook，拦截账号级检索和非白名单知识库 |
| `importer` | 离线导入（Markdown / JSON / JSONL / CSV / 规范化备份 JSONL） |
| `card_schema` | 新旧两种技能卡统一结构；SK 与 SK-JHS 编号；受控升级 `promote()` |
| `dedup` | 精确重复（标准化后 sha256）与近似重复（字符 n-gram Jaccard） |
| `unified_index` | 统一索引与 6 份报告；版本与全量判定 |
| `incremental` | 增量检测 → 重建索引 → 查重 → 质量检测 → 测试引擎接口；正式库写入桩 |
| `bench_engine` | 独立测试引擎：哈希锁定、隔离、污染检测、盲评、预算上限 |

---

## 1. 配置（`config`）

路径：环境变量 `JIB_GATEWAY_CONFIG`，默认 `~/.jib/gateway.json`。

```bash
mkdir -p ~/.jib && cp config/gateway.example.json ~/.jib/gateway.json
# 编辑 ~/.jib/gateway.json，填入真实知识库 ID（只在本机）
python3 -c "import hashlib,getpass;print(hashlib.sha256(getpass.getpass().encode()).hexdigest())"
# 把输出填进 validation_token_sha256；令牌明文自己保管，不写进任何文件
```

| 字段 | 含义 | 默认 |
|---|---|---|
| `formal_whitelist` | 正式模式允许的知识库（必填，非空） | — |
| `quarantine` / `test` | 隔离验证库 / 保密测试库 | `[]` |
| `review_floor` | 正式模式审核下限：`candidate` / `same_source_reviewed` / `second_reviewed` / `deployed`（也接受中文：候选、同源复核、已二审、已部署） | `second_reviewed` |
| `below_floor_policy` | 低于下限：`reject` 拒绝 / `flag` 标记后放行 | `reject` |
| `validation_token_sha256` | 验证令牌的 sha256；为 null 时验证模式完全不可用 | null |
| `allow_authorized_flag` | 是否允许调用时直接传 `authorized=True` 代替令牌 | false |
| `audit_log` | 审计日志 jsonl 路径；null 只保存在内存 | null |
| `audit_salt` | ID 哈希加盐 | "" |
| `hook_extra_blocked_tools` | hook 额外拦截的 GetNote 工具名（如 `get_note`） | `[]` |

校验规则（任何一条不满足就抛 `ConfigError`，网关和 hook 都按拒绝处理）：白名单与隔离库/测试库不能重叠；下限、策略只能取上表的值；令牌哈希必须是 64 位。

审核等级阶梯（`standards.md` 第五节）：`已下架`(-2) < `unknown`(-1) < `候选`/`待更新`/`可能过时`(0) < `同源复核`(1) < `已二审`(2) < `已部署`(3)。卡片里写的"Claude 已审""初审"归为同源复核。无法识别的写法一律是 `unknown`。

## 2. 检索安全网关（`gateway`）

```python
import os
from tools.jib.core.config import load_config
from tools.jib.core.gateway import RetrievalGateway, Registry, GatewayDenied

cfg = load_config()                                   # ~/.jib/gateway.json
registry = Registry.from_index(os.path.expanduser("~/.jib/index/v1.0/skill_index.json"))
gw = RetrievalGateway(cfg, backend=my_backend, registry=registry)   # 默认 formal

res = gw.search("单位成本怎么算", topic_id="<白名单库ID>")
res.accepted   # 可进入正式上下文的条目（深拷贝）
res.rejected   # [{"note_hash": "...", "reason": "source_isolated"}, ...]
res.flagged    # flag 策略下被标记的条目

gw.get_note("<笔记ID>", topic_id="<白名单库ID>")       # 按 ID 读取也做归属校验
gw.search("q", topic_id=["<库A>", "<库B>"])            # 跨库：有一个不在白名单就整体拒绝
gw.search("q", topic_id="<隔离库ID>", mode="validation", token="<令牌明文>")
```

**backend 接口**（自己实现，测试用假后端）：

```python
class MyBackend:
    def search_knowledge_base(self, topic_id, query, limit=10) -> list[dict]: ...
    def get_note(self, note_id) -> dict | None: ...
# 每条结果至少要有 note_id 和 topics（知识库 ID 字符串列表）；缺了就被拒绝
```

网关只会调用这两个方法。`call_tool("search_account_content", ...)` 等账号级调用一律抛 `GatewayDenied("account_level_forbidden")`；其他工具名抛 `tool_not_allowed`。

**拒绝原因代码**

| 调用级（抛 `GatewayDenied`） | 条目级（进 `rejected`） |
|---|---|
| `topic_id_missing` 缺少知识库 ID | `note_id_missing` / `note_id_mismatch` |
| `topic_not_whitelisted` / `topic_isolated` | `source_missing` 没有 topics 字段 |
| `validation_not_authorized` | `source_empty` topics 为空 |
| `topic_unknown`（验证模式下不在任何列表） | `source_unparseable` topics 不是字符串列表 |
| `account_level_forbidden` / `tool_not_allowed` | `source_isolated` 含隔离库或测试库 |
| `invalid_mode` / `note_id_missing` | `source_mixed_unknown` 含白名单外的库 |
| | `source_mismatch` 不含所请求的库 |
| | `review_below_floor:<级别>` / `review_withdrawn` |

审计日志每行示例（只有哈希，没有 ID、查询词或正文）：

```json
{"accepted": ["3f1c..."], "mode": "formal", "op": "search", "outcome": "allowed", "query_hash": "9a0b...", "reason": "ok", "rejected": [{"note_hash": "c2d4...", "reason": "source_isolated"}], "topic_hashes": ["77e1..."], "ts": "2026-12-08T01:00:00+00:00"}
```

## 3. Claude Code hook（`claude_hook`）

**依据**：不能只靠 Prompt 做隔离（`docs/jib/test-isolation-plan.md`）。MCP 工具调用不经过 Python 网关，只能在 Claude Code 层用 hook 拦截。

拦截规则（JIB-RECON-SECURITY-001 修订；52 个得到大脑工具逐一分类，见 `config.TOOL_CLASSES`）：

| 类别 | 工具 | 规则 |
|---|---|---|
| 账号级读取 | `search_account_content`、`list_notes`、`list_sprouts`、`get_sprout`、`list_reference_resources` | 一律拦截（不需要配置也拦截） |
| 按库检索、按编号读取 | `search_knowledge_base`、`list_knowledge_base_*`、`get_note`、`batch_get_notes`、`read_note_section` 等 | **正式模式一律拦截**：Hook 只能在调用前放行或拒绝，无法逐条过滤结果（审核状态、版本、混合来源），正式检索必须经 `tools.jib.core.gateway`。设了验证令牌 `JIB_HOOK_VALIDATION_TOKEN` 时才放行，且只限已登记的库 |
| 无法过滤的检索 | `search_workplace_knowledge` | 正式模式拦截，只在验证模式放行 |
| 创建、修改、写入、上传 | `save_note`、`create_topic`、`create_topic_directory`、`update_note`、`add_note_tags`、`batch_add_notes_to_topic`、`update_topic_directory`、`follow_topic_*`、`upload_*`、`get_*upload_token` | 须 Jason 的写入授权 `JIB_HOOK_WRITE_TOKEN`（与 `write_token_sha256` 匹配）；验证令牌不能代替；写入令牌只代表操作授权，目标须单独确认（见下方“SECURITY-002 整合版”） |
| 分享 | `share_note` | 须单独的分享授权 `JIB_HOOK_SHARE_TOKEN`（与 `share_token_sha256` 匹配），**并且**与 `share_grants` 中一条完全一致（笔记 + 范围）；其他令牌都不能代替 |
| 删除 | `delete_*`、`remove_note_from_topic` | 一律拦截 |
| 元信息读取 | `list_knowledge_bases`、`get_quota`、`get_upload_config` 等 | 放行（不含笔记内容、无副作用） |
| 未分类 | 新出现的工具 | 默认拒绝 |

另外：`Bash` 命令里出现任何得到大脑接口路径 `/open/api/v…/` 都拦截（直接调用会绕过网关）；配置读不到、无效、输入不是 JSON 时，得到大脑工具一律拦截。

正式检索（`RetrievalGateway`）的审核状态只认**可信审核台账**：`review_ledger` 指向仓库外的台账文件，`review_ledger_sha256` 固定其哈希，台账被改动就整体不予信任。由技能索引（卡片自述的“审核”字段）生成的登记表在正式模式下一律拒绝；不再按标题借用审核状态；台账记录了版本时必须与笔记版本一致，`require_version_match: true` 时没有记录版本也拒绝。

**SECURITY-002 整合版（2026-12-08，合并 d8ab145 与 1616cb2，两边规则不同处一律取更严格者）**

- 台账格式 `{"valid_until": "YYYY-MM-DD", "entries": [{"note_id", "status", "version"}]}`。**没有或超过 `valid_until` 一律视为过期，全部拒绝**（`review_ledger_expired`）；格式错误、矛盾记录 `review_ledger_corrupt`。
- 正式模式**不使用**传入网关的登记表对象（改内存里的对象也无效），**每次调用（包括缓存命中）都按配置重新读取并核对台账**；撤销审核 = 改写台账，长时间运行的网关实例立即生效。
- 正式模式**强制**：门槛至少 second_reviewed、低于门槛一律拒绝（不会只标记）、台账必须记录版本且与笔记版本一致；配置写成 `flag`、`候选`、`require_version_match: false` 都不会放宽。验证模式结果带 `_validation_only` 标记。
- 写入：目标库必须在**显式配置**的 `writable_topics` 里（默认为空 = 不能写；测试库写进去直接报错；正式库在 `learning_safe_mode` 开启时自动排除）；涉及的已有笔记必须在归属表里并属于可写库；笔记编号参数格式不对（空值、混入非编号）直接拒绝；`batch_add_notes_to_topic` 必须带笔记编号。
- 分享：分享令牌 + `share_grants`（`[{"note_id": "...", "share_exclude_audio": true}]`）完全匹配；不写 `share_exclude_audio` 视为含录音的更大范围；多带参数拒绝；归属不明或属于候选库、测试库的笔记即使有授权也不分享。

以下为 d8ab145 原有说明（仍然有效，“写入只能进入候选库”已改为“只能进入 `writable_topics` 列出的库”）：

- 台账必须经哈希验证：代码里直接构造的 `Registry(...)` 一律不可信（即使写 `trusted=True`）；只有 `Registry.from_ledger` 读入、且哈希与配置里 `review_ledger_sha256` 一致的台账才能放行。网关每次正式调用都重新计算台账文件哈希，文件被改动或删除后立即全部拒绝（`review_ledger_changed`）。台账里没有记录的笔记，不论 `below_floor_policy` 设成什么，正式模式下都拒绝（`review_unrecorded`）。正式入口：`RetrievalGateway.formal_from_config(cfg, backend)`。
- 写入和分享的目标归属不明时默认拒绝：新增配置 `note_topics_file`（仓库外，格式 `{"notes": {"<笔记ID>": ["<知识库ID>"]}}`）。按笔记编号写入或分享时，编号不在归属表、归属表缺失或格式错误、属于未登记的库，一律拒绝；写入只能进入候选库（`quarantine`），正式库在 `learning_safe_mode` 开启时只读，测试库永远不可写；`save_note` 等不带 `topic_id` 的写入视为归属不明，拒绝；候选库和测试库的笔记不得分享。`create_topic`、`upload_image`、两个上传凭证工具不落到已有数据，只需写入授权。
- 验证模式与正式模式隔离：一个网关实例只能用创建时的模式，调用时切换模式会被拒绝（`mode_switch_forbidden`）；验证模式的审计日志写到单独的 `*.validation.jsonl`。

是否已完整启用，用检查确认。它**总是实际运行**（`--probe` 保留兼容，不再需要），分四个阶段分别报告，只有四项都通过才输出“已安全部署”，否则明确输出“不得宣称已安全部署”：

1. **配置检查**：门槛、拒绝策略、版本校验、学习安全模式、台账（哈希、有效期）。
2. **Hook 实际运行验证**：以子进程执行 settings 里注册的 Hook 命令（与 Claude Code 相同的 JSON 输入），12 项拦截探针 + 有配置时“元信息读取必须放行”，matcher 必须真正匹配工具名。
3. **正式检索网关验证**：合成台账走网关代码路径（含伪造登记表、放宽配置、过期台账、台账被改动）+ 用**真实配置和台账**、模拟后端走一遍正式检索。不调用真实接口。
4. **Jason 部署授权**：授权记录（默认 `~/.jib/deployment_approval.json`）里的配置、台账、settings 哈希须与当前文件一致；任何一个改动，授权失效。

```bash
python3 -m tools.jib.core.security_status --settings .claude/settings.json
python3 -m tools.jib.core.security_status --settings .claude/settings.json --print-approval-template
# 第二条只打印授权记录模板（approved_by 留空），须 Jason 本人核对后填写并保存到 ~/.jib/deployment_approval.json
```

**启用方法**：本仓库的 `.claude/settings.json` 已注册（SECURITY-002）。matcher 是区分大小写的正则，必须真正匹配 `mcp__Get_GetNote_MCP__...`；旧写法 `mcp__.*getnote.*` 匹配不到，Hook 不会被调用（`--probe` 会报出）。

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "mcp__.*[Gg]et[Nn]ote.*|Bash",
        "hooks": [
          {
            "type": "command",
            "command": "cd \"$CLAUDE_PROJECT_DIR\" && python3 -m tools.jib.core.claude_hook"
          }
        ]
      }
    ]
  }
}
```

- MCP 服务器名以 Claude Code 里实际显示的工具名为准（本环境是 `mcp__Get_GetNote_MCP__...`）；hook 本身按"服务器名含 getnote（不区分大小写）"识别，不依赖确切前缀。
- 真实配置放 `~/.jib/gateway.json`，或在 shell 环境里设 `JIB_GATEWAY_CONFIG`。
- 手动自测（不调用任何真实接口）：

```bash
echo '{"tool_name":"mcp__Get_GetNote_MCP__search_account_content","tool_input":{"query":"x"}}' \
  | python3 -m tools.jib.core.claude_hook; echo "exit=$?"
# JIB hook 阻止：禁止账号级/无范围检索工具 search_account_content（会跨库，可能触及测试库）
# exit=2
```

## 4. 离线导入（`importer`）

```bash
python3 -m tools.jib.core.importer <导出目录> ~/.jib/store [--topic-map map.json] [--summary-only]
# 退出码：有 error 级完整性问题时为 1
```

- 导出目录里的每个文件都按字节复制到 `store/raw/<sha256>/<文件名>`，权限 0444；原文件不改动（store 不能放在导出目录里面，否则直接报错）。
- `manifest.json`：每个文件的 name、sha256、size、imported_at、version、raw_path、current、aliases。
- `records.jsonl`：标准化后的笔记（保留所有版本，`current` 标记最新版）。
- 增量规则：同一 sha256 跳过（换了文件名也跳过，记为 alias）；同名不同 sha256 记为新版本，旧版本保留；记录按 note_id（没有就按"文件 + 卡片编号/序号"）去重，正文标准化后的指纹没变就不新增。所以重复导入不会产生重复卡片。
- 知识库归属：字段 `topics`（字符串列表或 `[{id,name}]`）或 `topic_id`；否则看目录结构（`topics/`、`knowledge_bases/`、`knowledge/`、`kb/` 下一层目录名，或 `--topic-map` 映射）；都识别不出就是 `unknown`。
- 完整性报告（`last_import_report.json`，一个都不静默跳过）：

| code | 级别 | 含义 |
|---|---|---|
| `empty_file` | error | 空文件或只有空白 |
| `encoding_error` | error | 不是有效 UTF-8 |
| `json_truncated` / `json_invalid` | error | JSON 被截断 / 无法解析 |
| `jsonl_line_invalid` | error | JSONL 某行无法解析（该行跳过，其余行照常导入） |
| `missing_required_field` | error | 缺必需字段（普通格式：content；备份 JSONL：note_id、content、content_complete） |
| `note_id_type` | error / warning | note_id 是浮点或布尔（拒绝）/ 是整数（按字符串保存，原样保留全部位数） |
| `content_complete_type` | error | content_complete 不是布尔，按 false 处理 |
| `csv_error` | error | CSV 列数多于表头等 |
| `backup_manifest_invalid` | error | 备份清单无法解析 |
| `content_incomplete` | warning | content_complete=false，另列在 `incomplete_notes` |
| `empty_content` / `duplicate_note_id_in_batch` / `unsupported_file` | warning | 正文为空 / 本次导入中 note_id 重复 / 扩展名不支持（仍存入 raw） |

**字段映射（假设，待用真实导出文件验证）**：得到大脑官方导出格式还没拿到。`FIELD_MAP` 按常见命名写了候选键，取第一个存在的：

| 统一字段 | 候选源字段 |
|---|---|
| note_id | `note_id` / `id` / `noteId` |
| title | `title` / `name` |
| content | `content` / `body` / `text` / `markdown` |
| topics | `topics` / `topic_ids` / `knowledge_bases`，以及 `topic_id` / `topicId` / `knowledge_base_id` |
| created_at / updated_at | `created_at` `create_time` `createdAt` / `updated_at` `update_time` `updatedAt` |
| note_type / source / reference / tags / ref_content / content_complete | 同名字段（含驼峰写法） |

Markdown 文件支持简单的 front matter（`---` 包围的 `key: value`），没有标题时取第一行。

**规范化备份 JSONL**（JIB-OPENAPI-001 的备份员产出）：一个 `.jsonl` 前 20 行里出现同时含 `note_id` 和 `content_complete` 的行，就按备份格式处理。字段：`note_id`（字符串）、`topic_id`、`title`、`content`、`ref_content`、`topics[{id,name}]`、`created_at`、`updated_at`、`note_type`、`source`、`reference`、`content_complete`。

**备份清单**（假设格式）：导出目录里的 `backup_manifest.json`：`{"expected_count": 1333, "failures": [...], "pending_changes": [...]}`，用于全量判定。

## 5. 技能卡结构（`card_schema`）

```bash
python3 -m tools.jib.core.card_schema card.md [--title "【技能卡 SK-012】… | …"]
```

```python
from tools.jib.core.card_schema import parse_card, promote, extract_ids
card = parse_card(text, title="")          # format: old / new / unknown（不是技能卡）
extract_ids("SK-045 与 SK-JHS-012")         # [('SK',45,'SK-045'), ('SK-JHS',12,'SK-JHS-012')]
new = promote(card, "review_status", "second_reviewed",
              {"reviewer": "DeepSeek", "date": "2026-12-08", "record_ref": "<二审记录位置>"})
```

- 统一字段：skill_id、name_zh、name_en、domain、sources、evidence_grade、source_check_status、review_status、test_status、applicability、failure_conditions、common_misuse、related、version、review_date、format、parse_warnings；另有 id_series、keywords、promotions，旧卡还有 credibility（可信度）、extractor（提炼）、card_type（类型）。
- 卡片里没有的字段一律是 `"unknown"`。证据等级只照抄"证据等级："字段；旧卡的"可信度：高/中/低"不是证据等级，单独放在 credibility，evidence_grade 仍是 unknown。
- 字段来源：新卡第 2 行的 `领域/证据等级/审核/版本`，以及可选的 `原文核对/测试/审核日期`；`适用边界`（没有时用`什么时候用`）→ applicability；`反例与失败条件` → failure_conditions；`常见错误/常见误用` → common_misuse；`原始来源` 中的 URL → sources。旧卡：`来源` → sources，`核对状态` → source_check_status，`什么时候用` → applicability，`边界` → failure_conditions，`常见错误` → common_misuse。
- `promote()` 规则：必须有证据记录（reviewer、YYYY-MM-DD 日期且不晚于今天）；`same_source: true` 拒绝；升到已二审及以上时二审方不能是 Claude，也不能与卡片的"提炼"方相同；不能平级或降级；部署前必须先是已二审。返回新对象，原卡不变。代码里没有任何自动升级路径。

## 6. 查重（`dedup`）

```python
from tools.jib.core.dedup import NormalizeOptions, exact_duplicates, near_duplicates
opts = NormalizeOptions(nfkc=True, casefold=True, punctuation="unify", whitespace=True)  # 默认
exact_duplicates([(key, text), ...], opts)                 # 标准化后 sha256 相同的组
near_duplicates([(key, text), ...], threshold=0.8, n=3)    # 字符 n-gram Jaccard ≥ 阈值的对
```

`punctuation` 可选 `unify`（中英文标点统一）、`remove`（去掉标点）、`keep`。近似重复默认排除已经精确相同的对。超过 50 条时用倒排索引预筛候选对（跳过出现在一半以上文档里的 n-gram）。

## 7. 统一索引（`unified_index`）

```bash
python3 -m tools.jib.core.unified_index ~/.jib/store ~/.jib/index/v1.0 [--version v1.0] [--near-threshold 0.8] [--ngram 3]
```

输出：`skill_index.json`、`skill_index.csv`、`knowledge_audit.json`、`duplicate_report.md`、`missing_ids.md`、`source_quality_report.md`。

- 分开统计：笔记总数、技能卡数（新/旧）、唯一编号数、最高编号、覆盖率（唯一编号数 / 最高编号）、重复编号、缺号。**SK 和 SK-JHS 两个系列各算各的**。
- `version` 字段默认 `v1.0`。`v0.1`（历史抽样索引）是冻结版本：目录里已有 v0.1 时拒绝写入；目录里已有其他版本时也拒绝写入；同一版本可以重建。建议每个版本一个目录。
- `is_full_index` 只有同时满足以下条件才为 true，否则 `full_index_check.reasons` 写明原因：有备份清单；清单数 = 正文完整数 = 已索引笔记数；没有 content_complete=false 的笔记；备份清单没有失败项；最近一次导入没有 error；备份期间没有未处理变更。
- 正文完整：content_complete 不是 false 且正文非空（没有该字段的普通格式按正文非空判断）。
- `knowledge_audit.json` 复用 `tools/jib/knowledge_audit.py` 的格式检查、标题近似和关键词重叠。

## 8. 增量自动化（`incremental`）

```bash
python3 -m tools.jib.core.incremental <导出目录> ~/.jib/store ~/.jib/index/v1.0 [--force]
```

```python
from tools.jib.core.incremental import run_incremental, FormalKnowledgeBaseWriter
summary = run_incremental(src, store, index_dir, bench_hook=lambda idx, diff: {...})
```

流程：导入 → 在内存中解析导出目录做快照（每条笔记的 sha256 与 updated_at）→ 与上次快照比较（新增 / 消失 / 变化；内容变了但 updated_at 没变标为 `suspicious`）→ 有变化（或首次、或 `--force`）时重建索引、重新查重和质量检测，并调用 `bench_hook(index, diff)`（测试引擎预留接口）→ 保存快照到 `store/snapshots/`，追加 `store/incremental_runs.jsonl`。

导出中消失的笔记只报告，不从 store 删除。`FormalKnowledgeBaseWriter` 是正式库写入桩，任何方法调用都抛 `NotEnabled`。

## 9. 独立测试引擎（`bench_engine`）

```bash
python3 -m tools.jib.core.bench_engine hash questions.jsonl        # 计算锁定值
python3 -m tools.jib.core.bench_engine verify ~/.jib/bench.json    # 只校验哈希，不作答
```

bench 配置（JIB-BENCH-001 只通过它接入，路径由参数或环境变量 `JIB_BENCH_CONFIG` 指定；相对路径以配置文件所在目录为基准）：

```json
{
  "questions_path": "questions.jsonl", "questions_sha256": "<64 位>",
  "rubric_path": "rubric.jsonl", "rubric_sha256": "<64 位>",
  "model": "<模型名>", "model_version": "<版本>",
  "modes": ["baseline", "knowledge", "skill", "combined"],
  "topic_id": "<白名单库ID>", "skill_ids": [],
  "cost_cap_usd": 0, "price_in_per_1k": 0, "price_out_per_1k": 0, "max_output_tokens": 1024,
  "contamination_ngram": 6, "contamination_threshold": 0.3, "seed": 0
}
```

```python
from tools.jib.core.bench_engine import BenchEngine, load_bench_config
rec = BenchEngine(load_bench_config(), answerer, grader, gateway=gw, skills={"SK-201": "..."}).run(out_dir)
```

- 题目文件只能有 qid、question、可选 skill_ids、domain；出现 answer、reference、rubric 等字段就拒绝运行（这些字段会被作答器看到）。
- 作答器只收到 `{"qid","question","mode","context","skills"}`；评分标准和参考答案只出现在评分器的答卷里。
- 每次作答前，把作答器的全部输入与每一条评分标准、参考答案分别做字符 n-gram 比对（去掉标点和空白，扣除题目本身的 n-gram），重合度超过阈值就抛 `ContaminationError`，保存记录（状态 `aborted_contamination`）后中止。
- 盲评：所有组的答卷用固定种子打乱，编号为 R0001…，评分器看不到组别，评完再还原。
- 预算：默认上限 0。预估费用会超过上限的调用不发出；实际累计费用超过上限后停止；剩余题目记为 `skipped_budget`。
- 运行记录 `run-<id>.json`：模型、版本、配置（不含本地路径）、题集哈希、评分标准哈希、每题结果、token 数与费用、失败原因、盲评种子。
