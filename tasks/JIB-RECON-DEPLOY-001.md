# JIB-RECON-DEPLOY-001 侦察大脑 V1.0 受控部署

- 负责：Claude
- 状态：完成（试运行中）
- 目标：处理 ChatGPT 安全复审三个阻断项，合并 PR #3、PR #4，以独立工具模式启用侦察大脑 V1.0 试运行版
- 输入：Jason 2026-12-08 授权指令；PR #3、PR #4
- 产出位置：`docs/jib/recon-brain/10-V1.0试运行部署说明.md`、`config/recon_deploy_v1.json`、`tools/jib/recon/deploy_status.py`、`tools/jib/core/`（SECURITY-002）、`.claude/settings.json`
- 备注：得到大脑知识接口保持关闭，等 Jason 在本机建立网关配置、审核台账和笔记归属表后，用 `security_status` 四阶段验收（配置、Hook 实际运行、正式检索网关、Jason 授权记录）。SECURITY-002 整合版另须：台账写 `valid_until`、配置 `writable_topics` 和 `share_grants`。未认证技能卡保持候选。没有新增付费调用。
