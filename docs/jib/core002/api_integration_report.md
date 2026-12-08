# 得到大脑开放平台接入报告（草稿）｜JIB-OPENAPI-001

日期：2026-12-08 ｜ 执行：Claude 子任务（代号 api，只读核验）｜ 状态：草稿，待 Claude 主线审稿
**本文件不含任何知识库 ID、笔记 ID、Client ID、API Key 或 Grant ID。** 文中的 `cli_xxx`、`gk_live_xxx`、`grt_xxx` 都是官方文档里的占位写法。

## 0. 结论先行

1. 官方文档能找到，就是开放平台页 `https://www.biji.com/openapi` 里的“开发文档”。这个页面在浏览器里渲染，正文打包在前端脚本里（见第 11 节“来源”）。下文标“官方文档确认”的条目，依据都是这份文档。
2. `GET /open/api/v1/resource/knowledge/notes` 有两种调用方式，行为不同：
   - **旧调用**：只传 `topic_id` + `page`。返回每条笔记的正文 `content`，按 `has_more` / `total` 翻页。
   - **新调用**：带上 `page_size`（1–100，默认 20）或任何新筛选条件。**列表不再返回正文**，要按 `note_id` 再调详情接口读取；翻页改看 `data.pagination.has_more` / `next_page`。
   - 这一点对“全文备份”影响最大。
3. `note_id` 是**字符串**（官方文档确认）。这个接口只返回字符串 `note_id`，没有 int64 的 `id`。
4. 鉴权（个人开发）用两个请求头：`Authorization: <API Key>`（不加 `Bearer` 也行）和 `X-Client-ID: <Client ID>`。Client ID 标识“应用”，API Key 是这个应用的机密凭证，两个必须一起带。OAuth 只用于**企业代授权**，企业代授权还要多带一个 `X-Grant-ID`。
5. 三个 scope 名称都真实存在：`note.content.read`、`note.topic.read`、`topic.read`。读正文要 `note.content.read`（详情、批量详情都要它）。`knowledge/notes` 只需要 `note.topic.read`。
6. 账号级召回 `POST /resource/recall` 按设计就是“全部笔记内容”范围（scope `note.recall.read`）：参数只有 `query` / `top_k`，**没有按库限定的参数**，所以会跨库。要限定在某个库里，只能用 `POST /resource/recall/knowledge`，必须传 `topic_id`（scope `note.topic.recall.read`）。
7. “分段读取”（`/resource/note/outline`、`/resource/note/section`）**官方文档里没有**，目前只能从 CLI 1.13.0 和 MCP 工具确认。

## 1. 核实状态标记

| 标记 | 含义 |
|---|---|
| 【官方】 | 官方文档确认，URL 见第 11 节 |
| 【CLI】 | 仅 CLI 源码确认（`@getnote/cli` 1.13.0 npm 包，文件和行号见第 11 节） |
| 【MCP】 | 仅 MCP 实测确认（引自 `docs/jib/getnote-capability-check.md`、`docs/jib/core002/verification-report.md`；本代理没有调用 MCP） |
| 【未确认】 | 未能确认 |

## 2. 接口表（只列和本任务相关的）

Base URL：`https://openapi.biji.com/open/api/v1`，资源地址 = Base URL + `/resource/...`【官方】

