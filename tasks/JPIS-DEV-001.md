# JPIS-DEV-001：Jason 房地产情报系统开发

负责：Claude（第一、二阶段）→ Codex（后续维护、适配器）｜ 审查：Gemini（PR）
状态：进行中（第一、二阶段完成，待审）
目标：每天自动运行、持续积累数据、自动发现投资机会的房地产情报系统。
输入：ABS、RBA、VG（手动下载）、Victorian Open Data、授权平台、中介公开房源、人工导入。
产出位置：代码 `jpis/`，测试 `tests/jpis/`，文档 `docs/jpis/`；业务数据 `private/jpis/`（不提交）。
备注：分支 `codex/property-intelligence`。不新增付费 API、不购买数据、不正式部署，须 Jason 授权。不修改侦察大脑代码。
