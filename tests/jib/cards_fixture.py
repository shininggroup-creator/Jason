"""Fictional skill cards used by tests (no real note / knowledge-base ids)."""

V2_GOOD = """SK-201｜示例成本测算｜Sample Cost Estimation
领域：S12 商业测算｜证据等级：B｜审核：Claude 已审｜版本：v2.0
检索关键词：成本测算; 单位成本; cost estimation; unit cost
【核心原理】
总成本 = 固定成本 + 单位变动成本 × 数量。
【什么时候用】
需要给报价打底时。
【必要输入】
固定成本、单位变动成本、数量。
【执行步骤】
1. 列出固定成本。
2. 列出变动成本。
3. 估计数量。
4. 计算总成本。
5. 做敏感性分析。
【公式与参数】
TC = FC + VC × Q
【可执行计算示例】
FC=1000, VC=2, Q=500 -> TC=2000
【预期输出】
一张成本表。
【实际案例】
某咖啡店月度成本测算。
【反例与失败条件】
规模效应明显时线性假设失效。
【适用边界】
短期、产能未饱和。
【验证方法】
与历史账目对比。
【原始来源】
https://example.org/cost-accounting
【相关技能卡】
SK-045 贝叶斯更新；SK-020 因果推断
【自测题】
Q：FC=10,VC=1,Q=5 时 TC？参考答案：15
"""

V1_GOOD = """英文名：Sample Legacy Card｜英文检索词：alpha; beta; gamma; delta; epsilon
类型：方法｜来源：某机构《示例手册》(2024)，得到大脑笔记 <资料笔记ID>｜提炼：Claude｜核对状态：已核对｜可信度：中
【什么时候用】
需要示例时。
【需要的输入】
无。
【步骤 / 执行方法】
1. 第一步。
2. 第二步。
【预期输出】
结果。
【常见错误】
忘记第二步。
【边界】
仅用于测试。
【相关技能卡】
SK-001
【自测题】
问：第一步是什么？参考答案：第一步。
"""

V1_TITLE = "【技能卡 SK-090】示例旧卡 | Sample Legacy Card"