| 用途 | 方法与路径 | 主要参数 | 所需 scope | 对应 MCP 工具 | 状态 |
|---|---|---|---|---|---|
| 知识库笔记列表 | `GET /resource/knowledge/notes` | `topic_id`（必填，alias id，字符串）、`page`（从 1 开始）、`page_size`（1–100，默认 20）、可选筛选 `note_type`/`source`/时间范围等 | `note.topic.read` | list_knowledge_base_notes | 【官方】 |
| 笔记列表（全账号） | `GET /resource/note/list` | `cursor`（推荐）、`since_id`（不推荐）、`page_size`、筛选；`page` 只能在知识库范围内用，和 `cursor` 互斥 | `note.content.read` | list_notes | 【官方】 |
| 笔记详情 | `GET /resource/note/detail` | `id`（字符串笔记 ID）、可选 `image_quality=original` | `note.content.read` | get_note | 【官方】 |
| 批量详情 | `POST /resource/note/batch-detail` | `ids`（字符串数组，去重后 1–20 项，原数组最多 200 项）、`fields`（content/ref_content/reference/original，默认前三项）、`max_total_chars`（1–64000，默认 32000） | `note.content.read` | batch_get_notes | 【官方】 |
| 分段读取：目录 | `/resource/note/outline` | 笔记 ID | 【未确认】 | get_note_outline | 【CLI】【MCP】 |
| 分段读取：节选 | `/resource/note/section` | 笔记 ID、`offset`（UTF-16 单位）、`limit`（默认最多 8000）、`version`、`keyword` | 【未确认】 | read_note_section | 【CLI】【MCP】 |
| 账号级召回（跨库） | `POST /resource/recall` | `query`（必填）、`top_k`（默认 3，最大 10）、可选 `response_mode=snippet`、`max_snippet_chars`（100–1000） | `note.recall.read` | search_account_content | 【官方】 |
| 知识库内召回 | `POST /resource/recall/knowledge` | `topic_id`（必填）、`query`、`top_k`（同上） | `note.topic.recall.read` | search_knowledge_base | 【官方】 |
| 知识库列表 | `GET /resource/knowledge/list` | `scope`（DEFAULT/BOOKSPACE/CUSTOMER/TEAMSPACE）、`query`、`author`、`book_id`、`page_size` | `topic.read` | list_knowledge_bases | 【官方】 |
| 订阅的知识库 | `GET /resource/knowledge/subscribe/list` | 同上 | `topic.read` | list_subscribed_knowledge_bases | 【官方】 |
| 额度查询 | `GET /resource/rate-limit/quota` | 无 | 不需要额外业务 scope（仍要鉴权，计入读取限流） | get_quota | 【官方】 |

各接口的说明：
- `knowledge/notes` 的旧版文档参数只有 `topic_id`、`page`。`page_size` 和各项筛选属于“新分页契约”，由文档补充段落加到这个接口上。【官方】
- `batch-detail` 不分页，部分返回时 `data.partial=true`；被预算延后的笔记 ID 放在 `data.pending_ids`。单项 `status` 取值为 `ok` / `unavailable` / `failed` / `deferred_budget`。序列化后整体上限 1 MiB。【官方】
- 两个召回接口返回的都是 Top-K 片段，`is_exhaustive=false`，不能当全量结果用。只有 `note_type=NOTE` 的结果带可用的 `note_id`；另外几种类型（FILE / BLOGGER / LIVE / URL / DEDAO）不能拿去调详情接口。【官方】
- 官方文档还列了这些旧兼容别名：`note/create`、`note/add`、`topic/list`、`knowledge/note/list`、`knowledge/note/add`、`knowledge/topic/bloggers`。新接入不要用。【官方】
- 读原文、转写：CLI 有 `note original` / `note transcript` 命令，MCP 有 `get_note_original` / `get_note_transcript`，但官方文档里没有找到独立路径。【未确认】（看 CLI 字符串，推测走 detail 接口；这只是推测，没有核实）

## 3. 鉴权

