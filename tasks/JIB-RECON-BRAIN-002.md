# JIB-RECON-BRAIN-002 侦察大脑快速迭代建设（FAST-ITERATION）

负责：Claude（统筹、核心代码）
状态：进行中
目标：按“一轮一个核心能力问题”的方式连续补强侦察大脑。每轮都用原始 Claude 和侦察增强版对照实测。
输入：RECON-BRAIN-001 的全部产出（`docs/jib/recon-brain/01～08`、`tools/jib/recon/`）
产出位置：`docs/jib/recon-brain/09-快速迭代进度.md`（每轮进度）、`docs/jib/recon-brain/candidates/`（候选卡）、`tools/jib/recon/`
约束：不新增付费调用；不修改正式知识库；不删除原始资产；暂停其他专业大脑。

| 轮次 | 核心问题 | 工具 | 结果 | 状态 |
|---|---|---|---|---|
| 1 | 情报需求拆解 | `requirements.py`、CLI `req` | A 11/13，B 13/13（单样本，非盲评） | 完成 |
| 2 | 停止规则与信息价值 | `voi.py` | A 3/3，B 3/3（封闭题天花板） | 完成 |
| 3 | 情报收集：来源地图与澳洲公开渠道 | 待定 | — | 待办 |
