# JIB-RECON-APPLICATION-001 侦察大脑真实业务接入（JPIS）

- **负责**：Claude
- **状态**：完成（PR #5 已于 2026-12-08 合并，合并提交 fc5e034）

## 目标

- 侦察大脑以统一接口服务专项项目，首个项目为 JPIS 墨尔本房地产投资情报中心。
- 建立真实业务反馈与持续进化机制。

## 输入

- 现有 recon 工具。
- SECURITY-002 整合结果（b23165a）。

## 产出位置

- `tools/jib/recon/api.py`：统一能力接口，18 项能力 + 2 项附加。
- `tools/jib/recon/verification.py`：V01–V05，口径、阶段、外推、利益相关数据。
- `tools/jib/recon/feedback.py`：业务反馈，存在仓库外。
- `tools/jib/recon/gaps.py`：可传入项目自己的清单。
- `tools/jib/recon/timeliness.py`：支持单条证据的 `max_age_days`。
- `tests/jib/test_recon_application.py`。
- 文档：`docs/jib/recon-brain/11-统一能力调用接口.md`、`12-JPIS房地产情报适配.md`、`13-业务反馈与持续进化.md`。

## 备注

- 正式知识接口仍关闭：安全网关四阶段中，配置、网关、授权三项未通过，等待 Jason 本机验收。
- 未启动考试，未新增付费调用。
- 未修改正式知识库和其他项目分支。
- 房地产数据、模型、风险清单归 JPIS 所有。
