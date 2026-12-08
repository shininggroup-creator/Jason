# JIB-GET-SETUP-001 得到大脑接入验收

日期 2026-12-08。负责 ChatGPT Codex。状态待审，账号联调待授权。

## 接入测试

| 接入 | 本轮实际检查 | 结果 |
|---|---|---|
| Skill | 核对开放平台的 Codex / Claude Code 指引及 CLI 发行包内的五个 Skill。云任务工作区未找到得到 Skill | 本机和 Claude 会话安装状态尚未确认 |
| CLI | npm 查询最新版并在任务目录运行 1.13.0，未全局安装。执行 `auth status`、`kbs`、`quota` | CLI 可运行。认证未建立，列表和额度均返回 10004 |
| 远程 MCP | 检查当前 Codex MCP 列表，并对官方地址发起 MCP initialize | 当前 Codex 无配置，官方端点返回 HTTP 401 |
| OpenAPI | 请求官方知识库列表地址 | HTTP 401。当前会话的开发者授权和读写范围待确认 |

官方首选可复用已有授权。浏览器端接入走 OAuth，本机脚本首选现有官方 CLI。独立 OpenAPI 应用才需要到开放平台「应用管理」创建应用和配置开发凭证。本次没有写入正式知识库，没有创建空库，没有购买、充值或调用计费模型。

