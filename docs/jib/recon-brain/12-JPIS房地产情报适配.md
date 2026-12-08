# 12 JPIS（墨尔本房地产投资情报中心）适配说明

任务：JIB-RECON-APPLICATION-001。本篇只说明侦察大脑如何检查房地产情报的**质量**。

- **不归侦察大脑负责：** 房地产数据库、估值模型、收益或成本测算。这些属于 JPIS；数字由 DeepSeek 测算。
- **全部通用：** 12 项检查都映射到已有的通用能力，没有新增房地产专用代码。
- **JPIS 只做一件事：** 按 `11-统一能力调用接口.md` 第五节填写字段。

## 一、12 项检查映射

| # | 检查 | 调用能力 | 触发的问题编号 | JPIS 需填的字段 |
|---|---|---|---|---|
| 1 | 房价历史是否真实 | verification、source_reliability、dedup | 事实标注存疑、低可靠来源的事实、重复来源 | `sources[].url/reliability`、`evidence[].kind/source` |
| 2 | 统计口径是否一致（中位价或均价、挂牌或成交、季度或年度、区或邮编） | verification | V01、V02 | `evidence[].subject/value/unit/metric` |
| 3 | 房源是否过期 | freshness | 时效：过期 | `evidence[].date`，房源写 `max_age_days`（建议值由 JPIS 自定） |
| 4 | 中介宣传与实际成交 | verification、contradictions、source_reliability | V05、依据全为对方自述 | 中介、开发商来源写 `origin: "interested"`；成交登记作独立来源 |
| 5 | 多个来源是否引用同一份原始报告 | dedup、independence | 重复来源、来源组数 | `sources[].cites`（引用了哪个来源）、`url` |
| 6 | 规划是否已批准、拨款、开工 | verification | V03 | `evidence[].stage`、`conclusions[].assumes_stage` |
| 7 | 增长原因是否有证据 | judgment、ach、verification | J06（假设无依据）、ACH 标记、V04 | `judgment.assumptions[].basis`、`hypotheses`、`drivers` |
| 8 | 是否把历史外推当成预测 | verification | V04 | `conclusions[].kind: "forecast"`、`drivers`、`evidence[].forward` |
| 9 | 是否忽略重大风险（洪水、山火、规划叠加、供给过剩、建筑缺陷等） | gaps（JPIS 自己的清单）、risk_opportunity、depth | G4、J04/J05、红旗 | `checklist` 文件（JPIS 维护）、`triage.red_flags`、`judgment.risks` |
| 10 | 是否过度自信 | full_check、judgment | 虚假确定性、J02/J03、J07 | `conclusions[].probability/confidence` |
| 11 | 是否过度调查而错失机会 | stopping、cost_control、voi、depth | 过度调查、voi stop、J10 | `log`、`budget`、`voi`、`triage.stake/investigation_cost` |
| 12 | 新证据出现后是否及时修正 | update、retrospective | U01–U04、U05–U07 | `evidence[].status/new/date`、`conclusions[].history`、`predictions` |

## 二、建议的调用顺序（一次选区或单套房产研判）

1. `depth`：先定档位（轻量、专业、深度），后面的调用都带上这个档位。
2. `requirements`、`source_map`：拆分需求，列出渠道。
3. 收集资料由 JPIS 完成。
4. `verification`、`freshness`、`dedup`、`independence`、`contradictions`：检查证据质量。
5. `gaps`（带 `domain`、`checklist`）：检查是否漏掉风险。
6. `ach`、`judgment`、`risk_opportunity`：研判。
7. `stopping`、`voi`：决定继续查还是停止。
8. 有新资料时运行 `update`（传入 `before`）。到期的预测运行 `retrospective`。

也可以直接 `run("all", case)`，按标准流程一次跑完。

## 三、JPIS 自己负责的内容（不进入侦察大脑）

- 房地产数据：成交、挂牌、租金、人口、规划。
- 估值和收益模型；数字以 DeepSeek 测算为准。
- 房地产风险清单（第 9 项）：
  - 格式同 `config/recon_domain_checklists.json`：`{"checklists": {"名称": {"items": [{"id", "kw", "risk"}]}}}`；
  - 放在 JPIS 自己的仓库或私人目录，通过 `checklist` 参数传入。
- 各类数据的 `max_age_days` 取值。
- 哪些机构算 `interested`（中介、开发商、卖方顾问、营销平台等）。

## 四、未确认事项

- JPIS 的数据格式尚未见到。字段映射需要 JPIS 开发会话按第五节自行转换；如有冲突，通过反馈接口提出（见第 13 篇）。
- V03 的阶段阶梯是通用的七级。维多利亚州的规划流程（例如 Planning Scheme Amendment 的各个阶段）怎样对应到七级，由 JPIS 决定。
- 以上规则只用虚构数据测试过，还没有经过真实业务验证。首批真实案件的反馈将决定是否调整。
