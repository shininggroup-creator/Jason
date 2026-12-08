# Codex 技术交接：JIB 学习工程自动化工具

交接人：Claude（架构审核）｜ 接收：ChatGPT Codex（开发、测试、PR）｜ 日期：2026-12-07
**本文件已脱敏：不含任何 API Key、Client ID、Cookie、笔记 ID、知识库 ID 或保密测试内容。**

## 一、接入方式（不要把凭证写进代码或仓库）

- 首选官方 CLI：`npm i -g @getnote/cli`（实测版本 1.13.0），本机运行 `getnote auth login` 浏览器授权，机器调用加 `-o json`。
- 或直接调开放平台 REST：`/open/api/v1/...`，凭证只从**本机环境变量**读取（如 `GETNOTE_API_KEY`、`GETNOTE_CLIENT_ID`），仓库里只放 `.env.example` 占位。
- 知识库 ID 等账号配置放本地配置文件，加入 `.gitignore`。

## 二、主要接口（从官方 CLI 1.13.0 提取，参数以 CLI `--help` 为准）

| 用途 | 接口路径 | 对应 MCP 工具 |
|---|---|---|
| 新建笔记（文本 / 链接） | `/open/api/v1/resource/note/save` | save_note |
| 链接处理进度 | `/open/api/v1/resource/note/task/progress` | get_note_task_progress |
| 笔记详情 / 批量详情 | `/open/api/v1/resource/note/...` 及 `/note/batch-detail` | get_note / batch_get_notes |
| 分段读取 | `/open/api/v1/resource/note/section` | read_note_section |
| 更新 / 删除笔记 | `/note/update`、`/note/delete` | update_note / delete_note（删除须 Jason 确认） |
| 标签 | `/note/tags/add` | add_note_tags |
| 知识库列表 / 创建 / 笔记列表 | `/knowledge/list`、`/knowledge/create`、`/knowledge/notes` | list_knowledge_bases 等 |
| 加入 / 移出知识库 | `/knowledge/note/batch-add`、`/knowledge/note/remove` | batch_add_notes_to_topic / remove_note_from_topic |
| 知识库内语义召回 | `/open/api/v1/resource/recall/knowledge` | search_knowledge_base |
| 账号级召回（**禁用**，会跨库） | `/open/api/v1/resource/recall` | search_account_content |
| 文件上传凭证 | `/knowledge/file/upload_token` 等 | — |
| 额度 | CLI `getnote quota -o json` | get_quota |

**没有 AI 对话接口。** 学习流程只能用"链接 → 得到大脑自动总结"。

## 三、额度与限流（实测）

令牌桶：全局 10/s（突发 20）；读 5/s（10）；写 2/s（10）；新建笔记 2/s（10）；上传凭证 3/s（6）。
日额度：读 20,000 / 写 10,000 / 新建笔记 1,000 / 文件上传 500。月额度：读 200,000 / 写 100,000 / 新建笔记 10,000。
服务端会返回 `rate_limit_detail`、`retry_action` 和等待提示，必须遵守。新建笔记重试时复用同一个 `client_request_id`，防止重复创建。

## 四、实测错误类型

见 `docs/jib/getnote-capability-check.md` 第四节。最重要的一条：**链接任务状态 success 不代表抓到了正文**，必须检查总结内容。

## 五、技能卡格式（验证器以此为准）

```
英文名：<English name>｜英文检索词：<kw1>; <kw2>; ...（≥5 个）
类型：...｜来源：<作者/机构《标题》(年份/版本)>，得到大脑笔记 <资料笔记ID>｜提炼：<AI名>｜核对状态：...｜可信度：...
【什么时候用】
【需要的输入】（可选）
【步骤 / 执行方法】（必须有编号步骤）
【预期输出】
【典型案例】（可选）
【常见错误】
【边界】（必须）
【相关技能卡】
【自测题】（必须，含参考答案）
```
标题：`【技能卡 SK-0xx】<中文名> | <English name>`；标签 ≤4 个：`技能卡`、`SK-0xx`、领域、`Batch-0x`。

## 六、开发模块（按优先级）与验收标准

| # | 模块 | 验收标准 |
|---|---|---|
| 1 | 链接有效性检测 | 输入 URL 列表，输出状态码、最终跳转地址、标题；识别 403/404/超时/反爬页 |
| 2 | 资料自动去重 | 按规范化 URL 和标题与学习库已有笔记比对，命中则跳过并记录 |
| 3 | 批量学习队列 | 以 `docs/jib/learning-queue.md` 或 JSON/CSV 为输入，按限流提交，记录 task_id |
| 4 | 失败重试 | 区分可重试（网关错误、限流）与不可重试（404、反爬）；重试前先查原任务状态 |
| 5 | 断点续学 | 进度文件本地保存，中断后从未完成项继续，不重复提交 |
| 6 | 技能卡格式验证 | 按第五节逐项检查，输出缺失项清单 |
| 7 | 中英文检索测试 | 维护"问题 → 期望技能卡"测试集，输出 Top1/Top3 命中率和无关问题误召回率 |
| 8 | 低质量摘要检测 | 识别"安全验证 / 404 / 页面未找到 / 只有导航目录"等总结，自动移出学习库并打标签（不删除） |
| 9 | API 额度监控 | 每批前后调用 quota，记录增量，超过阈值（如日额度 50%）就停止并报警 |
| 10 | 知识冲突检测 | 同一主题技能卡之间关键数字、结论不一致时输出冲突清单，交 Claude 裁决 |
| 11 | 学习进度统计 | 自动生成资料数、成功/失败数、技能卡数、检索命中率、额度消耗 |
| 12 | 知识库访问范围限制 | 代码层只允许调用指定学习库的召回接口，禁止账号级召回 |
| 13 | 八方 AI 接入验收 | 为每个 AI 提供同一组检索问题，记录能否访问、命中结果，形成验收表 |

## 七、约束

- 只做公开、合法资料的处理；遵守各网站 robots 规定和使用条款。
- 不调用任何付费接口；如需付费（如 Firecrawl），先报 Claude 和 Jason 批准。
- 所有删除操作必须由 Jason 确认，脚本里默认只做"移出知识库 + 打标签"。
- 测试只用隔离验证库和无敏感标记，不接触保密测试库。
- 分支 + PR 提交，提交信息格式 `[Codex] 做了什么`，由 Gemini 审 PR、Claude 做架构审核。
