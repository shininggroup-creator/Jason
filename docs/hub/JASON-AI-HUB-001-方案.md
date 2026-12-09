# JASON-AI-HUB-001 跨 AI 共享中心：权限检查与最低成本方案

负责：Claude ｜ 状态：待 Jason 批准 ｜ 日期：2026-12-09
本轮只做第一阶段（检查权限、提交方案）。未创建仓库，未写入任何共享目录，未改房地产系统、侦察大脑、得到大脑。

## 1. 结论

1. **建议新建一个小型私人仓库 `Jason-AI-Hub` 作为共享中心**（GitHub 私人仓库免费，不新增付费 API）。需 Jason 明确批准后才创建。
2. 现有空间都不适合直接复用（见第 2 节）：公开仓库 `Jason` 不能放业务反馈；`jason-hq` 体积约 2.2 GB、有 14 个其他项目分支，每个 AI 每次读取都要拉大仓库，且共享给 ChatGPT/Codex 会顺带暴露其他内容；`Jason-Property-Private` 是房地产系统，按要求不碰。
3. 能直接读写 GitHub 的只有 Claude 和 Codex。ChatGPT 需 Jason 在 ChatGPT 里授权 GitHub 连接器（只读）。DeepSeek 没有直接读写仓库的合法通道，只能由 Claude 通过现有 API（`tools/ai/ask.py`）代调用并代写，来源标为 `deepseek-api`。**Dot 是什么工具、有哪些插件，本次无法确认，需 Jason 说明。**

## 2. 权限检查结果（本会话实测）

| 项目 | 结果 | 依据 |
|---|---|---|
| 公开仓库 `shininggroup-creator/Jason` | Claude 可读写 | 本会话已克隆，历史 PR 由 Claude 推送 |
| 私人仓库 `jason-hq` | 可读、可申请推送 | `list_repos` 显示 private、can_push；只读克隆 main 仅 README + `.claude/settings.json`，描述“这是一个建筑师的成长之路”，仓库体积约 2.2 GB，14 个分支（如 `claude/petdesk-framework-spike`） |
| 私人仓库 `Jason-Property-Private` | 有推送权限，**未打开** | 房地产系统，按任务要求不碰 |
| 新建私人仓库 | 技术上可行 | 本会话可在 Jason 账户下创建 private 仓库，但须 Jason 批准 |
| 已连接的其他空间 | Google Drive / Docs / Sheets、Microsoft 365（SharePoint）、Gmail、得到大脑 | 可作备选；但 Codex 只能用 GitHub，故不选作主空间。得到大脑禁止写入正式知识库 |
| DeepSeek API | 通过代理可用（2026-12-07 实测） | `docs/ai-team-api.md` |
| ChatGPT / Gemini / Kimi API | 余额为 0 或暂停 | 同上；本方案不依赖它们的 API |

未确认：ChatGPT 账户是否已开 GitHub 连接器；Codex 云端环境已连哪些仓库；Dot 的接入方式。这三项只能在对应平台里由 Jason 查看或操作。

## 3. 三个选项

| 选项 | 费用 | 优点 | 缺点 | 建议 |
|---|---|---|---|---|
| A 新建私人 `Jason-AI-Hub` | 0 | 干净、小、只放共享内容，可单独授权给 ChatGPT/Codex | 需批准创建，需在 ChatGPT、Codex 里各授权一次 | **推荐** |
| B 复用 `jason-hq` | 0 | 已存在 | 2.2 GB，读取慢、费流量；混有其他项目；用途不同 | 不推荐 |
| C 放在公开 `Jason` 的 `hub/` | 0 | 立即可用，ChatGPT/DeepSeek 网页版都能读公开链接 | 公开，业务反馈和研究会外泄 | 只用于无敏感内容的连接测试 |

## 4. 最小共享机制（批准后在 Hub 仓库建立）

