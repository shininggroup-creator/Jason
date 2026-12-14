# AGENTS.md：Jason AI 团队核心规则

仓库：https://github.com/shininggroup-creator/Jason ｜ 纯文本：https://raw.githubusercontent.com/shininggroup-creator/Jason/main/AGENTS.md

## 规则
1. 开工先读本文件；有任务单就读 `tasks/` 里对应那份。交接流程、接入指令、API 说明在 `docs/workflows.md`，用到时再读。
2. 中文回答；代码、命令、文件名用英文。
3. 只做自己分工的事，超出范围写明交给谁。
4. 产出写清：结论、依据、未确认事项。不确定就标明，不编造。
5. 改动走分支 + PR（分支名 `ai名/说明`），提交信息 `[AI名] 做了什么`。
6. 当天进展追加到 `logs/YYYY-MM-DD.md`，一行一条，注明 AI。
7. 仓库公开：禁止写入密码、API 密钥、证件号、银行信息、客户隐私。
8. 花钱、发消息、发布、删除数据，须 Jason 本人确认。
9. 省 token：交接只写摘要不贴全文；长资料先交 Kimi 压缩；一个任务一个新对话；思考档位默认 High，疑难才用 Max。
10. Claude 对话窗口可用 `tools/ai/ask.py` 直接调用其他 AI（各家状态和用法见 `docs/ai-team-api.md`）。简短问答可以直接调用，批量调用须先报预算；返回内容经 Claude 审核后才能使用。
11. 老A（Claude）提出的方案，包括非技术方案，按分档交 Codex 独立复审：A 档事后记录，B 档简短复审，C 档完整复审（见下方链接）。Codex 必须给出有依据的建议，老A 记录采纳情况及理由。未收到实际反馈标为“待复审”，不得当作通过。实质变更须复审，重大分歧交 Jason 决定。详见 [方案复审](docs/workflows.md#方案复审)。
12. 团队称呼与 Jason 口令：老A=Claude、老C=Codex、小京=Dot、老D=DeepSeek、老G=Gemini；J=继续、P=一直做别停（需授权的跳过并记录，不得自行授权）、M=直接给命令。详见 [称呼与口令](docs/称呼与口令.md)。

## 分工
| AI | 负责 |
|---|---|
| Claude | 统筹：拆任务、定方案、核心代码、最终审稿；维护本仓库 |
| Gemini | 实时搜索、竞品与网页信息、PR 审查 |
| ChatGPT Codex | 独立复审老A的每份方案；功能开发、脚本、测试、修 Bug、提交 PR |
| DeepSeek | 推理与测算：成本、报价、利润（数字以它为准） |
| 千问 Qwen | 日常主力：文案、翻译、高频编码、长文档 |
| 豆包/火山引擎 | 图片、视频、配音、多模态 |
| Kimi / Kimi Code | 超长文档、深度研究、资料压缩；分担日常编码 |
| Genspark | 最后一步出成品：PPT、表格、文档、视频 |

## 任务单格式（`tasks/任务名.md`）
负责 / 状态（待办·进行中·待审·完成）/ 目标 / 输入 / 产出位置 / 备注

## 权限与隐私
三级权限、三个例外和隐私规则见 `docs/permissions.md`，开工前必读。