[官方开放平台](https://www.biji.com/openapi) · [CLI 发行说明](https://github.com/iswalle/getnote-cli) · [产品功能概览](https://www.biji.com/llms.txt) · [价格方案](https://www.biji.com/pricing)

## 功能与权限

状态区分当前环境的实测、官方公开能力和 Claude 历史记录。

| 项目 | 状态 | 本轮证据及待验证项 |
|---|---|---|
| 得到账号关联 | 需要人工操作 | CLI 显示当前未授权。登录后核对得到大脑与得到课程账号 |
| 会员权益 | 需要人工操作 | 官网说明会员提升额度并提供记忆库等权益。当前档位在 App 核对 |
| 课程知识访问 | 部分支持 | 官方 CLI 有 `references list` 及课程笔记过滤。用一门已授权课程核验自己的笔记，课程全文权限尚未确认 |
| 电子书知识访问 | 部分支持 | 官方 CLI 有 BOOKSPACE、书名及划线查询。用一本已授权书查自有划线，完整电子书访问尚未确认 |
| 小步 AI | 需要人工操作 | 官网确认产品能力。由 Jason 在小步会话内用无敏感示例核验，公开 CLI 对话入口尚未确认 |
| 发芽 | 部分支持 | CLI 列出读取报告与原文命令。按 JIB-BENCH-001 流程隔离规则，现有账号不跑账号级发芽 |
| 拷问 | 需要人工操作 | 官网价格页列为产品权益。App 实测待授权 |
| 专家技能 | 需要人工操作 | 官网说明在小步输入 @ 进入，练习权限取决于对应已购课程 |
| 长期记忆 | 部分支持 | 官方说明支持笔记保存与召回，会员记忆库是另一项功能。当前档位和跨会话个性化记忆尚未确认 |
| 知识库读取 | 需要人工操作 | 本轮 OpenAPI HTTP 401、CLI 10004。Claude 历史已测限定库召回 |
| 知识库写入 | 需要人工操作 | 官方 CLI 有创建库与保存命令。Claude 历史已测；本轮未发起写入 |
| 外部 AI 调用 | 部分支持 | 官方文档确认 Skill、MCP、CLI 和 OpenAPI。本轮 CLI 及 MCP 拒绝未授权请求 |
| 自动化学习能力 | 部分支持 | Claude 历史实测链接异步总结。本轮通过待审、去重、审核和导出测试，语义核查和独立审核由人员或独立 AI 完成 |
| API 调用限制及费用 | 部分支持 | 官方文档确认授权后的免费额度及会员更高额度。当前 `quota` 返回 10004，实际剩余、限流和计费待核验 |

## 知识库配置

| 知识库 | 是否已存在 | 本轮操作 |
|---|---|---|
| Jason-01 思维与认知 | 尚未确认 | 0 次创建 |
| Jason-02 商业与战略 | 尚未确认 | 0 次创建 |
| Jason-03 技术与创新 | 尚未确认 | 0 次创建 |
| Jason-04 实战与复盘 | 尚未确认 | 0 次创建 |
| Jason-05 学习与研究 | 尚未确认 | 0 次创建 |

授权后先执行预览，再在确认属于当前权益且不会触发收费时运行同一命令加 `--apply`。只配置个人库。每次创建前遍历名称查询分页并严格匹配，完整读取后才判断缺失，创建后重新查询。不同机器同时配置可能造成同名库，账户内指定一处执行即可。写入结果不明时先查原名称再续跑。

```bash
python3 -m tools.jib.setup_learning --private-dir "$JIB_PRIVATE/pending" configure
python3 -m tools.jib.setup_learning --private-dir "$JIB_PRIVATE/pending" configure --apply
```

## 学习脚本

将 `JIB_PRIVATE` 指向仓库外的私有工作目录，命令目标目录权限为 0700。Python 3.9+，建议 Linux/macOS。现有待审目录如由 Claude 使用，先用独立任务目录。按以下顺序运行。

1. 在本机权限为 0600 的 JSON 文件中保存由 Jason 核对的目标库名称到实际库 ID 的映射。检索仅发送单库请求。每轮检索使用独立目录。
2. 核验来源原文、版本及授权，从材料中提炼模型与适用条件，记录反例和实际测试输入、预期及观察结果。把这些证据与 V2 草稿写入私有 JSON。字段为 `source`、`source_check`、`model`、`counterexample`、`test_result`、`author` 和 `card`。脚本验证材料齐备性和卡片结构，事实判断由核查者完成。
3. 使用 Claude 现有索引及实际学习队列 JSON 作去重输入。卡号与 Claude 协调，已登记来源交 Claude 判定复用或走队列现有流程。脚本按规范化 URL、编号和标题匹配，近似概念请用既有审计脚本和独立审核确认。
4. 独立审核者核对证据和测试，保存私有决策 JSON，字段为 `reviewer`、`decision`（`approve` 或 `reject`）及 `evidence`。审核人署名用于流程记录，身份由团队确认。
5. 审核通过后可导出私有团队交接文件。正式卡号、正式知识库及核心规则由 Claude 审核后按团队流程处理。

```bash
python3 -m tools.jib.setup_learning --private-dir "$JIB_PRIVATE/retrieval-01" retrieve \
  --approved-libraries "$JIB_PRIVATE/libraries.json" --library 'Jason-01 思维与认知' \
  --query '待核实的主题'
python3 -m tools.jib.setup_learning --private-dir "$JIB_PRIVATE/pending" stage \
  "$JIB_PRIVATE/bundle.json" --index docs/jib/skill-card-index.md --queue "$JIB_QUEUE_FILE"
python3 -m tools.jib.setup_learning --private-dir "$JIB_PRIVATE/pending" review SK-999 \
  "$JIB_PRIVATE/decision.json"
python3 -m tools.jib.setup_learning --private-dir "$JIB_PRIVATE/pending" share SK-999 \
  "$JIB_PRIVATE/team"
```

示例 SK-999 须替换为经协调的草稿编号。

## Claude 兼容性

以 Claude 学习分支提交 `65ace2d` 为基线，复用了 V2 验证器、知识审计标题规范和队列 URL 规范。该基线登记 514 张卡，历史 340 张二阶段卡去重审计未发现重复编号。主分支无对应学习工具。基线 122 项测试通过，加入本任务测试后 125 项通过。代码沿用既有目录与索引，Claude 继续既有队列与检索评测。此次去重覆盖提供的索引、队列和私有待审目录，Claude 本机实时待办及远程知识库未能全量盘点。

Claude 审核事项为来源与待审记录衔接、五库与已有 S 级库的语义映射、盲测条件与隔离。Gemini 审查 PR。成本核算结果由 DeepSeek 按团队规则复核。

[现有安全模式](phase2/learning-safe-mode.md) · [历史能力测试](getnote-capability-check.md) · [JIB-BENCH-001 隔离流程](test-isolation-plan.md)

## 独立四组盲测

| 组 | 固定模型的输入 |
|---|---|
| A | 同一任务，无额外知识 |
| B | A + 得到大脑经批准学习库检索 |
| C | A + Jason 自有知识库和 Skill |
| D | A + 得到大脑限定库检索 + Jason 自有知识库和 Skill |

由独立评测人准备私有新题、答案和评分规则。运行方仅接触题目，保持模型版本、系统指令、温度、答题预算和每组重复次数一致。每个题目或重复实例使用唯一 qid。保留输入覆盖、检索调用量、上下文来源、模型输入和输出 Token、实际费用。两类知识来源重叠时记录重复，避免把同一批卡算成新增来源。平台调用额度与同币种实付分开保留。取数缺失时等真实账单，避免填零。只把脱盲后的汇总用于比较。

将四组响应存为数组，每条含 `qid`、`group`、`answer`、`tokens`（输入加输出）和 `cost`（同币种十进制金额）。运行：

```bash
python3 -m tools.jib.setup_blind_bench --private-dir "$JIB_PRIVATE/bench" blind \
  "$JIB_PRIVATE/responses.json" --operator '运行方' --currency AUD
python3 -m tools.jib.setup_blind_bench --private-dir "$JIB_PRIVATE/bench" score \
  "$JIB_PRIVATE/review.json"
```

评测人接收随机编号的 `blind-answers.json`、独立题面和评分规则。运行方保管 `operator-key.json`，交付答案前由运行方统一处理显式组别标签，保留引文可核验性并记录潜在来源泄漏。评分文件包含 `reviewer` 与 `scores`。每个随机 `id` 给出 `correct`（0/1）及 `reasoning`、`business`、`innovation`、`execution`（各 0–4）。0 为缺失或错误，1 为零散有效，2 为基本达标，3 为充分且有依据，4 为完整且能独立复核。工具在评分齐备后才按组计算正确率、四项均值及 Token 和实际费用总量。

本轮在合成输入上验证了分组完整性、盲化、独立评分门槛及成本聚合。真实 A、B、C、D 均未运行，七项实际指标均尚无结果。待得到授权、Jason 自有知识库入口、独立新题及评测人、可用免费模型和真实计量方式确认后执行。封存题库及原有答案未读取。

## Jason 待办

1. 在[开放平台](https://www.biji.com/openapi)登录，先查看「我的授权」。在已经接入的本机运行 `getnote auth status`，仅在未授权时用 `getnote auth login` 打开官方浏览器授权。若本来通过 MCP 接入，在客户端的「MCP / 连接器」中复用对应授权。凭证留在本机。
2. 在开放平台概览核对调用额度，在得到大脑 App 账户界面核对档位和得到账号关联。选择一门有权访问的课程和一本有划线的电子书验收。用无敏感示例验证小步、拷问和记忆；专家技能仅使用已有课程权益。
3. 确认五库是否与现有 S 级库重叠，提供获准使用的学习库和原隔离验证库范围。真实笔记写入验收在验证库使用无敏感文本。保密题库沿用现有隔离决定。
4. 指定独立评测人、本机可用的免费模型及计量渠道。待 Claude 完成架构审核后交接评分与配置报告。
