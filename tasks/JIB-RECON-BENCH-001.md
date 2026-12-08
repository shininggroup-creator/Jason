# JIB-RECON-BENCH-001 侦察与情报分析技能专项测试

- 负责：Claude（架构审核、方案、核心代码、最终审稿）；ChatGPT Codex（测试脚本扩展与正式执行，见 `tasks/JIB-RECON-BENCH-001-Codex-测试脚本.md`）
- 状态：预测试完成，未扩大（三组均 100%，区分度为零；按规则不扩大，需按 pilot-report 第七节重新出题后再预测试）
- 目标：把侦察与情报分析类技能当成独立模块测试：建索引与冲突矩阵 → 高区分度专项题 → 单技能、同领域、跨领域组合测试 → 检测过度怀疑、错误拒绝、重复分析、证据权重失衡、效率下降、创新受抑制 → 按需激活机制 → 独立评分与报告 → 保留、限制、关联、合并、补学建议。
- 输入：仓库规则；JIB-BENCH-002 预测试与 JIB-EXAM-001/002 的结论（`claude/charming-pascal-34ip50` 分支）；得到大脑技能卡（只读）。
- 产出位置：
  - 索引与冲突矩阵：`docs/jib/recon/skill-index.md`，`config/recon_skills_v1.json`
  - 测试设计：`docs/jib/recon/test-design.md`
  - 代码：`tools/jib/recon/`（activation 按需激活、scoring 客观评分与失效模式指标、pipeline 出包/收卷/分析），测试 `tests/jib/test_recon_bench.py`
  - 预测试报告：`docs/jib/recon/pilot-report.md`（只含汇总数字，不含题目和答案）
  - 题库、答案、答卷、卡片正文：只在私有目录，不进公开仓库
- 约束：虚构案例；不付费（作答和评分都在 Claude 会话内完成，不调用付费 API）；不删除、不移动技能卡；不重复使用旧考题。

## 未确认 / 待 Jason
- 得到大脑中没有找到“侦察技能分类索引”笔记；本轮由 Claude 按标题自建。如有现成分类请指出。
- 私有题库的长期存放位置（scratchpad 会被清理）。
- 正式测试的异源评分预算（本轮主观项为 0，全部是程序评分）。