| 项目 | 内容 | 状态 |
|---|---|---|
| 个人开发请求头 | `Authorization: gk_live_xxx`（API Key）+ `X-Client-ID: cli_xxx`，缺一不可 | 【官方】 |
| Bearer 前缀 | 个人示例不加；文档说明“带不带 Bearer 前缀后端都兼容”。企业示例写的是 `Bearer gk_live_xxx` | 【官方】 |
| Client ID 和 API Key 的关系 | 先在“应用管理”创建应用（类型“个人开发”）拿到 Client ID；再在“API Key”页为这个应用创建 Key。Key 只完整显示一次，“等同账号凭证”，有账号数据的读写权限 | 【官方】 |
| 个人 API Key 是否受 scope 限制 | 文档没有说明个人 Key 可以选择或限制 scope | 【未确认】 |
| OAuth（企业代授权） | `POST /open/api/v1/oauth/device/code`（`authorization_mode=polling/redirect`）→ 员工在浏览器授权 → `POST /open/api/v1/oauth/token`（`grant_type=device_code` 或 `authorization_code`）换到 `grant_id`（`grt_xxx`）→ 调资源接口时多带 `X-Grant-ID`；撤销用 `POST /open/api/v1/oauth/enterprise/grant/revoke`。正式应用的 grant 有效期 1 年，测试应用 7 天。目前只对“GetSeed 录音卡采购客户”开放 | 【官方】 |
| scope 校验（企业） | 同时核对“应用当前配置的 scope”和“员工授权时的 scope 快照”。新增 scope 后员工要重新授权才生效 | 【官方】 |
| 云端 MCP | 地址 `https://openapi.biji.com/mcp`，按提示登录授权，大多数应用不需要 Token；需要 Token 时在“我的授权”里生成 | 【官方】 |
| CLI 登录 | `getnote auth login`（浏览器授权）。也可以用环境变量 `GETNOTE_API_KEY`、`GETNOTE_CLIENT_ID`，优先级高于 `~/.getnote/config.json` | 【CLI】（npm README） |

## 4. 分页规则

**`knowledge/notes` 的旧调用**（只传 `topic_id` + `page`）【官方】
- 页码从 1 开始，返回 `data.notes[]`、`data.has_more`、`data.total`。
- 翻页终止条件：`has_more=false`。
- 列表里带正文 `content`。
- 每页条数文档没写。【未确认】

**新分页契约**（传了 `page_size` 或任何新筛选条件）【官方】
- 返回 `data.pagination`，字段为 `mode`（page/cursor）、`page`、`page_size`、`returned_count`、`total_count`（未知时为 null）、`has_more`、`next_page`（页码模式；结束时为 null）、`next_cursor`（游标模式，不透明；结束时为 null）。
- `knowledge/notes` 用页码模式：拿 `pagination.next_page` 继续请求，直到 `pagination.has_more=false`。
- 翻页过程中不能改筛选条件，也不能改 `page_size`。
- 列表**省略正文**（`content_state` 标为 omitted），只返回 160 个字以内的 `preview` 用来定位；正文要按 `note_id` 调详情接口读。
- 旧字段 `total` 只保留兼容语义，可能是未筛选的总数（`total_scope=legacy_home`）。新的筛选总数只看 `pagination.total_count`。
- 出现以下情况都**不能**声称已经取全：游标或页码重复、中间出现空页、某页没有新的 ID、中途失败。按字符串 `note_id` 去重。
- 新请求要检查 `meta.capabilities`（如 `pagination.v1`、`note.filters.v1`）和 `data.applied_filters`，服务端不支持时应明确报失败。

**任务清单里列的三个终止字段**：`has_more` 和 `next_page` 都存在，以 `has_more=false` 为准；`total` 只能参考，不能当终止条件。【官方】

**`note/list` 全账号列表**：游标分页。第一次请求不传 `cursor`，之后传上一页返回的字符串 `cursor`，直到 `has_more=false`。`next_cursor` 是 int64，在 JS 里会丢精度，不推荐用。【官方】

**MCP 实测**：同会话另一代理通过 MCP 分页读完了一个约 1,300 条的库，共 14 页，说明每页可以取到约 100 条，和官方写的 `page_size` 上限 100 一致。【MCP】

## 5. 配额与限流

