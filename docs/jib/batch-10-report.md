# JIB Memory A 第十批学习质量报告（Batch-10）

日期：2026-12-07 ｜ 负责：Claude ｜ 状态：**待审**
分工同前：得到大脑抓取并总结，Claude 选材、审核、写技能卡、做检索验证。本批按连续执行授权完成后直接提交。

## 一、数量总览

| 指标 | 数值 | 说明 |
|---|---|---|
| 候选链接 | 31 | 首轮 25 个，补充 6 个；并行验证，同时检查状态码和页面标题 |
| 404 | 3 | Mirror imaging（2 种写法）、Cognitive traps for intelligence analysis、Trade misinvoicing |
| 重定向重复 | 1 | Command and control (malware) 重定向到 Botnet，与本批已有资料重复，舍弃 |
| 替补 | 4 | Intelligence analysis management、Illicit financial flows、Know your customer、Pump and dump；Fusion center 备选未使用 |
| 提交 | 25 | |
| 合格 | 25 | 没有失败或重复 |
| 新技能卡 | 11 | SK-100～SK-110 |
| 原地更新旧卡 | 3 | SK-093、SK-094、SK-098 补充口语化中文检索词（Batch-09 遗留） |
| 技能卡累计 | 110 | |
| 资料累计 | 约 224 | |
| 新增付费 | 0 | |

## 二、资料与技能卡

| 领域 | 资料 | 技能卡 |
|---|---|---|
| 情报分析 | Intelligence assessment、Intelligence analysis management | SK-100 情报评估与分析管理 |
| 信息发现 | Domain name registrar | SK-101 域名注册商与注册历史调查 |
| 信息发现 | Data broker、Freedom of information | SK-102 数据经纪商与信息公开申请 |
| 法证会计 | Pyramid scheme、Madoff investment scandal | SK-103 传销与庞氏骗局识别 |
| 法证会计 | Know your customer、Illicit financial flows | SK-104 KYC 客户尽调与非法资金流 |
| 法证会计 | Pump and dump | SK-105 拉高出货识别 |
| 数字证据 | PDF、Office Open XML | SK-106 PDF 与 Office 文档取证 |
| 网络技术 | Denial-of-service attack、Botnet | SK-107 拒绝服务与僵尸网络识别 |
| 心理学 | Reciprocity、Foot-in-the-door、Door-in-the-face | SK-108 互惠、登门槛与以退为进 |
| 逻辑学 | False dilemma、Appeal to emotion、Ad hominem、Begging the question | SK-109 四种论证谬误 |
| 经济史 | 2010 flash crash、Lehman Brothers、Bank run、Silicon Valley Bank | SK-110 金融危机比较七 |

## 三、审核发现

1. **超出 Claude 知识范围、未核实**，相关卡已注明：
   - 麦道夫：Picard 截至 2026-08-31 追回 154.94 亿美元；
   - 域名注册商：2026 年集中度分析（头部 1% 占 51.9%）、ICANN 转移锁定期由 60 天缩为 30 天；
   - 数据经纪商：周帅/尹克成 2025 年研究；
   - KYC：英国 2024 年约 45 万账户被关、印度 2026-03 新规、Ditto ID 2026；
   - 拉高出货：Gotbit 2025 年案；
   - PDF：CVE-2025-55197；OOXML：德国 2026-03 强制使用 ODF；
   - DoS：2025–2026 年 22.2 / 31.4 Tbps 纪录；僵尸网络：Operation Endgame 2025 年后续行动；
   - 挤兑：伊朗 Bank Sepah 2025-06 网络挤兑；硅谷银行：2025 年参议院 KPMG 报告。
2. **口径需说明**：
   - 非法资金流：GFI 约 1 万亿美元/年是发展中国家外流估计，不是全球总量；
   - 雷曼："资产超 6000 亿美元"与"债务 6130 亿美元"口径不同。两处均已写进卡里。
3. **研究结论有争议**，SK-108 已注明：
   - DITF 募捐论文被附加关注声明；
   - 22 项研究的元分析显示 DITF 与 FITD 效果无显著差异；
   - 对儿童的比较研究样本小（每组 20 人）。
4. **纠正常见误读**，已写进卡里：
   - PDF 所有者密码限制很容易绕过，不能当安全措施；
   - "已签名"的 PDF 仍可能被追加内容；
   - PEP 不等于犯罪；
   - 诉诸情感和人身攻击只在与结论无关时才是谬误；
   - 闪崩不能简单归咎于单个交易员。
5. **合规处理**：
   - DoS 与僵尸网络卡只写识别和防御，不写攻击方法；
   - 拉高出货、传销、KYC 卡不提供操纵或规避方法；
   - 互惠与顺从技巧卡只用于识别防御，不用于设计话术；
   - 数据经纪商卡注明不购买个人数据，付费须经 Jason 确认；个人数据只在合法授权目的内使用。

## 四、技能卡引用检查

SK-100～SK-110 引用的编号逐条对照 `skill-card-index.md`：
- 全部真实存在，引用内容与卡名匹配。
- 引用范围包括早期卡（如 SK-010、SK-022、SK-023、SK-029、SK-032）和 Batch-09 新卡（SK-090、SK-091、SK-093、SK-094、SK-096～SK-099）。
- 每张卡都有英文检索词和中文检索词两行。
- 从本批起，中文检索词一行都带"口语说法"。

## 五、检索验证（只在学习库内搜索）

| 类型 | 结果 |
|---|---|
| 相关问题，期望资料或技能卡进入 Top3 | **10/10**（中文 8，英文 2） |
| 相关问题，技能卡排第 1 | **9/10** |
| 无关问题零召回（多肉植物冬天浇水、电饭煲煮粥水米比例） | **2/2** |

技能卡没有排第 1 的一题："website down suddenly, many unknown IPs, botnet DDoS defense"。
- DoS 资料排第 1，进入 Top3；
- SK-107 没有进入 Top3。
- 第 2、3 名是不相关的 ExifTool 和 SK-023，可能是"website down"一词匹配到了它们。
- 可以考虑给 SK-107 补充"website down / site unavailable"一类英文说法。

本批 8 个中文问题全部用口语提问，技能卡都排第 1。说明加"口语说法"有效。

Batch-09 遗留问题复测（补充口语说法后）：
- SK-093、SK-094 升到第 1；
- SK-098 仍排第 3，排在稻草人资料原文之后。

十批累计：Top3 命中 96/96，技能卡 Top1 命中 80/94，无关问题零召回 20/20。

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
| read | 528 / 20,000 | 2.6% |
| write | 428 / 10,000 | 4.3% |
| write_note | 243 / 1,000 | 24.3% |

## 八、下一步

- 给 SK-107 补充"website down"类英文说法。
- Batch-11 方向：
  - 情报分析：镜像思维与分析陷阱（换来源）、融合中心；
  - 信息发现：招聘信息分析、船舶与航班追踪（AIS/ADS-B）；
  - 法证会计：贸易洗钱（换来源）、审计失败案例；
  - 数字证据：图像取证（ELA、EXIF）、视频核查；
  - 网络技术：DNS 隧道与 C2 识别（换来源）、电子邮件基础设施；
  - 心理学：承诺一致、喜好原则、群体思维；
  - 逻辑学：诉诸无知、合成与分割谬误；
  - 经济史：1997 亚洲危机补充、LTCM 1998、2020 疫情市场冲击。
