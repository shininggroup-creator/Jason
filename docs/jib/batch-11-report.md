# JIB Memory A 第十一批学习质量报告（Batch-11）

日期：2026-12-07 ｜ 负责：Claude ｜ 状态：**待审**
分工同前：得到大脑抓取并总结，Claude 选材、审核、写技能卡、做检索验证。本批按连续执行授权完成后直接提交。

## 一、数量总览

| 指标 | 数值 | 说明 |
|---|---|---|
| 候选链接 | 30 | 首轮 26 个，补充 4 个；先对照学习队列排除已学过的主题（如 AIS、ADS-B、Groupthink、LTCM），再并行验证状态码和页面标题 |
| 404 | 1 | DNS tunneling（2 种拼写） |
| 重定向舍弃 | 1 | Digital image forensics 重定向到 Digital forensics，主题已由 SK-024 覆盖 |
| 主动舍弃 | 2 | Accounting scandals（列表页，价值低）、Fallacy of division（Fallacy of composition 已覆盖） |
| 替补 | 3 | Domain generation algorithm、Fast flux、Photo manipulation |
| 提交 | 25 | |
| 合格 | 25 | 没有失败或重复 |
| 新技能卡 | 10 | SK-111～SK-120 |
| 原地更新旧卡 | 1 | SK-107 补充"website down"类英文检索词（Batch-10 遗留） |
| 技能卡累计 | 120 | |
| 资料累计 | 约 249 | |
| 新增付费 | 0 | |

## 二、资料与技能卡

| 领域 | 资料 | 技能卡 |
|---|---|---|
| 情报分析 | Intelligence failure、Fusion center | SK-111 情报失败与融合中心 |
| 情报分析 | Cognitive bias mitigation | SK-112 认知偏差缓解 |
| 信息发现 | Employment website、Flight tracking、Satellite imagery | SK-113 招聘信息分析与航迹、卫星数据的局限（补充 SK-038、SK-042） |
| 法证会计 | Creative accounting、Satyam scandal、Luckin Coffee | SK-114 创造性会计与造假案例 |
| 数字证据 | Error level analysis、Photo manipulation、Reverse image search | SK-115 照片篡改识别与 ELA 的局限（补充 SK-019） |
| 网络技术 | Domain generation algorithm、Fast flux、DNS sinkhole | SK-116 DGA、Fast Flux 与 DNS 黑洞 |
| 网络技术 | Simple Mail Transfer Protocol | SK-117 SMTP 邮件传输与发件人伪造 |
| 心理学 | Escalation of commitment、Halo effect、Bandwagon effect | SK-118 承诺升级、晕轮效应与从众效应 |
| 逻辑学 | Argument from ignorance、Fallacy of composition、No true Scotsman | SK-119 诉诸无知、合成谬误与没有真正的苏格兰人 |
| 经济史 | Black Monday (1987)、2020 stock market crash、Archegos Capital Management | SK-120 金融危机比较八 |

## 三、审核发现

1. **换算错误**：萨蒂扬总结把 Raju 认罪金额 Rs 7,000 crore 写成"7000 亿卢比"。1 crore = 1000 万，应为 700 亿卢比。SK-114 已注明，引用时用原文写法。
2. **归类错误**：认知偏差缓解总结把沉没成本写在"赌徒谬误"条目下。SK-112 不采用该归类。
3. **数字表述不清，不引用**：晕轮效应总结中桑代克的相关系数、2023 年美颜滤镜研究的数字。SK-118 注明不引用具体数值。
4. **总结混入无关内容**：DNS sinkhole 总结里混进了维基百科募捐横幅的数字。卡中未使用。
5. **超出 Claude 知识范围、未核实**，相关卡已注明：
   - 瑞幸：2025–2026 年门店数、海外扩张、2026 年 3 月收购蓝瓶咖啡；
   - Archegos：前 CFO 2025 年 1 月判决；
   - 萨蒂扬：2025 年 12 月 Netflix 纪录片上线。
6. **口径需说明**：Archegos 亏损（《华尔街日报》称 10 天 80 亿美元，彭博称 2 天 200 亿美元），SK-120 并列两种说法。
7. **研究结论有冲突**：承诺升级中"个人责任"的作用存在相反结论（Davis & Bobko 1986），SK-118 已注明。
8. **合规处理**：
   - DGA 总结含示例代码，SK-116 不收录，只写识别和防御；
   - SMTP 卡不写伪造方法；
   - 图片卡只用于核查；
   - 招聘信息卡只分析公司层面，不收集个人简历；付费影像须经 Jason 批准。

## 四、技能卡引用检查

SK-111～SK-120 引用的编号逐条对照 `skill-card-index.md`：
- 全部真实存在，引用内容与卡名匹配。
- 本批特意引用了已有的同主题旧卡，避免重复：
  - SK-019 反向图片搜索；
  - SK-038 卫星影像判读；
  - SK-042 船舶与航班追踪；
  - SK-062 邮件头分析。
- 也引用了 Batch-10 新卡：SK-100、SK-103、SK-107、SK-108、SK-109、SK-110。
- 每张卡都有英文检索词和带"口语说法"的中文检索词两行。

## 五、检索验证（只在学习库内搜索）

| 类型 | 结果 |
|---|---|
| 相关问题，期望资料或技能卡进入 Top3 | **10/10**（中文 7，英文 3） |
| 相关问题，技能卡排第 1 | **10/10** |
| 无关问题零召回（宝宝第一次剪头发、羊毛衫起球） | **2/2** |

Batch-10 遗留问题复测："website down suddenly, many unknown IPs, botnet DDoS defense"。SK-107 补充英文说法后由未进 Top3 升到第 1。

十一批累计：Top3 命中 106/106，技能卡 Top1 命中 90/104，无关问题零召回 22/22。

## 六、测试隔离检查

- 本批只使用了以下调用：
  - 学习库内搜索；
  - 学习库笔记列表；
  - 读取本批提交的笔记；
  - 保存和更新笔记；
  - 查询额度。
- 没有使用账号级搜索、账号级列表或发芽报告。
- 没有打开任何测试知识库。

## 七、额度（全天累计）

| 类型 | 已用 / 日额度 | 占比 |
|---|---|---|
| read | 553 / 20,000 | 2.8% |
| write | 464 / 10,000 | 4.6% |
| write_note | 268 / 1,000 | 26.8% |

## 八、下一步

- 资料约 249 份，已接近第一阶段目标（250–400 份）下限。
- 建议下一批起穿插做一次**全库回顾**：
  - 抽查早期卡（Batch-01～04）的检索词是否需要补口语说法；
  - 检查重复主题。
- Batch-12 方向：
  - 情报分析：分析写作中的概率用语回顾、情报与决策者关系；
  - 信息发现：法院判决文书、海事与港口数据、学术论文检索；
  - 法证会计：审计失败（安达信）、关联交易识别；
  - 数字证据：视频元数据与时间线核查、日志分析；
  - 网络技术：DNS over HTTPS、证书吊销与 OCSP；
  - 心理学：权威服从（米尔格拉姆）、旁观者效应；
  - 逻辑学：循环定义、错误类比、赌徒谬误；
  - 经济史：1907 恐慌补充、2001 安然后监管改革（SOX）、2008 冰岛补充。