| 项目 | 内容 | 状态 |
|---|---|---|
| 额度结构 | `read`、`write`、`write_note` 三个桶，各分 daily / monthly，每个周期含 `limit`、`used`、`remaining`、`reset_at`（Unix 秒，按北京时间重置）。图片和网页转笔记同时占 `write` 和 `write_note`；纯文本保存只占 `write` | 【官方】 |
| 速率策略 | `data.rate_limit_policy.rates` 下有 global / read / write / write_note / upload_credential 五项，每项给出 `sustained_rate_per_second` 和 `burst`。文档要求“以实际响应为准”，没有写固定数字 | 【官方】 |
| 计量主体 | 个人按 UID 共享额度，不按应用或 Key 分别给。普通 API、渠道和云 MCP 共用一个用户预算 | 【官方】（共用部分另见 CLI auth Skill） |
| 非会员额度 | 读 5000/天、5 万/月；写 3000/天、3 万/月；新建笔记 300/天、3000/月；AI 对话 100/天、500/月。会员更高 | 【官方】（`https://www.biji.com/llms.txt`） |
| 本账号当前额度 | 读 20,000/天、200,000/月；写 10,000/天、100,000/月；新建笔记 1,000/天、10,000/月；文件上传 500/天 | 【MCP】（2026-12-07 用 get_quota 实测） |
| 本账号速率 | 全局 10/s（突发 20）；读 5/s（突发 10）；写 2/s（突发 10）；新建笔记 2/s（突发 10）；上传凭证 3/s（突发 6） | 【MCP】 |
| 遇到限流怎么办 | 先看 `error.rate_limit_detail.retry_action`：`retry_same_operation` 表示等待后用原请求、原幂等键重试；`pause_until_reset` 表示等到重置时间；`contact_admin`；`pause`。QPS 超限时按 `retry_after_ms` / `retry_after_seconds` / `Retry-After` 等待；日、月额度用完时按 `reset_at` 等待 | 【官方】 |
| 其他硬性限制 | 每天最多新建 50 个知识库；加入或移出知识库每批最多 20 条 | 【官方】 |

## 6. 错误码【官方】

返回外层统一为 `{ success, data, error, meta, request_id }`。**业务失败也可能是 HTTP 200，必须先检查 `success`。**

| code | HTTP | 含义 | reason |
|---|---|---|---|
| 10000 | 200 | 参数错误，可能带 `field` / `constraint` / `expected_type` | invalid_request |
| 10004 | 200 或 401 | 未授权 / API Key 无效 | — |
| 10201 | 200 | 当前调用要求有效会员（只有接口真的返回这个错误时才引导开通） | not_member |
| 10202 | 200 或 429 | 请求频率超限 | qps_global / qps_bucket |
| 10203 | 200 或 429 | 配额已用尽 | quota_day / quota_month |
| 10500 | 200 | 笔记不存在 | note_not_found |
| 10502 | 200 | 幂等键已用于不同请求（不能原样重试） | idempotency_conflict |
| 10503 | 200 | 同一幂等请求正在处理（稍后可原样重试） | idempotency_in_progress |
| 10504 | 200 | 幂等服务暂不可用（稍后可原样重试） | idempotency_unavailable |
| 30000 | 200 或 5xx | 下游服务调用失败 | — |

- 结构化字段：`reason`、`retryable`、`field`、`constraint`、`expected_type`、`supported_values`、`membership_url`、`rate_limit_detail`、`request_id`。【官方】
- 企业鉴权错误：`enterprise app requires X-Grant-Id header`、`grant is not valid`、`grant expired`、`权限不足，需要以下 scope 之一: xxx`。【官方】
- MCP 实测到的错误：`tags length must be less than 5`、`compact list metadata too large`、`Bad Gateway`。这几条没有出现在官方错误码表里。【MCP】

## 7. 权限 scope 对照【官方】