```
README.md          规则一页（每个 AI 开工先读）
inbox/to-<ai>/     发给某 AI 的任务，一个任务一个文件
research/<ai>/     研究成果
experiments/<ai>/  实验结果
feedback/<ai>/     业务反馈
experiences/candidate/<ai>/   候选经验（只能放这里）
tasks/             任务状态，一个任务一个文件，只由负责人改状态
decisions/         Jason 的审批与决策（只有 Jason 或经 Jason 口头授权的 Claude 写）
logs/<ai>/YYYY-MM-DD.md       各 AI 自己的进度
```
`<ai>` 取值：`claude`、`chatgpt`、`codex`、`dot`、`deepseek`。

防冲突规则：每个 AI 只写自己名字的目录；给别人派任务是在 `inbox/to-<对方>/` 新建文件，不改已有文件；新增文件永不冲突。

正式经验不进 Hub：Hub 只有 `experiences/candidate/`。转正须 Jason 在 `decisions/` 写批准记录，再由负责人迁到正式库（不在本轮范围）。

### 统一编号与文件头
编号：`<类型>-YYYYMMDD-<ai>-<序号>`，类型 T 任务、R 研究、E 实验、F 反馈、X 候选经验、D 决策。例：`R-20261209-dot-01`。

每个成果文件开头固定 8 行，其他 AI 只读这部分即可：
```
编号: R-20261209-dot-01
任务: T-20261209-claude-01
版本: v1
来源: dot（模型/工具）, 2026-12-09
验证状态: 未验证 | 交叉验证(由谁) | Jason确认
负责人: dot
摘要: 三行以内结论
未确认: 一行
```
更正：新建 `...-01-v2.md`，旧版保留不删，v2 文件头写“替代 v1，原因：…”。

## 5. 连接验证计划（第三阶段，批准后执行）

测试文件只写 `hub-test: <AI名> <时间> 随机码`，无任何敏感内容。每一对都要求“甲写入 → 乙读出同一随机码”。

| AI | 读写方式 | 需要 Jason 做的事 | 能否双向 |
|---|---|---|---|
| Claude | 本云端会话直接 git 读写 | 无（批准创建即可） | 能 |
| Codex | Codex 云端环境连接 GitHub 仓库，提交 PR 或推分支 | 在 Codex 设置里把 `Jason-AI-Hub` 加入环境 | 能 |
| ChatGPT | ChatGPT 的 GitHub 连接器 | 在 ChatGPT 设置中授权该私人仓库 | 只读（写入需经 Codex 或 Claude 代写） |
| Dot | 待确认 | 说明 Dot 是什么、是否可在 Codex 环境或插件里访问 GitHub | 未知 |
| DeepSeek | Claude 用 `ask.py` 调 DeepSeek API，把原文写进 `research/deepseek/` | 无 | 由 Claude 代读代写；DeepSeek 本身不直接接触仓库 |

验收标准：每一行都有实际写入的提交记录和另一方读出的随机码截图或回复原文，不凭推断。

## 6. 自动共享规则（第四阶段草案）

1. 每个 AI 完成一轮任务：成果写入自己目录 + 在 `tasks/` 更新状态 + `logs/<ai>/` 追加一行。
2. 开始新任务前：只读 `inbox/to-<自己>/`、相关 `tasks/` 文件、相关成果的 8 行文件头；需要细节再读全文。
3. 可选通知（零新增费用）：Claude Code 定时任务每天一次扫描各 `inbox/`，生成一份 `logs/claude/` 摘要；或用 GitHub Actions 免费额度在新文件进入 `inbox/` 时打标签。均需 Jason 另行批准。
4. DeepSeek 调用按次付费（现有 API 余额）：单次简短问答照常；批量调用先报预算。

## 7. 需要 Jason 决定

1. 是否批准新建私人仓库 `Jason-AI-Hub`（选项 A）？或改用 B / C？
2. Dot 是哪个工具，目前通过什么方式工作？
3. 批准后，请在 ChatGPT（GitHub 连接器）和 Codex（环境仓库）里各授权一次该仓库。
