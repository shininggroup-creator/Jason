# MEL-PROPERTY-001：墨尔本住宅投资情报中心

负责：Claude（统筹、最终研判）｜ 协作：Codex（自动化脚本）、DeepSeek（回报测算复核）、Gemini（实时房源，待充值）、Kimi（长文档，待充值）、Genspark（成品）
状态：进行中
目标：在 Jason 设定的预算内，找到长期升值、抗跌、土地价值、转售流动性综合最优的 Greater Melbourne 独立屋。
输入：ABS、RBA、VG（需手动下载）、SRO、VicPlan、Cotality/PropTrack/Domain 公开报告；Domain Developer API（需 Jason 注册）。
产出位置：
- 公开（本仓库）：通用框架、数据源清单、评分体系、自动化方案、公开数据代码 → `docs/mel-property/`、`tools/mel_property/`、`data/mel_property/public/`
- 私密（不进仓库）：预算、候选名单、出价建议、每日报告 → Jason 的私密 Claude 页面与本地 `private/`
备注：
- 花钱、联系中介、出价、签约、付费调用须 Jason 本人确认（AGENTS.md 第 8 条）。
- realestate.com.au 禁止 AI 爬虫、domain.com.au 网页 403、land.vic.gov.au 有人机验证：均不绕过。
