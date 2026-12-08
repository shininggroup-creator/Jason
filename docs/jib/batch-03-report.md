# JIB Memory A 第三批学习质量报告（Batch-03）

日期：2026-12-07 ｜ 负责：Claude ｜ 状态：**待审**
提速做法：
- 24 个候选链接一次性并行验证。
- 20 个链接连续提交，提交后按知识库批量列出笔记，代替逐条查询进度。
- 同主题资料合写一张技能卡。

整批（不含仓库更新）用时约 6 分钟。Batch-02 约 10 分钟。

## 一、数量总览

| 指标 | 数值 | 说明 |
|---|---|---|
| 候选链接 | 25 | 24 个并行验证，外加 1 个补充的 DNS 链接 |
| 验证淘汰 | 4 | Cloudflare 学习中心 2 篇（403）、ODNI ICD 206（403）、MITRE 入门页（只返回跳转壳） |
| 主动跳过 | 1 | 分析竞争性假设（ACH）维基页，与已有 Heuer 资料重复 |
| 提交 | 20 | |
| 合格 | 19 | |
| 失败 | 1 | ACFE Fraud Tree：curl 检查时返回 200，得到大脑抓取时却是 404。已移出学习库并打「失败抓取-隔离」标签，**未删除** |
| 新技能卡 | 8 | SK-026～SK-033 |
| 技能卡累计 | 33 | |
| 新增付费 | 0 | 学习过程没有调用付费 AI；另外为测试 AI 直连做了一轮极短的连通性调用，费用不到 1 分钱，见 `docs/ai-team-api.md` |

## 二、资料与技能卡

| 领域 | 资料 | 技能卡 |
|---|---|---|
| 情报分析 | Admiralty Code（Wikipedia）、SEP: Epistemological Problems of Testimony | SK-026 来源与信息可信度双维评级 |
| 逻辑学 | SEP: Evidence、SEP: Confirmation | SK-027 证据权重与确证 |
| 网络技术 | Certificate Transparency《How CT Works》、DNS（Wikipedia）、MDN HTTP 状态码 | SK-028 DNS 与证书透明度调查 |
| 法证会计 | Benford's law（Wikipedia）、Beneish M-score（Wikipedia）、SEC Investor.gov 庞氏骗局 | SK-029 财务造假与投资欺诈识别 |
| 心理学 | Noba: Eyewitness Testimony and Memory Biases、Noba: Conformity and Obedience | SK-030 证人证言与群体影响 |
| 科学方法 | Replication crisis（Wikipedia） | SK-031 复制危机下的研究可信度核查 |
| 经济史 | Federal Reserve History：1907 恐慌、大萧条、布雷顿森林、大通胀、大衰退 | SK-032 美国金融危机与政策教训 |
| 信息发现 | Bellingcat: First Steps in Open Source Research（2021） | SK-033 开源调查入门与能力训练 |

## 三、审核说明

- SEP 证据、确证、复制危机三篇原文各有 10 万到 33 万字。本批只读了 AI 总结和开头部分，卡里已注明。
- 复制危机词条里有 2025–2026 年的新内容（GUIDE-LLM 报告清单、个别学术不端案的处理结果），尚未独立核实，SK-031 已标注。
- M-score 系数需对照 Beneish 1999 原文复核。
- 美联储历史文章代表美联储视角，SK-032 已提示要参考独立研究。
- Wikipedia 资料可信度标为中或中高，关键数字引用前回查原始文献。

## 四、检索验证（只在学习库内搜索）

| 类型 | 结果 |
|---|---|
| 相关问题，期望资料或技能卡进入 Top3 | **8/8**（中文 5，英文 3） |
| 相关问题，技能卡排第 1 | **7/8**（"开源情报入门"一题由资料原文排第 1，SK-033 排第 2） |
| 无关问题零召回（露营、手机相机） | **2/2** |

三批累计：Top3 命中 26/26，技能卡 Top1 命中 21/24，无关问题零召回 6/6。

## 五、额度（全天累计）

| 类型 | 已用 / 日额度 | 占比 |
|---|---|---|
| read | 170 / 20,000 | 0.9% |
| write | 145 / 10,000 | 1.5% |
| write_note | 71 / 1,000 | 7.1% |

## 六、下一步

- 补审 Batch-01 的 Bayes、Kent 文集；把 VH2 第 3–5 章写成技能卡；复测 SK-011。
- Batch-04 方向：
  - 情报失败案例（9·11 委员会报告、伊拉克 WMD 委员会报告的公开章节）；
  - 社交媒体平台核查方法；
  - 卫星图像判读入门；
  - 1826 年以来更多金融危机（1825 英国恐慌、1873、1997 亚洲金融危机）；
  - 认知偏差元分析。
- 如果 Jason 给其他 AI 充值，可以分工提速：
  - Gemini 或 Perplexity 负责找资料并验证链接；
  - Kimi 预处理超长原文（SEP、复制危机词条）；
  - DeepSeek 复核技能卡中的数字。
