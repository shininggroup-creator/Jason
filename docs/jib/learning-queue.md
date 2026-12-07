# JIB 学习队列（Batch-02 候选）

状态：**Batch-02 已执行**（2026-12-07，Jason 决定在流程隔离下继续学习）｜ 维护：Claude ｜ 链接验证日期：2026-12-07（curl，HTTP 状态码）
说明：HTTP 200 只代表链接有效，不代表得到大脑能抓到正文（反爬页同样可能返回 200）。提交后必须读取总结确认。

状态取值：待筛选 / 待学习 / 处理中 / 待审核 / 已保存 / 已验证 / 失败 / 暂缓

## 一、已验证可提交（HTTP 200）

| # | 领域 | 资料 | URL | 状态 |
|---|---|---|---|---|
| 1 | 信息发现 | VH2 第2章：在线调查人物的 who/where/when | https://datajournalism.com/read/handbook/verification-2/2-using-online-research-methods-to-investigate-the-who-where-and-when-of-a-person | 已保存 |
| 2 | 数字证据 | VH2 第6章：通过 UGC 核查积累专业能力 | https://datajournalism.com/read/handbook/verification-2/6-building-expertise-through-ugc-verification | 已保存 |
| 3 | 企业调查 | VH2 案例3：多语言、多拼写环境下检索公司 | https://datajournalism.com/read/handbook/verification-2/case-study-3-navigating-multiple-languages-and-spellings-to-search-for-companies-in-the-middle-east | 已保存 |
| 4 | 数字证据 | Verification Handbook 第1版（目录页，需展开到章节） | https://datajournalism.com/read/handbook/verification-1 | 待筛选 |
| 5 | 信息发现 | Google 搜索运算符官方说明 | https://support.google.com/websearch/answer/2466433 | 已保存 |
| 6 | 互联网档案 | Wayback Machine API | https://archive.org/help/wayback_api.php | 已保存 |
| 7 | 学术检索 | OpenAlex 文档 | https://docs.openalex.org/ | 已保存 |
| 8 | 学术检索 | Crossref REST API | https://www.crossref.org/documentation/retrieve-metadata/rest-api/ | 已保存 |
| 9 | 因果推断 | SEP: Causal Models | https://plato.stanford.edu/entries/causal-models/ | 已保存 |
| 10 | 逻辑学 | SEP: Informal Logic | https://plato.stanford.edu/entries/logic-informal/ | 已保存 |
| 11 | 科学方法 | SEP: Scientific Method | https://plato.stanford.edu/entries/scientific-method/ | 已保存 |
| 12 | 网络技术 | MDN: An overview of HTTP | https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Overview | 已保存 |
| 13 | 域名调查 | ICANN RDAP 说明 | https://www.icann.org/rdap | 已保存 |
| 14 | 数字取证 | NIST SP 800-86 取证技术整合指南 | https://csrc.nist.gov/pubs/sp/800/86/final | 已保存（网页版仅介绍页；已改交 PDF：nvlpubs.nist.gov/…/nistspecialpublication800-86.pdf） |
| 15 | 网络安全 | MITRE ATT&CK 资源页 | https://attack.mitre.org/resources/ | 待筛选 |
| 16 | 经济历史数据 | JST Macrohistory Database | https://www.macrohistory.net/database/ | 已保存 |
| 17 | 经济历史数据 | Maddison Project Database | https://www.rug.nl/ggdc/historicaldevelopment/maddison/ | 已保存 |
| 18 | 金融危机史 | Reinhart & Rogoff, This Time is Different (NBER WP 13882) | https://www.nber.org/papers/w13882 | 已保存 |
| 19 | 心理学 | Noba: Persuasion: So Easily Fooled | https://nobaproject.com/modules/persuasion-so-easily-fooled | 已保存 |
| 20 | 心理学复现 | Open Science Collaboration 2015 复现项目（OSF） | https://osf.io/ezcuj/ | 待筛选 |
| 21 | 数字证据 | Bellingcat 反向图片搜索指南 | https://www.bellingcat.com/resources/how-tos/2019/12/26/guide-to-using-reverse-image-search-for-investigations/ | 已保存 |
| 22 | 网络档案 | Common Crawl 入门 | https://commoncrawl.org/get-started | 已保存 |

