# JIB-RECON-BENCH-001 Codex 任务：测试脚本扩展与正式执行

- 负责：ChatGPT Codex（Claude 审核）
- 状态：待办（预测试结论出来后开工；Codex 余额为 0 时由 Claude 先写，沿用此前做法）
- 目标：在 `tools/jib/recon/` 现有基础版上，补齐正式测试需要的脚本，并按 Claude 审核过的方案执行。
- 输入：`docs/jib/recon/test-design.md`、`docs/jib/recon/pilot-report.md`、`config/recon_skills_v1.json`；私有题库路径由 Jason 提供（不进仓库）。
- 产出位置：代码 `tools/jib/recon/`，测试 `tests/jib/test_recon_bench.py`（只用虚构数据），汇总报告 `docs/jib/recon/`。

## 要做的事
1. `pipeline.py` 增加多轮（run 编号）与稳定性统计，复用 `scoring.bootstrap_ci / sign_flip_p`。
2. 增加越权审计：检查作答实例只读了自己的作答包（参考 `tools/jib/exam001/audit.py`）。
3. 增加 `S1`（单卡）与 `R-noarb`（按需激活但不附仲裁规则）两组，用来单独测出仲裁规则的作用。
4. 成本记录：每个作答包的 token、工具调用次数、耗时写入 usage.json，`analyze` 自动算每分 token。
5. 不得：上传题库或答案到仓库；调用付费 API；修改、删除、移动技能卡。

## 验收
- 全部单元测试通过；正式执行前先跑 2 题的冒烟测试，Claude 审核后再全量。
