# 交接给 Codex：得到大脑接入方式与全量导出状态

日期：2026-12-08 ｜ 交接人：Claude ｜ 接收人：ChatGPT Codex
本文件不含 API Key、Client ID、知识库 ID、笔记 ID 或笔记正文。

## 1. 接口类型
| 方式 | 当前 Claude 会话 | 说明 |
|---|---|---|
| **MCP（得到大脑官方 MCP，OAuth）** | ✅ 正在使用 | 全量导出就是用它完成的。授权在 claude.ai 连接器一侧，会话里看不到凭证。 |
| CLI | ❌ 环境里没有 | 没有 getnote 或 biji 命令行工具。 |
| Skill | ❌ 没有得到大脑相关 Skill | — |
| OpenAPI（REST） | ❌ 本会话没有凭证 | 环境变量里没有 API Key 或 Client ID。官方接口已经核实过，见 `api_integration_report.md`。 |

## 2. 权限状态（实测）
| 能力 | 用到的 MCP 工具 | 对应的 OpenAPI scope | 状态 |
|---|---|---|---|
| 列出知识库 | `list_knowledge_bases` | topic.read | ✅ |
| 分页列出库内笔记（page_size 最大 100，遇到 has_more=false 停止，可按 edited_from / created_from 增量筛选） | `list_knowledge_base_notes` | note.topic.read | ✅ |
| 读取正文（单条或每批最多 20 条） | `get_note` / `batch_get_notes` | note.content.read | ✅ |
| 长笔记分段读取 | `get_note_outline` + `read_note_section` | note.content.read | ✅ |
| 库内检索 | `search_knowledge_base` | note.topic.recall.read | ✅ |

结论：**现有授权支持知识库全量读取和分页导出，不缺权限。**限制有两点：
- 列表接口只返回定位信息，正文要逐条或分批再读。
- 列表无法发现被删除的笔记，只能靠总数比对。

## 3. 已完成的只读全量导出
- **范围**：4 个已授权知识库（S级核心、JIB Phase2 博主学习区、姜胡说知识库、JIB-隔离验证）。
- **记录数**：1352 条（1334 + 2 + 14 + 2），正文全部完整（content_complete=true）。失败 0 条。
- **一致性**：
  - 2026-12-08 按编辑时间复查：备份开始之后，4 个库都没有新增或编辑。
  - 备份开始前最后编辑的 4 条笔记都在备份里，修改时间一致。
  - 各库总数与线上一致。
- **故意没有导出的内容**：
  - Jason-AI-Test：封存测试库，读取会污染测试。
  - 姜胡说知识库里订阅的 1 位博主的内容：属于第三方订阅内容，是否备份等 Jason 决定。
- **导出位置**：Claude 云端会话的私有临时目录（权限 700/444，有 sha256 清单）。**注意：这个目录会随会话容器回收而丢失，Codex 也访问不到。**需要长期保存或交给 Codex 使用的话，必须由 Jason 选定一个私有位置（本机或私有存储）。按规定，私有数据不得放进公开仓库。

## 4. 数据格式（`normalized.jsonl`，每行一条）
| 字段 | 类型 | 说明 |
|---|---|---|
| note_id | string | 一律按字符串保存，不能转成数字（超过 2^53） |
| topic_id | string | 所属知识库 |
| topics | list[{id,name}] | 真实返回是对象列表；`tools/jib/core/gateway.py` 已兼容 |
| title | string | |
| content | string | 全文 |
| content_complete | bool | 只有 true 才能进正式索引 |
| note_type | string | 例如 plain_text |
| source | string | 例如 openapi、getnote_bu |
| reference | object/null | 引用来源 |
| created_at / updated_at | string | 北京时间，格式为 "YYYY-MM-DD HH:MM:SS" |

配套文件：
- `backup_manifest.json`：`expected_count`、`failures`、`pending_changes`，用来判断是否全量。
- `manifest.json`：每个文件的 sha256。
- `state.json`：断点续传进度。

导入方法：`python3 -m tools.jib.core.importer <导出目录> <store目录>`。
建索引：`python3 -m tools.jib.core.unified_index <store> <输出目录> --version v1.0`。
用法详见 `usage.md`。

## 5. 给 Codex 的建议任务（Codex 余额恢复后）
1. 写一个 **OpenAPI 版导出器**（`tools/jib/core/export_openapi.py`），在 Jason 本机运行：
   - 凭证只从环境变量读取。
   - 分页遇到 has_more=false 停止，正文用 batch-detail 每批最多 20 条读取。
   - 支持断点续传，按 edited_from 做增量。
   - 输出格式和上表一致。
   - 默认排除 Jason-AI-Test。
   - 只读，不实现任何写入或删除。
2. 测试只用 `tests/jib/fixtures/core002/` 里的虚构数据，用 mock 模拟 HTTP，不调用真实接口。
3. 现有校验器的待办：card_validator 支持 SK-JHS 模板。

## 6. 未确认事项
- Jason 本机是否已有开放平台 API Key。本次没有申请新授权，也没有新建应用。
- 私有长期存放位置由 Jason 决定。