| scope | 官方说明 | 对应接口（文档里的路径→scope 映射） |
|---|---|---|
| `note.content.read` | 读取笔记列表和详情 | `note/list`、`note/detail`、`note/batch-detail`、`note/marks`、`note/sprout(s)`、`note/task/progress`、`reference/list` |
| `note.topic.read` | 获取知识库内的笔记信息 | `knowledge/notes`、`knowledge/note/list`（旧别名） |
| `topic.read` | 读取知识库列表、详情与统计 | `knowledge/list`、`knowledge/subscribe/list`、`knowledge/directories`、`knowledge/directory/find`、`knowledge/file/capabilities`、`topic/list`（旧别名） |
| `note.recall.read` | 全部笔记内容的语义召回 | `recall` |
| `note.topic.recall.read` | 指定知识库内容的语义召回 | `recall/knowledge` |
| 其他 | `note.content.write`、`note.tag.read/write`、`note.topic.write`、`topic.write`、`note.image.upload`、`note.content.trash`、`note.sharing.write`、`topic.blogger.read`、`topic.live.read/write`、`note.recorder.read`（仅企业） | 略 |

- **读正文需要哪个 scope**：读完整正文的标准做法是调 `note/detail` 或 `note/batch-detail`，两者都要 `note.content.read`。
  - 只用 `note.topic.read` 调 `knowledge/notes` 的旧方式，也能拿到列表里的 `content`。
  - 一旦用了 `page_size`，列表就不返回正文，读正文还是要 `note.content.read`。【官方】
- 分段读取（outline/section）所需的 scope 不在官方映射表里。【未确认】
- 用户 OAuth 授权页的前端代码里还出现了一个 `xiaobu.chat`（使用 AI 助理）scope，官方 scope 表里没有。【未确认】（只在前端代码里看到）

## 8. 与已有内部说明的差异

对照对象是 `docs/jib/codex-handoff.md`、`docs/jib/getnote-capability-check.md` 和本任务单里的口径。仓库里没有找到单独标注为“小步提供”的说明文件，所以“小步说明”的原文没有直接核对。【未确认】

| 内部说法 | 核实结果 |
|---|---|
| 接口路径“从 CLI 1.13.0 提取” | 大部分已由官方文档确认。`note/outline`、`note/section` 只在 CLI 里有，官方文档未收录 |
| “笔记详情 `/note/...`” | 官方路径是 `GET /resource/note/detail?id=`，批量是 `POST /resource/note/batch-detail` |
| `knowledge/notes` 参数 topic_id / page / page_size | 三个参数都存在。但传 `page_size` 会改变返回内容（不再带正文、改用 `pagination` 对象），内部文档没写这一点 |
| 分页看 has_more / next_page / total | `has_more` 是终止条件；新契约下 `next_page` 在 `data.pagination` 里面；`total` 只是兼容计数，不能当终止条件 |
| 鉴权用 `GETNOTE_API_KEY`、`GETNOTE_CLIENT_ID` | 环境变量名只是 CLI 的约定。REST 请求头是 `Authorization` 和 `X-Client-ID` |
| “API 权限按功能（读/写/召回）划分，待官方确认” | 已确认：按功能细分 scope。官方没有“按知识库授权的凭证”。企业 OAuth 的 scope 也是功能级。前端控制台有按库生成 token 的迹象，但文档没写。【未确认】 |
| 账号级召回会跨库，禁用 | 官方确认就是“全部笔记内容”范围，没有按库参数，结论成立。而且结果里还可能有 FILE / BLOGGER / LIVE / URL / DEDAO 类内容 |
| 额度（读 20,000/天等） | 这是会员档的实测值。官方给出的非会员档更低（读 5000/天）。官方要求以 `get_quota` 返回为准，不要写死 |
| 限流（全局 10/s 等） | 官方没有固定数字，以 `rate_limit_policy` 实时返回为准；内部记录的数字只能算一次实测快照 |
| “没有 AI 对话接口” | 官方资源接口里确实没有对话端点。`ai_chat` 额度对应飞书、微信等渠道里的“小步”聊天 |

## 9. 当前环境接入现状

