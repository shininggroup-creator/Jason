# JPIS-WATER-001 昆州私人码头水岸住宅调查实验室

- 负责：Claude（总负责）；开发与测试 ChatGPT/Codex；房源与公开数据 Gemini；利润及风险模型 DeepSeek；外部专家方法 Dot
- 状态：进行中
- 授权：Jason，2026-12-09
- 目标：布里斯班南区（Redland：Raby Bay / Cleveland 等）+ Gold Coast（Hope Island、Runaway Bay、Broadbeach Waters 等），寻找后院直通水道、带合法私人码头或浮桥的在售独立住宅；判断是否可能低估；核查码头合法性与通航；建立模型 A（常规住宅）与模型 B（水岸住宅）并比较
- 输入：本仓库侦察大脑 V1.1（`tools/jib/recon/api.py`）；墨尔本 JPIS（`codex/property-intelligence` 分支 `jpis/`，只借鉴方法，不改动、不导入）
- 产出位置：
  - 通用代码（公开）：`tools/qld_water/`、`config/qld_water_checklist.json`、`tests/qld_water/`
  - 房源、证据、候选结果（私人）：Jason-AI-Hub `research/claude/jpis-water-001/`，任务 `tasks/T-20261209-claude-10.md`
- 备注：
  - 本公开仓库**不写任何房源地址、价格或研究结论**（AGENTS.md 第 7 条；任务第八节“不公开私人房源研究数据”）
  - 不新增付费 API；不出价、不联系中介；不改墨尔本 JPIS 和生产系统；不合并 PR
  - 百分比只按证据推进：0 登记 / 20 取得 20 套或记录样本不足 / 40 初步价格与水岸调查 / 60 离线算法与风险验证 / 80 独立交叉复核 / 100 验收

## 复用与新增
| 能力 | 来源 | 处理 |
|---|---|---|
| 证据质量、独立来源、缺口、ACH、时效 | 侦察大脑 V1.1 `api.run` | 直接复用；水岸专项清单经 `checklist` 参数传入（侦察大脑不加房地产代码） |
| “合理价是区间不是估值”、可比成交 70% + 模型 30%、重大风险单独否决 | 墨尔本 JPIS `value.py` | 只借鉴原则；墨尔本参数（土地弹性 0.35、典型地块 650 m²）标为“昆州未校准” |
| Vicmap、SOI 价格说明、维州规划叠加层 | 墨尔本 JPIS | **不适用昆州**，不复用 |
| 码头三态（存在 / 合法 / 可用）、12 项必查、分辖区规则、模型 B | 新增 `tools/qld_water/` | 21 项测试 |

## 进度（证据见私人 Hub，下同）
- 2026-12-09：20%。首轮真实在售候选 16 套（Redland 6、Gold Coast 10），不足 20 套，原因已记录；模型 A/B 首轮全部为“证据不足”，没有认定任何低估；分辖区官方规则 20 条（confirmed 17）写入 `rules.py`
- 派单：Codex（测试与离线采集）、Gemini（补房源与成交）、DeepSeek（参数复核，API 调用待 Jason 批准）、Dot（外部方法），均为**待领取**
