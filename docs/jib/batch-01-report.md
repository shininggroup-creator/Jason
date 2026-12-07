# JIB Memory A 第一批学习质量报告（Batch-01）

日期：2026-12-07 ｜ 负责：Claude ｜ 状态：**待审**（学习暂停，等待测试资料隔离确认）
学习库：得到大脑知识库「Jason Intelligence Brain｜S级核心」（Memory A 核心库，沿用已有库，未重复创建）
Memory B：按 V12.0 要求暂只保留架构，尚未建库。

## 一、数量总览

| 指标 | 数值 | 说明 |
|---|---|---|
| 知识库内资料笔记 | 19 | 13 份为当天较早会话提交，6 份为本会话提交 |
| 其中有效资料 | 17 | 2 份只抓到目录页，已标「低质量-仅目录页」 |
| 本会话提交链接 | 11 | 成功 6（含 1 份低质量）、失败 5 |
| 失败抓取 | 5 | 反爬拦截 1、404 页 4（其中 3 条由 Claude 猜错 URL 导致）；已移出知识库并标「失败抓取-隔离」，**未删除** |
| 技能卡 | 13 | SK-001（较早会话）+ SK-002～SK-013（本会话） |
| Claude 未审阅的资料总结 | 2 | 贝叶斯认识论（SEP）、Kent 文集，下一批补审 |

## 二、资料清单（有效 17 份）

| 领域 | 资料 | 来源 / 许可 | 对应技能卡 |
|---|---|---|---|
| 情报分析 | Heuer《Psychology of Intelligence Analysis》(CIA CSI, 1999) | 美国政府公开出版物 | SK-001, SK-005, SK-009 |
| 情报分析 | 《A Tradecraft Primer: Structured Analytic Techniques》(US Gov, 2009) | 公开 | SK-002, SK-006 |
| 情报分析 | ODNI ICD 203 Analytic Standards (2015) | 公开 | SK-003, SK-004 |
| 情报分析 | Sherman Kent, Words of Estimative Probability (1964) | CIA 公开 | SK-003 |
| 情报分析 | Sherman Kent 解密文集 (CIA 历史办公室, 1994) | 公开 | 待提炼 |
| 情报分析 | RAND, Assessing the Value of SATs (2016) | RAND 免费公开 | SK-006 |
| 逻辑学 | SEP: Abduction | SEP 公开 | SK-008 |
| 逻辑学 | SEP: Fallacies | SEP 公开 | SK-010 |
| 逻辑学 / 概率 | SEP: Bayesian Epistemology | SEP 公开 | 待审 |
| 心理学 | Noba: Judgment and Decision Making (Bazerman) | CC BY-NC-SA | SK-009 |
| 科学方法 | Ioannidis, Why Most Published Research Findings Are False (PLoS Med 2005) | 开放获取 | SK-007 |
| 数字证据 | Verification Handbook 3 第 1 章 (EJC, 2020) | 免费公开 | SK-011 |
| 信息发现 | Verification Handbook 2 第 3 章：在线研究工具与调查技巧 | 免费公开 | 待提炼（SK-014） |
| 企业调查 | Verification Handbook 2 第 4 章：用数据库、域名记录调查公司 | 免费公开 | 待提炼（SK-014） |
| 数据质量 | Verification Handbook 2 第 5 章：数据库调查与数据质量核查 | 免费公开 | 待提炼（SK-015） |
| AI 安全 | OWASP LLM01:2025 Prompt Injection | CC BY-SA | SK-012 |
| 预测 | Good Judgment：Tetlock 超级预测十诫 | 公开网页 | SK-013 |

## 三、技能卡清单

| 编号 | 名称 | 英文名 | 可信度 |
|---|---|---|---|
| SK-001 | 竞争性假设分析 ACH 八步 | Analysis of Competing Hypotheses | 高（方法）；效果实证有限 |
| SK-002 | 关键假设核查 | Key Assumptions Check | 高 |
| SK-003 | 概率与信心表达规范 | Estimative Probability & Confidence Language | 高 |
| SK-004 | 报告质量自检（ICD 203 九条） | Analytic Tradecraft Standards Checklist | 高 |
| SK-005 | 证据诊断性与信息价值 | Evidence Diagnosticity & Value of Information | 高 |
| SK-006 | SAT 选用路线图（含实证边界） | Structured Analytic Techniques Roadmap | 方法高；准确率证据弱 |
| SK-007 | 研究结论可信度评估 | Research Credibility Assessment | 高 |
| SK-008 | 溯因推理 | Abduction / Inference to the Best Explanation | 高（概念） |
| SK-009 | 认知偏差自检 8 条 | Cognitive Bias Self-Check | 高 |
| SK-010 | 谬误识别清单 | Logical Fallacy Checklist | 高 |
| SK-011 | 数字内容核查与归因纪律 | Digital Content Verification | 高 |
| SK-012 | 提示注入与记忆污染防御 | Prompt Injection & Memory Poisoning Defense | 高 |
| SK-013 | 概率预测与复盘 | Probabilistic Forecasting & Review | 中高 |

