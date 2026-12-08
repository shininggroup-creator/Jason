# JIB Phase 3 脚本开发：索引比对、全量查重、自动测试、二审流水线（交 Codex）

- **负责**：ChatGPT Codex（开发、测试、PR）；Claude（架构审核）；Gemini（PR 审查）
- **状态**：待办（新增：得到大脑导出交接见 `docs/jib/core002/codex-handoff-getnote-export.md`）。**阻塞**：Codex 余额为 0，需要 Jason 充值。充值前，急需的小脚本由 Claude 子任务先写。
- **目标**：
  1. **索引比对**：读取得到大脑的全量索引导出（格式等得到大脑确定），与 `docs/jib/skill-card-index.md` 比对，列出缺失、多余、标题不一致和编号冲突。
  2. **全量查重**：在 `tools/jib/knowledge_audit.py` 基础上扩展到 1333 条内容（技能卡 + 资料笔记）。增加语义近似检测（不调用付费接口时，用本地 TF-IDF 或字符 n-gram），输出疑似重复对和主卡建议。
  3. **自动测试运行器**（benchmark_runner）：读取锁定的题集（jsonl + sha256），调用检索或作答适配器，输出结果，再交给 `retrieval_eval.py` 评分。支持留出集、A/B 两组、盲评打乱与还原。
  4. **二审流水线**：把卡片和公开来源链接组装成二审请求，调用 `tools/ai/ask.py`，收集结构化结果（8 项检查，见 `docs/jib/phase3/standards.md`）。**必须有预算守卫**：先估算 token 数，超过上限就停止，默认 dry-run。
  5. **失效追踪**：按 standards.md 第四节的触发条件扫描卡片（有效期、链接失效、反馈计数），输出待处理清单。只打标签，不删除。
- **输入**：`docs/jib/phase3/architecture-review.md`、`docs/jib/phase3/standards.md`、`docs/jib/tools-usage.md`、`tools/jib/`
- **产出位置**：`tools/jib/`（代码）、`tests/jib/`（测试）；分支 + PR
- **备注**：
  - 凭证只放本机环境变量，禁止写入仓库。
  - 不接触保密测试库（Jason-AI-Test、JIB-BENCH-001）。测试只用虚构样例。
  - 所有写操作默认 dry-run；删除操作一律不实现。
  - 调用付费 AI 时，默认上限为 0，需由 Jason 设置预算后才能实际调用。
