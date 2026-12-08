# JIB-RECON-BRAIN-002 侦察大脑快速迭代建设（FAST-ITERATION）

负责：Claude（统筹、核心代码）
状态：进行中
目标：按“一轮一个核心能力问题”的方式连续补强侦察大脑。每轮都用原始 Claude 和侦察增强版对照实测。
输入：RECON-BRAIN-001 的全部产出（`docs/jib/recon-brain/01～08`、`tools/jib/recon/`）
产出位置：`docs/jib/recon-brain/09-快速迭代进度.md`（每轮进度）、`docs/jib/recon-brain/candidates/`（候选卡）、`tools/jib/recon/`
模式：每 2～3 轮集中测试一次，每题独立子任务、单独评分（2026-12-08 Jason 确认）
约束：不新增付费调用；不修改正式知识库；不删除原始资产；暂停其他专业大脑。

| 轮次 | 核心问题 | 工具 | 结果 | 状态 |
|---|---|---|---|---|
| 1 | 情报需求拆解 | `requirements.py`、CLI `req` | A 11/13，B 13/13（单样本，非盲评） | 完成 |
| 2 | 停止规则与信息价值 | `voi.py` | A 3/3，B 3/3（封闭题天花板） | 完成 |
| 3 | 情报来源地图 | `source_map.py`、渠道表 | 集中测试 T1：A 9/12，B 12/12 | 完成 |
| 4 | 来源可信度与独立性 | 扩展 `model.py`、`consistency.py` | 集中测试 T2：A 10/10，B 10/10 | 完成 |
| 5 | 信息缺口与未知问题 | `gaps.py`、领域清单 | 与 T1 合并计分 | 完成 |
| 6 | 分析研判：证据 × 假设矩阵 | 待定 | — | 待办 |