## 二、去重排除（已在学习库中）

| 资料 | 原因 |
|---|---|
| SEP: Bayesian Epistemology | 已学（Batch-01） |
| CIA: Psychology of Intelligence Analysis | 已学（Batch-01） |

## 三、链接失效 / 被拦截（暂缓，需替代来源）

| 资料 | URL | 状态码 | 处理 |
|---|---|---|---|
| Berkeley Protocol (OHCHR) | ohchr.org PDF | 403 | Jason 本地下载后上传，或交 Kimi |
| SEC EDGAR 全文检索 FAQ | sec.gov | 403 | SEC 要求声明 User-Agent；交 Codex 用合规方式获取 |
| UK PHIA Probability Yardstick | gov.uk | 404 | 找新地址 |
| FRED / ALFRED API 文档 | stlouisfed.org | 超时 | 稍后重试 |
| GIJN 企业调查指南 | gijn.org | 403 | 找镜像或交 Gemini 查找 |
| Noba: Heuristics | nobaproject.com | 404 | 找正确模块地址 |

## 四、仍需补充的方向（第一阶段规划 250–400 份）

情报分析（Pherson & Heuer 等 SAT 教材的公开部分、情报失败案例）、心理学元分析与复现研究、逻辑学教材（forall x 等开放教材）、HTTP/DNS/证书透明度、数字证据保全与哈希、1826 年至今重大经济事件一手数据与研究、法证会计与商业欺诈识别。
资料发现交 Gemini 协助；超长文献交 Kimi 预处理。

## 五、Batch-03（2026-12-07，已执行）

| # | 领域 | 资料 | URL | 状态 |
|---|---|---|---|---|
| 1 | 情报分析 | Admiralty Code | https://en.wikipedia.org/wiki/Admiralty_code | 已保存 |
| 2 | 情报分析 | SEP: Testimony | https://plato.stanford.edu/entries/testimony-episprob/ | 已保存 |
| 3 | 逻辑学 | SEP: Confirmation | https://plato.stanford.edu/entries/confirmation/ | 已保存 |
| 4 | 逻辑学 | SEP: Evidence | https://plato.stanford.edu/entries/evidence/ | 已保存 |
| 5 | 网络技术 | How CT Works | https://certificate.transparency.dev/howctworks/ | 已保存 |
| 6 | 网络技术 | Domain Name System | https://en.wikipedia.org/wiki/Domain_Name_System | 已保存 |
| 7 | 网络技术 | MDN HTTP 状态码 | https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Status | 已保存 |
| 8 | 法证会计 | Benford's law | https://en.wikipedia.org/wiki/Benford%27s_law | 已保存 |
| 9 | 法证会计 | SEC 庞氏骗局 | https://www.investor.gov/protect-your-investments/fraud/types-fraud/ponzi-scheme | 已保存 |
| 10 | 法证会计 | ACFE Fraud Tree | https://www.acfe.com/fraud-resources/fraud-tree | 失败（得到大脑抓到 404，已隔离） |
| 11 | 法证会计 | Beneish M-score | https://en.wikipedia.org/wiki/Beneish_M-score | 已保存 |
| 12 | 心理学 | Noba: Eyewitness Testimony | https://nobaproject.com/modules/eyewitness-testimony-and-memory-biases | 已保存 |
| 13 | 心理学 | Noba: Conformity and Obedience | https://nobaproject.com/modules/conformity-and-obedience | 已保存 |
| 14 | 科学方法 | Replication crisis | https://en.wikipedia.org/wiki/Replication_crisis | 已保存（替代原队列 #20 OSF） |
| 15–19 | 经济史 | Federal Reserve History 五篇 | federalreservehistory.org/essays/… | 已保存 |
| 20 | 信息发现 | Bellingcat First Steps | https://www.bellingcat.com/resources/2021/11/09/first-steps-to-getting-started-in-open-source-research/ | 已保存 |

验证未通过（暂缓）：Cloudflare 学习中心 DNS/SSL（403）、ODNI ICD 206 PDF（403）、MITRE ATT&CK 入门页（只返回跳转壳）。
