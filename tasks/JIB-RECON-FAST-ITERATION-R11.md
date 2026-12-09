# JIB-RECON-FAST-ITERATION-R11：真实业务反馈驱动的快速迭代

- 负责：Claude（统筹与代码）；独立案例编写、独立审核由独立子会话完成
- 状态：待审
- 目标：提高证据与检查项的关联准确性，减少 G3 文字表面匹配误报；G5 coverage、Freshness 正文年份在同类且可最小修复时纳入
- 输入：商业试验报告与脱敏复现 `docs/jib/recon-brain/feedback/business-sprint-001/`；基线 main `fc5e034`
- 产出位置：`docs/jib/recon-brain/R11-执行报告.md`；代码 `tools/jib/recon/`；测试 `tests/jib/test_recon_r11.py`
- 备注：候选版本，泛化验证未完成，不建议直接部署；未经 Jason 确认不合并
