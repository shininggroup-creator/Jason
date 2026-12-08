# JPIS 进度记录

## 2026-12-08 第一、二阶段（Claude）
- 完成：数据库与来源登记、官方数据适配器、文件导入、历史增长引擎、房源监控引擎、日报、调度与流水线逻辑。
- 实测：
    1. ABS 和 RBA 首次采集成功；第二次采集新增 0 条（增量正确）。
    2. 大墨尔本独立屋中位价 2002Q1–2026Q2：20 年名义 CAGR 4.73%、实际 2.00%；5 年实际 -3.11%/年；与研究报告一致。
    3. 导入第一批真实中介房源 36 套（私密），生成日报；“长期未成交”正确识别出一套挂牌超过 60 天的房源。
- 测试：新增 32 项，全仓库 525 项通过。
- 发现并修复：长期未成交原来按系统首次看到的日期计算，已改为优先使用中介页面的原始挂牌日期；日报补上“含税费口径”的预算判断。

## 待办
1. 第三阶段：可比成交估值（时间、距离、土地、房型调整，样本不足不出精确值）；区域与房屋评分写入 `suburb_scores`、`property_scores`；风险识别。
2. 第四阶段：提醒规则（附证据和来源）、失败通知、真实部署与运行验证。
3. 中介官网适配器：逐站检查 robots.txt 和服务条款后再接入；Domain API 需 Jason 注册。
4. VG 郊区历史文件：需 Jason 手动下载 3 个文件后导入（网站有人机验证，系统不绕过）。

## 部署方案（待 Jason 选择）
| 方案 | 做法 | 优点 | 缺点 |
|---|---|---|---|
| A. Jason 本机 | macOS launchd 或 cron 每 15 分钟运行 `python3 -m jpis.cli tick`，数据库留在本机 | 数据不出本机，最简单 | 电脑需开机 |
| B. 云端定时会话 + 私有仓库 | Claude Code 定时任务每天 07:00 启动新会话，从私有 GitHub 仓库取数据库，运行后推回 | 不依赖本机 | 需新建私有仓库，每次运行消耗会话额度 |
| C. 云端定时会话 + Google Drive | 同 B，数据库存在 Jason 的 Google Drive | 不新建仓库 | 需授权定时任务使用 Google Drive 连接器 |

## 待接入：侦察大脑统一接口（2026-12-08 收到交接）
- 来源：JIB-RECON-APPLICATION-001，分支 `claude/determined-einstein-cqb3nw`（PR #5 草稿，未合并，需 Jason 确认）。
- 用法：`from tools.jib.recon import api; api.run("all", case)`；只读、离线。
- 计划：第三阶段写 `jpis/recon_bridge.py`，把房源和预测转成案件字段（`evidence[].metric`、`stage`、`max_age_days`，中介来源标 `origin="interested"`，预测标 `kind="forecast"`），风险清单由 JPIS 自己维护后传入 `gaps`。
- 业务反馈写到 `~/.jib/feedback/jpis.jsonl`（仓库外）。
- 未合并前不依赖该接口。
