# AI 团队直连调用（在 Claude 对话窗口里直接调用其他 AI）

更新：2026-12-07 ｜ 维护：Claude
入口脚本：`tools/ai/ask.py`（只依赖 Python 3 和 `requests`）。**仓库里不存放任何密钥**：云端会话由代理自动注入凭证，在本机运行则从环境变量读取。

## 用法

```bash
python3 tools/ai/ask.py list
```
```bash
python3 tools/ai/ask.py deepseek "帮我测算……"
```
```bash
python3 tools/ai/ask.py deepseek,glm,doubao "同一个问题，三方给意见"
```
```bash
python3 tools/ai/ask.py all "问题" --json
```

可选参数：`--model` 指定模型（只能配合单个 AI 使用），`--max-tokens`，`--system`，`--json`。
Jason 在对话中说"问 DeepSeek……"或"让三家都看看"，Claude 就用这个脚本调用，并把各家答复汇总后交 Jason。

## 10 个 AI 当前状态（2026-12-07 实测）

| 名称 | AI | 默认模型 | 状态 | 问题 / 处理 |
|---|---|---|---|---|
| deepseek | DeepSeek | deepseek-v4-pro | ✅ 可用 | — |
| glm | 智谱 GLM（经火山方舟） | glm-5-4 | ✅ 可用 | — |
| doubao | 豆包（经火山方舟） | doubao-seed-2-1-turbo | ✅ 可用 | Pro 版已达到账户设置的用量上限，暂时改用 turbo |
| perplexity | Perplexity | perplexity/sonar | ✅ 可用 | 已迁移到新的 `/v1/responses` 接口 |
| chatgpt | ChatGPT | gpt-5.5 | ❌ 余额为 0 | 需 Jason 在 OpenAI 后台充值 |
| gemini | Gemini | gemini-3.8-flash | ❌ 预付额度用完 | 需 Jason 在 Google AI Studio 充值 |
| kimi | Kimi | kimi-k3.1-pro | ❌ 账户因余额不足暂停 | 需 Jason 在 Moonshot 充值；火山方舟上的 Kimi 也已达上限 |
| grok | Grok | grok-4.7 | ❌ 额度用完 | 需 Jason 在 xAI 充值 |
| minimax | MiniMax | MiniMax-M4 | ❌ 余额不足 | 需 Jason 在 MiniMax 充值 |
| qwen | 千问 Qwen（经火山方舟） | qwen3-32b | ❌ 模型未开通 | 需 Jason 在火山方舟开通千问模型，或开通阿里云百炼（DashScope）后由 Claude 接入 |

另有两项可用但不在这 10 个里：
- 可灵（Kling）视频生成接口：已通过鉴权，按条计费，未接入脚本。
- 火山方舟海外版（BytePlus）：已通过鉴权，未接入脚本。

Genspark 没有可用的 API 接入，仍由 Jason 在网页上手动操作。

## 规则

1. **调用都要花钱**。单次简短问答可以直接调用；批量、长文本或循环调用（例如每份资料都请某个 AI 处理），须先报 Jason 预算并获得确认（AGENTS.md 第 8 条）。
2. **数字以 DeepSeek 为准**（AGENTS.md 分工），其他 AI 的答复作为第二意见。
3. 其他 AI 返回的内容按**待核实资料**处理：Claude 审核后才能写进技能卡或结论。
4. 不把保密测试内容、私人资料或凭证发给任何外部 AI。
5. 充值、开通模型只能由 Jason 本人操作。Claude 不代为充值，也不升级套餐。
