# JIB-BENCH-002 四级技能认证预测试

- **负责**：
  - Claude：架构、标准审核、出题调度、最终审核。
  - Codex：作答适配器、端到端运行器、执行测试。
  - 异源 AI 或 Jason：主观项评分与复核。
- **状态**：进行中。方案一（零额外费用的机制预测试）已完成，见 `docs/jib/bench002/pretest-report.md`。
  - 架构、标准审核、v0.2 草案、核心评分脚本已完成。
  - 封存题库正在由独立出题实例编写。
  - 执行阶段待 Jason 选择方案，Codex 余额为 0。
- **目标**：用 20 张代表卡验证四级测试机制，测出 A、B、C、D 四组的实际能力差异。成功标准是能力提升，不是知识数量。
- **输入**：
  - `docs/jib/bench002/architecture.md`
  - `docs/jib/bench002/standard-review.md`
  - `docs/jib/bench002/standard-v0.2-draft.md`
  - `tools/jib/bench002/`
- **产出位置**：
  - `docs/jib/bench002/`：报告，只放汇总统计，不放题目内容。
  - `tools/jib/bench002/`：代码。
  - `tests/jib/test_bench002.py`：测试。
  - 题库和答卷：只放私有目录。
- **待办（Codex）**：
  1. 作答适配器：调用模型 API，强制工具白名单（A 组什么都不给；B 组只能检索；C 组注入 Skill；D 组两者都有），记录 Token 用量和成本，固定模型版本和推理配置，写入 `run_config.json`。
  2. 本地检索工具：基于 `tools/jib/core/gateway.py`，只开放 S 级核心库。
  3. 主观项评分请求组装：调用 `tools/ai/ask.py`，带预算守卫，默认只演练、不实际调用。
  4. 端到端运行器：出题、作答、去标识和打乱、程序评分、双评、一致性计算、解开组别对应表、生成报告。
  5. 测试只使用虚构数据。
- **备注**：
  - 未经 Jason 批准不得产生费用。
  - 不得修改正式技能卡。
  - 题库不得进入得到大脑或公开仓库。
  - 本会话曾作答 BENCH-001，不能担任 BENCH-001 的作答者或评分者；BENCH-002 的题库由独立实例编写。

## IMPLEMENTATION 阶段（2026-12-08，Claude）
- **状态**：待审（引擎与虚构数据测试完成；真实正式测试未执行）
- **产出**：`tools/jib/bench002/{engine,freeze,grading,groups,binding,isolation,skilltype,binom_check}.py`、`pipeline/reanalyze.py`、`config/bench002_rules_v0.2.json`、`docs/jib/bench002/standard-freeze-v0.2.json`、`docs/jib/bench002/implementation-report.md`、`tests/jib/test_bench002_engine.py`（34 项）
- **待 Jason**：确认知识库接入、题库私有长期存储位置、预算（异源评分为付费 API）；批准后重新命题 v2 题库。
- **待 Codex**：适配器开发，任务单 `tasks/JIB-BENCH-002-Codex-适配器开发.md`（待充值后开工）。