- 本会话通过**得到大脑 MCP 连接器**接入（OAuth 授权，由连接器托管）。数据读取由另一个代理负责，本代理没有调用任何 MCP 工具。
- 当前环境**没有 REST 凭据**：没有配置 API Key、Client ID 或 Grant ID。本代理也没有去找、没有读取任何凭据。
- 当前环境**没有安装 CLI**。为了核验，本代理只下载并解压了 npm 包（`@getnote/cli` 1.13.0，2026-12-07 发布）来阅读，没有执行其中任何代码，解压位置是临时目录，没有进仓库。
- 因此本报告没有做过任何 REST 实测。凡是标【官方】的，都只代表文档这么写。

## 10. 给 Jason 的本地配置建议

1. **凭据只放本机**。API Key 和 Client ID 放进系统的安全凭据管理器（macOS 钥匙串、Windows 凭据管理器、Linux secret-tool / pass），或者放进 shell 的环境变量（`GETNOTE_API_KEY`、`GETNOTE_CLIENT_ID`）。不要写进仓库、`.env` 提交、任务单、日志，也不要在 AI 对话里粘贴。
2. 仓库里只放 `.env.example` 占位。本地 `.env` 和存知识库 ID 的配置文件都要列进 `.gitignore`。
3. 只用 CLI 的话，优先 `getnote auth login` 浏览器授权（凭据保存在 `~/.getnote/config.json`）。注意这个文件的权限，不要同步到网盘。
4. API Key 等同账号凭证，有读写权限。最好单独建一个“个人开发”应用专门给自动化用，出问题时直接删 Key 重建。官方没有说明个人 Key 能不能限制 scope，所以不要指望靠 scope 限权。
5. 代码层的库范围限制（对应模块 12）：只调用 `recall/knowledge` 并固定传指定 `topic_id`；**禁止调用 `/resource/recall`**。
6. 全文备份的做法：用 `knowledge/notes` 列出 ID（建议 `page_size` 用 50–100，翻页到 `has_more=false`），再用 `batch-detail` 每批不超过 20 条读正文。处理好 `pending_ids` 和 `deferred_budget`，超长笔记改用 outline/section 分段读。遇到限流时遵守 `retry_action`。

## 11. 来源

- 官方开放平台（含开发文档）：https://www.biji.com/openapi 。正文在前端分块 `https://imgcdn.umiwi.com/fe-static/prod/home/js/5201.549dfe80.chunk.mjs` 中，2026-12-08 抓取，sha256 前缀 `dc86e69ccf163759`。关键段落：个人接入指南、企业接入指南（含 scope 表）、配额、配额与错误、`knowledge-notes`、`note-batch-detail`、`recall-global`、`recall-knowledge`，以及路径→scope 映射表。
- 官方 llms.txt：https://www.biji.com/llms.txt （Base URL、请求头、非会员额度）
- npm 包：https://registry.npmjs.org/@getnote/cli （1.13.0；README 指向官方开放平台；源码仓库 `iswalle/getnote-cli`，本会话没有 GitHub 访问权限，未能读取）
- CLI 证据（tarball 内的文件）：
  - `package/skills/getnote-kb/SKILL.md` L65–67、L78–81、L127（知识库笔记分页、`page-size`、列表不含正文）
  - `package/skills/getnote-note/SKILL.md` L132–148、L219–220（批量详情预算、outline/section、UTF-16 offset）
  - `package/skills/getnote-search/SKILL.md` L96–98（全局搜索与 `--kb` 限库）
  - `package/skills/getnote-auth/SKILL.md` L12、L81–85（额度共享、`rate_limit_detail`）
  - `package/prebuilt/linux-amd64/getnote` 是二进制文件，用 `strings -t d` 定位：`/resource/note/outline` 和 `/resource/note/section` 约在字节偏移 4859848；`/resource/knowledge/notes` 约 4866800；`/resource/recall` 约 4840072
- 内部实测：`docs/jib/getnote-capability-check.md`（2026-12-07）、`docs/jib/core002/verification-report.md`（2026-12-08）
