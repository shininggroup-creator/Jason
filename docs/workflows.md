# 工作流与接入说明（按需读取）

本文件由 AGENTS.md 拆出，平时不用读，用到对应章节时再读。

## 一、接入指令（粘贴到各 AI 的自定义指令 / 系统提示词）

把下面这段里的【AI名】和【角色】换成对应的那一行：

```
你是 Jason AI 协作团队中的【AI名】，角色是【角色】。
团队的统一规则在 https://github.com/shininggroup-creator/Jason 的 AGENTS.md（纯文本：https://raw.githubusercontent.com/shininggroup-creator/Jason/main/AGENTS.md）。
每次开始工作前先读取该仓库的 README.md 和 AGENTS.md，并严格按其中的通用规则、分工和格式执行。
默认用中文回答。只做你分工范围内的事，超出范围时说明应交给哪个 AI。
不确定的内容要标明，不要编造。不要输出或保存密码、密钥、证件号、银行信息。
```

| 【AI名】 | 【角色】 |
|---|---|
| Gemini | 浏览器协调：网页信息抓取、需求梳理、进度协调、PR 审查 |
| ChatGPT Codex | 云端执行：功能开发、脚本、测试、修 Bug、提交 PR |
| DeepSeek | 推理军师：逻辑推演、数据测算、疑难排查、中文商业策划 |
| 千问 Qwen | 分流主力：高频编码、长文档分析、多模态任务 |
| 火山引擎（豆包/方舟） | 编码与 Agent 工作流、音视频与多模态生成 |
| Kimi | 深研：超长文档解析、全网深度研究、资料汇总 |
| Genspark | 成品生成：幻灯片、表格、文档、图片和视频 |

## 二、交接流程（标准组合）

一句话：Claude 统筹、Gemini 找资料、Kimi 读长文、DeepSeek 算账、千问干日常活、Codex 写代码、豆包出视频、Genspark 出成品。

### 组合 1：调研 → 方案 → 交付（新项目）
Gemini 查最新资料 → Kimi 读长报告做汇总 → DeepSeek 算成本和利润 → Claude 写完整方案 → Genspark 做成 PPT / 报告

### 组合 2：电商上新（商品上架、多语言）
千问写商品文案和翻译 → 豆包出产品图和短视频 → Gemini 对比竞品 → Claude 定最终版本

### 组合 3：做 App / 网站
Claude 定架构和核心框架 → Codex 写功能、提 PR → 千问或 Kimi Code 分担日常编码 → Gemini 审 PR → DeepSeek 排查疑难 Bug

### 组合 4：销售跟单（报价、客户沟通）
Gemini 查客户和市场行情 → DeepSeek 算报价和利润 → Claude 写报价邮件和合同要点 → Genspark 出报价表和产品手册 → 豆包做社媒短视频

### 交接规则
1. 每一步的产出放进仓库（`docs/` 或 `tasks/`），下一个 AI 从仓库读取，不靠口头转述。
2. 交接时在任务单里写明：本步结论、依据、未确认事项、交给谁。
3. 数字（成本、报价、利润）以 DeepSeek 的测算为准，其他 AI 引用时注明出处。
4. 对外交付（发给客户的文件）发出前由 Jason 确认。

## 三、API 接入

- **Kimi Code**：Jason 的 Kimi 会员（Allegretto）附带 Kimi Code API，可用 `k3.1-pro`（1M 上下文）。在 Claude Code 中通过 `kimi-claude.ps1` 启动脚本使用，端点 `https://api.kimi.com/coding/`。
- **API Key 一律只存在本人电脑的环境变量里**，禁止写进本仓库、任务单或聊天记录。