统一格式（继承 SK-001）：英文名＋英文检索词 → 类型｜来源｜提炼者｜核对状态｜可信度 → 什么时候用 → 输入 → 步骤 → 输出 → 案例 → 常见错误 → 边界 → 相关技能卡 → 自测题。
标签统一为：`技能卡` / `SK-0xx` / 领域 / `Batch-01`。原先 `JIB-0xx` 标签在 SK-001 中指资料编号，在 SK-002～011 中被误用为卡号，已改正（SK-001 保留原标签）。

**质量审核结论**：13 张卡都有来源、边界和自测题。核对深度分两档：SK-003、SK-004、SK-007 的关键数字已对照已知原文复核；其余依据得到大脑总结提炼，已在卡内注明"未逐句核对原文"。未发现内容重复：SK-003 与 SK-004 同源于 ICD 203，但功能不同（前者是表达规范，后者是交付自检）。

## 四、检索验证（只在学习库内检索）

| # | 问题 | 语言 | 结果 |
|---|---|---|---|
| 1 | 怎么给竞争对手是否降价做概率预测并复盘 | 中 | SK-013 第 1 ✅ |
| 2 | 证据互相矛盾、有多种解释怎么判断 | 中 | SK-001 第 1 ✅ |
| 3 | how to check hidden assumptions before finalizing | 英 | 修复前只命中原文；正文加英文检索词后 SK-002 第 1 ✅ |
| 4 | how analysts express likelihood and confidence | 英 | 只改标题无效；正文加检索词后 SK-003 第 1 ✅ |
| 5 | evaluate whether a published research finding is credible | 英 | Ioannidis 原文第 1；SK-007 未进前 3 ⚠️ |
| 6 | 网上流传的视频怎么判断真假、是谁发的 | 中 | VH3 原文第 1；SK-011 未进前 3 ⚠️ |
| 7 | 外部网页里藏着让 AI 执行的指令怎么办 | 中 | SK-012 第 1 ✅ |
| 8 | investigate shell companies and who is behind a website | 英 | VH2 第 4、3 章第 1、2 ✅ |
| 9 | 红烧肉怎么做才好吃（无关） | 中 | 0 条 ✅ |
| 10 | best hiking trails in Switzerland（无关） | 英 | 0 条 ✅ |

- 相关问题前 3 名内有相关内容：8/8（100%）
- 目标技能卡排第 1（有对应卡的 7 题，按最终状态）：5/7（71%）
- 无关问题零召回：2/2

结论：英文检索词必须写进正文，只放标题无效。SK-007、SK-011 排名被原文压过，下一批优化，或交 Codex 做检索回归测试。

## 五、额度消耗（`get_quota` 前后对比）

| 项目 | 开始 | 结束 | 本会话 | 占日额度 |
|---|---|---|---|---|
| read | 76 | 119 | 43 | 0.2% |
| write | 33 | 82 | 49 | 0.5% |
| write_note | 20 | 31 | 11 | 1.1% |
| ai_chat | 0 | 0 | 0 | — |

观察：write_note 增量 11，恰好等于提交的链接数；纯文本笔记新建与修改计入 write。（推测，待 Codex 用脚本验证计数规则）
Claude 自身 token 消耗无法从会话内精确读取。
无任何新增付费：未使用 Firecrawl 等按次计费接口，未充值、未升级。

## 六、问题与未确认事项

1. 测试资料隔离未完成（见 `test-isolation-plan.md`），学习暂停。
2. Berkeley Protocol（OHCHR）被反爬拦截，curl 与得到大脑都拿不到；需 Jason 本地下载 PDF 后用 `getnote upload` 上传，或改由 Kimi 处理。
3. 套餐名称、存储容量 API 不返回。
4. 其余 7 个 AI 的接入未验证。
5. 得到大脑 AI 对话无开放接口，已确定采用混合方案。
