# 得到大脑能力实测报告（2026-12-07，Claude）

结论先行：得到大脑开放平台（MCP / API / CLI）可用于**抓取网页 + 自动 AI 总结 + 保存 + 知识库管理 + 限定知识库检索**；**不提供 AI 对话 / 自定义学习指令接口**。经 Jason 确认，学习工程采用**混合方案**：得到大脑负责抓取与总结，Claude 负责选材、技能卡提炼、质量审核与检索验证。

## 一、实测可用（已真实调用）

| 能力 | 接口（MCP 工具名） | 实测结果 |
|---|---|---|
| 提交网页并由得到大脑抓取、生成 AI 总结 | `save_note`(note_type=link) + `get_note_task_progress` | 异步，单条 2–20 秒完成 |
| 读取总结 / 原文 | `get_note` / `batch_get_notes` / `get_note_outline` / `read_note_section` | compact 模式单次响应上限约 18KB，长笔记需分段读 |
| 保存 / 修改纯文本笔记（技能卡） | `save_note`(plain_text) / `update_note` | 正常；每条笔记标签最多 4 个 |
| 知识库管理 | `create_topic` / `batch_add_notes_to_topic` / `remove_note_from_topic` / `add_note_tags` | 正常 |
| 限定知识库检索 | `search_knowledge_base` | 正常，语义检索，支持中英文 |
| 账号级检索 | `search_account_content` | **会跨知识库返回结果**（见隔离报告） |
| 额度查询 | `get_quota` | 正常 |

## 二、不支持 / 未开放

| 能力 | 结论 | 依据 |
|---|---|---|
| 向得到大脑 AI 发送自定义学习指令、多轮对话 | **开放平台未提供** | MCP 工具列表无此类工具；官方 CLI `@getnote/cli` 1.13.0 程序内全部接口地址中无对话接口，`ai_chat` 仅出现在额度字段；网页版的对话接口属于站内私有接口（需浏览器登录态），不在授权范围内，**不使用** |
| 指定学习目标的深度总结 | 不支持 | 链接总结为固定格式，无法传入学习要求 |
| 知识库级权限 / 按知识库授权的凭证 | 未发现 | API 权限按功能（读/写/召回）划分（第三方文档所述，待官方确认） |
| 云端上传文件字节 | 不支持 | 文件上传须在用户本机用 `getnote upload` 完成 |
| 套餐名称、存储容量 | API 不返回 | 待 Jason 在 App 内查看 |

## 三、额度与限流（`get_quota` 实测）

| 项目 | 日上限 | 月上限 |
|---|---|---|
| 读取 read | 20,000 | 200,000 |
| 写入 write | 10,000 | 100,000 |
| 新建笔记 write_note | 1,000 | 10,000 |
| AI 对话 ai_chat（开放平台无调用入口） | 500 | 2,000 |
| 文件上传 | 500 | — |

限流（令牌桶）：全局 10 次/秒（突发 20）；读 5 次/秒；写 2 次/秒；上传凭证 3 次/秒。
文件格式：pdf（≤200MB、≤5000 页）、doc/docx/ppt/pptx/xlsx/csv（≤200MB）、html/htm/txt/md（≤10MB）、jpg/png（≤8MB）。

## 四、已观察到的错误类型（供 Codex 处理）

| 类型 | 表现 | 处理 |
|---|---|---|
| 反爬拦截 | 任务显示 success，但总结内容是"安全验证页" | 低质量检测 → 隔离，换来源或本地上传 PDF |
| 404 | 任务 success，总结为"页面未找到" | 提交前做链接有效性检测 |
| 仅目录页 | 抓到导航/目录，正文缺失 | 改提交具体章节 URL |
| 标签超限 | `tags length must be less than 5` | 校验标签数 ≤4 |
| compact 列表过大 | `compact list metadata too large` | 减小 page_size 重试 |
| 网关错误 | `Bad Gateway`，结果未知 | 先查状态再决定是否重试，避免重复写入 |
| 批量读超预算 | `deferred_budget` | 改用 outline / section 分段读 |

**关键教训：任务状态 success ≠ 抓取成功，必须读取总结内容判断。**

## 五、混合方案分工

| 环节 | 执行者 |
|---|---|
| 选材、来源核查、链接验证 | Claude（链接验证脚本待 Codex 开发） |
| 抓取全文 + 生成资料总结 | 得到大脑 |
| 总结质量审核、失败隔离 | Claude（低质量检测脚本待 Codex 开发） |
| 技能卡提炼（SK 格式） | Claude |
| 检索验证、额度记录 | Claude（自动化待 Codex 开发） |
| 数字测算核查 | DeepSeek |

可选优化（需 Jason 批准费用）：由 Kimi / DeepSeek 等按量计费接口基于得到大脑总结起草技能卡，Claude 只抽查；或向得到大脑官方询问开放 AI 对话接口的计划。
