# JIB-BENCH-002 适配器开发：作答 / 评分 / 裁决 / 检索 / 参考资料（交 Codex）

- **负责**：ChatGPT Codex（开发、测试、PR）；Claude（架构与代码审核）；Gemini（PR 审查）
- **状态**：基础版已由 Claude 先写（Codex 余额为 0）：`tools/jib/bench002/adapters/`，基础测试 `tests/jib/test_bench002_adapters.py` 8 项。CLI 与检索/参考资料适配器尚无端到端测试。Jason 倾向先做普通测试（Claude 实例、零费用），外部付费模型接入暂缓；以后需要时由 Codex 补全端到端测试。
- **目标**：为已完成的引擎 `tools/jib/bench002/engine.py` 实现真实接入用的适配器。引擎、规则冻结、评分、认证逻辑**不要改**；需改动时先在 PR 里说明，由 Claude 审核。
- **输入**（先读）：
  - `AGENTS.md`、`docs/workflows.md`
  - `docs/jib/bench002/implementation-report.md`（第三节：模块与接口）
  - `tools/jib/bench002/engine.py` 文件头的接口说明；`groups.py`（ContextBuilder）；`isolation.py`
  - `tools/ai/ask.py`（统一调用入口，返回 `{ok, answer, usage, model, error}`）
  - `tools/jib/core/gateway.py`（RetrievalGateway，只读、按 topic 授权）
  - 参考实现：`tests/jib/test_bench002_engine.py` 中的 FakeAnswerer / KeywordRater / Adjudicator
- **产出位置**：`tools/jib/bench002/adapters/`（代码）、`tests/jib/test_bench002_adapters.py`（测试）；分支 `codex/bench002-adapters` + PR

## 要实现的接口（以引擎现有代码为准）

1. **AskAnswerer**：`answer(req) -> {"text", "decisions"?, "numbers"?, "choices"?, "refuse"?, "usage": {"input_tokens","output_tokens","cost_usd"?}}`
   - `req = {qid, group, run, system, prompt, items, answer_spec, context:[str]}`
   - 构造提示：system + 上下文 + 题目 + 按 `answer_spec` 要求的 JSON 输出格式；解析模型返回的 JSON，解析失败时保留原文到 `text`，结构化字段留空（不得猜填）。
   - 通过 `ask.ask(name, prompt, model, max_tokens, system)` 调用；**模型名和推理参数固定**，写进 `run_record` 的 binding（model / model_version / inference_config）。
   - usage 归一化：OpenAI 兼容用 `prompt_tokens/completion_tokens`；Gemini 只有 `total_tokens` 时按估算拆分并标记 `usage_estimated: true`。
   - `ok: False` 时抛出明确异常，不返回空答卷。
2. **AskRater**：`grade(sheet) -> {"hits": {aid: bool}, "reasons": {aid: str}, "fabrication": bool}`，带属性 `rater_id`、`tier`。
   - `sheet = {anon_id, qid, level, prompt, items, anchors, reference_answer, answer_text}`；**sheet 不含组别，适配器也不得请求或推断组别**。
   - 必须对每个锚点给出判定和理由，缺任一锚点抛异常（引擎会校验）。
   - tier：与作答模型同厂商 → `same_source`；不同厂商 → `heterogeneous`。由配置显式指定并校验，禁止默认 heterogeneous。
3. **AskAdjudicator**：同 Rater，另加 `decide(item) -> bool`；`item` 含两名评分者对该锚点的判定和理由。
4. **GatewayRetriever**：`retriever(question, k) -> [{"id","title","content"}]`，基于 RetrievalGateway，只开放授权的核心库 topic；每次检索的 query 和返回 id 写入日志（引擎已在 contexts.jsonl 记录注入内容）。
5. **ReferenceProvider（E 组）**：`references(card) -> [{"id","title","content"}]`，从 Jason 指定的普通资料目录读取；提供泄漏自检：调用 `isolation.scan_corpus_for_leaks` 对 keys 扫描，命中即拒绝使用该资料。
6. **CLI**：`python3 -m tools.jib.bench002.adapters.run --config <json>`，默认 `--dry-run`（只估算 token 与费用、不调用 API）；实际调用必须同时给出 `--confirm-budget <USD>` 且 ≤ 配置中的 `cost_cap_usd`。

## 验收标准
- 测试只用虚构数据，**不发起任何真实网络请求**（mock `ask.ask` 和 gateway 后端）。
- 覆盖：JSON 解析成功/失败、usage 归一化（含 Gemini）、ok=False 报错、缺锚点报错、tier 校验、dry-run 不调用、超预算拒绝、E 组泄漏拒绝、评分者输入不含组别。
- 用适配器 + mock 跑通引擎五组端到端（参照 `TestEngineIntegration`）。
- `python3 -m unittest discover -s tests/jib` 全部通过。

## 备注
- 凭证只放环境变量 / 代理注入，禁止写入代码、日志、配置样例或仓库。
- 不接触保密测试资料（Jason-AI-Test、JIB-BENCH-001、BENCH-002 已封存题库）；题库、答案、锚点不得进入仓库或得到大脑。
- 付费调用默认上限 0；任何真实调用需 Jason 批准预算。
- 不修改正式技能卡；不修改 `config/bench002_rules_v0.2.json` 和冻结记录。
- 完成后在本任务单写：结论、依据、未确认事项、交给谁（Claude 审核）；进展追加到 `logs/` 当天日志。
