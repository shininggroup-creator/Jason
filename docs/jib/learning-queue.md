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

## 六、Batch-04（2026-12-07，已执行）

| # | 领域 | 资料 | URL | 状态 |
|---|---|---|---|---|
| 1 | 数字证据 | VH1 第2章 核实标准 | https://datajournalism.com/read/handbook/verification-1/verification-fundamentals-rules-to-live-by/2-verification-fundamentals-rules-to-live-by | 已保存 |
| 2 | 数字证据 | VH1 第3章 UGC 核实 | https://datajournalism.com/read/handbook/verification-1/verifying-user-generated-content/3-verifying-user-generated-content | 已保存 |
| 3 | 数字证据 | VH1 第9章 核实流程与清单 | https://datajournalism.com/read/handbook/verification-1/creating-a-verification-process-and-checklists/9-creating-a-verification-process-and-checklists | 已保存 |
| 4 | 数字证据 | VH1 Types of online fakes | https://datajournalism.com/read/handbook/verification-1/additional-materials/types-of-online-fakes | 已保存 |
| 5 | 情报分析 | 9·11 委员会报告第11章 | https://www.9-11commission.gov/report/911Report_Ch11.htm | 已保存 |
| 6 | 情报分析 | 9·11 委员会报告第8章 | https://www.9-11commission.gov/report/911Report_Ch8.htm | 已保存 |
| 7 | 情报分析 | Curveball (informant) | https://en.wikipedia.org/wiki/Curveball_(informant) | 已保存 |
| 8 | 情报分析 | Agranat Commission | https://en.wikipedia.org/wiki/Agranat_Commission | 失败（一直停在生成中，已隔离） |
| 9 | 经济史 | Panic of 1825 | https://en.wikipedia.org/wiki/Panic_of_1825 | 已保存 |
| 10 | 经济史 | Panic of 1873 | https://en.wikipedia.org/wiki/Panic_of_1873 | 已保存 |
| 11 | 经济史 | 1997 Asian financial crisis | https://en.wikipedia.org/wiki/1997_Asian_financial_crisis | 已保存 |
| 12 | 经济史 | 美联储历史：1987 股灾 | https://www.federalreservehistory.org/essays/stock-market-crash-of-1987 | 已保存 |
| 13 | 经济史 | Dot-com bubble | https://en.wikipedia.org/wiki/Dot-com_bubble | 已保存 |
| 14 | 信息发现 | Google Earth 历史影像帮助 | https://support.google.com/earth/answer/148094 | 已保存 |
| 15 | 信息发现 | Imagery intelligence | https://en.wikipedia.org/wiki/Imagery_intelligence | 已保存 |
| 16 | 心理学 | Confirmation bias | https://en.wikipedia.org/wiki/Confirmation_bias | 已保存 |
| 17 | 逻辑学 | SEP: Bounded Rationality | https://plato.stanford.edu/entries/bounded-rationality/ | 已保存 |
| 18 | 逻辑学 | SEP: Analogy | https://plato.stanford.edu/entries/reasoning-analogy/ | 已保存 |
| 19 | 预测 | Reference class forecasting | https://en.wikipedia.org/wiki/Reference_class_forecasting | 已保存 |
| 20 | 数字证据 | Exif | https://en.wikipedia.org/wiki/Exif | 失败（一直停在生成中，已隔离） |
| 21 | 网络技术 | Automatic identification system | https://en.wikipedia.org/wiki/Automatic_identification_system | 已保存 |
| 22 | 网络技术 | ADS-B | https://en.wikipedia.org/wiki/Automatic_Dependent_Surveillance%E2%80%93Broadcast | 已保存 |
| 23 | 法证会计 | Panama Papers | https://en.wikipedia.org/wiki/Panama_Papers | 已保存 |

验证未通过（暂缓）：openownership.org（403）。

## 七、Batch-05（2026-12-07，已执行）

| # | 领域 | 资料 | URL | 状态 |
|---|---|---|---|---|
| 1 | 数字证据 | VH1 第 4 章 Verifying Images | https://datajournalism.com/read/handbook/verification-1/verifying-images/4-verifying-images | 已保存 |
| 2 | 数字证据 | VH1 第 5 章 Verifying Video | https://datajournalism.com/read/handbook/verification-1/verifying-video/5-verifying-video | 已保存 |
| 3 | 情报分析 | Iraq Intelligence Commission | https://en.wikipedia.org/wiki/Iraq_Intelligence_Commission | 已保存 |
| 4 | 情报分析 | Yom Kippur War（替代 Agranat） | https://en.wikipedia.org/wiki/Yom_Kippur_War | 已保存 |
| 5 | 数字取证 | ExifTool 官网（替代 Exif 词条） | https://exiftool.org/ | 已保存 |
| 6 | 数字取证 | Cryptographic hash function | https://en.wikipedia.org/wiki/Cryptographic_hash_function | 已保存 |
| 7 | 数字取证 | Chain of custody | https://en.wikipedia.org/wiki/Chain_of_custody | 已保存 |
| 8 | 数字取证 | NIST SP 800-101r1（PDF） | https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-101r1.pdf | 已保存 |
| 9 | 经济史 | Wall Street crash of 1929 | https://en.wikipedia.org/wiki/Wall_Street_crash_of_1929 | 已保存 |
| 10 | 经济史 | Stagflation | https://en.wikipedia.org/wiki/Stagflation | 已保存 |
| 11 | 经济史 | Latin American debt crisis | https://en.wikipedia.org/wiki/Latin_American_debt_crisis | 已保存 |
| 12 | 经济史 | Japanese asset price bubble | https://en.wikipedia.org/wiki/Japanese_asset_price_bubble | 已保存 |
| 13 | 经济史 | Long-Term Capital Management | https://en.wikipedia.org/wiki/Long-Term_Capital_Management | 已保存 |
| 14 | 逻辑学 | SEP: The Problem of Induction | https://plato.stanford.edu/entries/induction-problem/ | 已保存 |
| 15 | 心理学 | Base rate fallacy | https://en.wikipedia.org/wiki/Base_rate_fallacy | 已保存 |
| 16 | 心理学 | Anchoring effect | https://en.wikipedia.org/wiki/Anchoring_effect | 已保存 |
| 17 | 心理学 | Availability heuristic | https://en.wikipedia.org/wiki/Availability_heuristic | 已保存 |
| 18 | 心理学 | Groupthink | https://en.wikipedia.org/wiki/Groupthink | 已保存 |
| 19 | 情报分析 | Operation Fortitude | https://en.wikipedia.org/wiki/Operation_Fortitude | 已保存 |
| 20 | 情报分析 | Denial and deception | https://en.wikipedia.org/wiki/Denial_and_deception | 已保存 |
| 21 | 网络技术 | Internet geolocation | https://en.wikipedia.org/wiki/Internet_geolocation | 已保存 |
| 22 | 网络技术 | Autonomous system (Internet) | https://en.wikipedia.org/wiki/Autonomous_system_(Internet) | 已保存 |
| 23 | 法证会计 | Enron scandal | https://en.wikipedia.org/wiki/Enron_scandal | 已保存 |
| 24 | 法证会计 | Wirecard scandal | https://en.wikipedia.org/wiki/Wirecard_scandal | 已保存 |
| 25 | 预测 | The Good Judgment Project | https://en.wikipedia.org/wiki/The_Good_Judgment_Project | 已保存 |
| 26 | 信息发现 | Bellingcat: A Beginner's Guide to Geolocating Videos（2014） | https://www.bellingcat.com/resources/how-tos/2014/07/09/a-beginners-guide-to-geolocation/ | 已保存 |

26 个链接提交前全部并行验证（均返回 200），抓取 26/26 成功。

## 八、Batch-06（2026-12-07，已执行）

| # | 领域 | 资料 | URL | 状态 |
|---|---|---|---|---|
| 1 | 情报分析 | Intelligence analysis | https://en.wikipedia.org/wiki/Intelligence_analysis | 已保存 |
| 2 | 情报分析 | Red team | https://en.wikipedia.org/wiki/Red_team | 已保存 |
| 3 | 情报分析 | Pre-mortem | https://en.wikipedia.org/wiki/Pre-mortem | 已保存 |
| 4 | 信息发现 | Social bot | https://en.wikipedia.org/wiki/Social_bot | 已保存 |
| 5 | 信息发现 | Sockpuppet (Internet) | https://en.wikipedia.org/wiki/Sockpuppet_(Internet) | 已保存 |
| 6 | 信息发现 | Astroturfing | https://en.wikipedia.org/wiki/Astroturfing | 已保存 |
| 7 | 信息发现 | Coordinated inauthentic behavior | https://en.wikipedia.org/wiki/Coordinated_inauthentic_behavior | 重复（重定向到 Astroturfing，已打「重复资料-隔离」并移出学习库，未删除） |
| 8 | 网络技术 | BGP hijacking | https://en.wikipedia.org/wiki/BGP_hijacking | 已保存 |
| 9 | 网络技术 | Email authentication | https://en.wikipedia.org/wiki/Email_authentication | 已保存 |
| 10 | 网络技术 | WHOIS | https://en.wikipedia.org/wiki/WHOIS | 已保存 |
| 11 | 网络技术 | Web tracking | https://en.wikipedia.org/wiki/Web_tracking | 已保存 |
| 12 | 心理学 | Overconfidence effect | https://en.wikipedia.org/wiki/Overconfidence_effect | 已保存 |
| 13 | 心理学 | Framing effect | https://en.wikipedia.org/wiki/Framing_effect_(psychology) | 已保存 |
| 14 | 心理学 | Hindsight bias | https://en.wikipedia.org/wiki/Hindsight_bias | 已保存 |
| 15 | 心理学 | Illusory truth effect | https://en.wikipedia.org/wiki/Illusory_truth_effect | 已保存 |
| 16 | 经济史 | South Sea Company | https://en.wikipedia.org/wiki/South_Sea_Company | 已保存 |
| 17 | 经济史 | Mississippi Company | https://en.wikipedia.org/wiki/Mississippi_Company | 已保存 |
| 18 | 经济史 | Overend, Gurney and Company | https://en.wikipedia.org/wiki/Overend,_Gurney_and_Company | 已保存 |
| 19 | 经济史 | Savings and loan crisis | https://en.wikipedia.org/wiki/Savings_and_loan_crisis | 已保存 |
| 20 | 经济史 | Euro area crisis | https://en.wikipedia.org/wiki/Euro_area_crisis | 已保存 |
| 21 | 逻辑学 | Simpson's paradox | https://en.wikipedia.org/wiki/Simpson%27s_paradox | 已保存 |
| 22 | 逻辑学 | Regression toward the mean | https://en.wikipedia.org/wiki/Regression_toward_the_mean | 已保存 |
| 23 | 逻辑学 | Survivorship bias | https://en.wikipedia.org/wiki/Survivorship_bias | 已保存 |
| 24 | 逻辑学 | Misuse of statistics | https://en.wikipedia.org/wiki/Misuse_of_statistics | 已保存 |
| 25 | 信息发现 | Open-source intelligence | https://en.wikipedia.org/wiki/Open-source_intelligence | 已保存 |

25 个链接全部验证通过（200）；24 份有效，1 份为重定向重复。教训：Wikipedia 链接提交前还要检查页面标题，防止重定向重复。

## 九、Batch-07（2026-12-07，已执行）

| # | 领域 | 资料 | URL | 状态 |
|---|---|---|---|---|
| 1 | 情报分析 | Scenario planning | https://en.wikipedia.org/wiki/Scenario_planning | 已保存 |
| 2 | 信息发现 | Web search engine（重定向到 Search engine） | https://en.wikipedia.org/wiki/Web_search_engine | 已保存 |
| 3 | 信息发现 | Beneficial ownership | https://en.wikipedia.org/wiki/Beneficial_ownership | 已保存 |
| 4 | 信息发现 | Companies House | https://en.wikipedia.org/wiki/Companies_House | 已保存 |
| 5 | 信息发现 | Shell corporation | https://en.wikipedia.org/wiki/Shell_corporation | 已保存 |
| 6 | 数字证据 | Deepfake | https://en.wikipedia.org/wiki/Deepfake | 已保存 |
| 7 | 网络技术 | Transport Layer Security | https://en.wikipedia.org/wiki/Transport_Layer_Security | 已保存 |
| 8 | 网络技术 | Content delivery network | https://en.wikipedia.org/wiki/Content_delivery_network | 已保存 |
| 9 | 心理学 | Motivated reasoning | https://en.wikipedia.org/wiki/Motivated_reasoning | 已保存 |
| 10 | 心理学 | Belief perseverance | https://en.wikipedia.org/wiki/Belief_perseverance | 已保存 |
| 11 | 心理学 | Cognitive dissonance | https://en.wikipedia.org/wiki/Cognitive_dissonance | 已保存 |
| 12 | 心理学 | Dunning–Kruger effect | https://en.wikipedia.org/wiki/Dunning%E2%80%93Kruger_effect | 已保存 |
| 13 | 心理学 | Sunk cost | https://en.wikipedia.org/wiki/Sunk_cost | 已保存 |
| 14 | 逻辑学 | p-value | https://en.wikipedia.org/wiki/P-value | 已保存 |
| 15 | 逻辑学 | Statistical significance | https://en.wikipedia.org/wiki/Statistical_significance | 已保存 |
| 16 | 逻辑学 | Occam's razor | https://en.wikipedia.org/wiki/Occam%27s_razor | 已保存 |
| 17 | 逻辑学 | Fermi problem | https://en.wikipedia.org/wiki/Fermi_problem | 已保存 |
| 18 | 数字证据 | Geographic information system | https://en.wikipedia.org/wiki/Geographic_information_system | 已保存 |
| 19 | 经济史 | Tulip mania | https://en.wikipedia.org/wiki/Tulip_mania | 已保存 |
| 20 | 经济史 | Panic of 1837 | https://en.wikipedia.org/wiki/Panic_of_1837 | 已保存 |
| 21 | 经济史 | Panic of 1890（重定向到 Baring crisis） | https://en.wikipedia.org/wiki/Panic_of_1890 | 已保存 |
| 22 | 经济史 | Mexican peso crisis | https://en.wikipedia.org/wiki/Mexican_peso_crisis | 已保存 |
| 23 | 经济史 | 1998 Russian financial crisis | https://en.wikipedia.org/wiki/Russian_financial_crisis_(1998) | 已保存 |
| 24 | 经济史 | 1998–2002 Argentine great depression | https://en.wikipedia.org/wiki/1998%E2%80%932002_Argentine_great_depression | 已保存 |

候选 25 个全部验证通过（200，并检查页面标题）。Indicator (statistics) 与预警主题无关，未提交；两处重定向指向库中没有的页面，保留提交。抓取 24/24 成功。

## 十、Batch-08（2026-12-07，已执行）

| # | 领域 | 资料 | URL | 状态 |
|---|---|---|---|---|
| 1 | 情报分析 | BLUF (communication) | https://en.wikipedia.org/wiki/BLUF_(communication) | 已保存 |
| 2 | 情报分析 | Devil's advocate | https://en.wikipedia.org/wiki/Devil%27s_advocate | 已保存 |
| 3 | 情报分析 | Black swan theory | https://en.wikipedia.org/wiki/Black_swan_theory | 已保存 |
| 4 | 信息发现 | Government procurement | https://en.wikipedia.org/wiki/Government_procurement | 已保存 |
| 5 | 信息发现 | PACER (law) | https://en.wikipedia.org/wiki/PACER_(law) | 已保存 |
| 6 | 信息发现 | Patent search（重定向到 Prior art） | https://en.wikipedia.org/wiki/Patent_search | 已保存 |
| 7 | 数字证据 | Audio forensics | https://en.wikipedia.org/wiki/Audio_forensics | 已保存 |
| 8 | 数字证据 | Electrical network frequency analysis | https://en.wikipedia.org/wiki/Electrical_network_frequency_analysis | 已保存 |
| 9 | 数字证据 | Questioned document examination | https://en.wikipedia.org/wiki/Questioned_document_examination | 已保存 |
| 10 | 网络技术 | Tor (network) | https://en.wikipedia.org/wiki/Tor_(network) | 已保存 |
| 11 | 网络技术 | IPv6 address | https://en.wikipedia.org/wiki/IPv6_address | 已保存 |
| 12 | 心理学 | Affect heuristic | https://en.wikipedia.org/wiki/Affect_heuristic | 已保存 |
| 13 | 心理学 | Loss aversion | https://en.wikipedia.org/wiki/Loss_aversion | 已保存 |
| 14 | 心理学 | Prospect theory | https://en.wikipedia.org/wiki/Prospect_theory | 已保存 |
| 15 | 逻辑学 | Correlation does not imply causation | https://en.wikipedia.org/wiki/Correlation_does_not_imply_causation | 已保存 |
| 16 | 逻辑学 | Ecological fallacy | https://en.wikipedia.org/wiki/Ecological_fallacy | 已保存 |
| 17 | 经济史 | Long Depression | https://en.wikipedia.org/wiki/Long_Depression | 已保存 |
| 18 | 经济史 | Early 1990s depression in Finland | https://en.wikipedia.org/wiki/Early_1990s_depression_in_Finland | 已保存 |
| 19 | 经济史 | 2008–2011 Icelandic financial crisis | https://en.wikipedia.org/wiki/2008%E2%80%932011_Icelandic_financial_crisis | 已保存 |
| 20 | 逻辑学 | Cherry picking | https://en.wikipedia.org/wiki/Cherry_picking | 已保存 |
| 21 | 逻辑学 | Goodhart's law | https://en.wikipedia.org/wiki/Goodhart%27s_law | 已保存 |
| 22 | 信息发现 | Public records | https://en.wikipedia.org/wiki/Public_records | 已保存 |
| 23 | 网络技术 | Phishing | https://en.wikipedia.org/wiki/Phishing | 已保存 |
| 24 | 网络技术 | Typosquatting | https://en.wikipedia.org/wiki/Typosquatting | 已保存 |

候选 27 个：Dot-com bubble 与库中已有资料重复，未提交；Swedish banking crisis 两种写法都返回 404，改用 Early 1990s depression in Finland；Panic of 1873 已在库中，未重复提交。抓取 24/24 成功。


## 十一、Batch-09（2026-12-07，已执行）

| # | 领域 | 资料 | URL | 状态 |
|---|---|---|---|---|
| 1 | 情报分析 | Intelligence cycle | https://en.wikipedia.org/wiki/Intelligence_cycle | 已保存 |
| 2 | 情报分析 | Competitive intelligence | https://en.wikipedia.org/wiki/Competitive_intelligence | 已保存 |
| 3 | 信息发现 | International sanctions | https://en.wikipedia.org/wiki/International_sanctions | 已保存 |
| 4 | 信息发现 | Office of Foreign Assets Control | https://en.wikipedia.org/wiki/Office_of_Foreign_Assets_Control | 已保存 |
| 5 | 信息发现 | Export control | https://en.wikipedia.org/wiki/Export_control | 已保存 |
| 6 | 信息发现 | Bill of lading | https://en.wikipedia.org/wiki/Bill_of_lading | 已保存 |
| 7 | 信息发现 | Harmonized System | https://en.wikipedia.org/wiki/Harmonized_System | 已保存 |
| 8 | 法证会计 | Money laundering | https://en.wikipedia.org/wiki/Money_laundering | 已保存 |
| 9 | 数字证据 | Metadata | https://en.wikipedia.org/wiki/Metadata | 已保存 |
| 10 | 数字证据 | Steganography | https://en.wikipedia.org/wiki/Steganography | 已保存 |
| 11 | 数字证据 | Steganalysis | https://en.wikipedia.org/wiki/Steganalysis | 已保存 |
| 12 | 网络技术 | Virtual private network | https://en.wikipedia.org/wiki/Virtual_private_network | 已保存 |
| 13 | 网络技术 | Proxy server | https://en.wikipedia.org/wiki/Proxy_server | 已保存 |
| 14 | 网络技术 | Malware | https://en.wikipedia.org/wiki/Malware | 已保存 |
| 15 | 网络技术 | Indicator of compromise | https://en.wikipedia.org/wiki/Indicator_of_compromise | 已保存 |
| 16 | 心理学 | Social proof | https://en.wikipedia.org/wiki/Social_proof | 已保存 |
| 17 | 心理学 | Authority bias | https://en.wikipedia.org/wiki/Authority_bias | 已保存 |
| 18 | 心理学 | Scarcity (social psychology) | https://en.wikipedia.org/wiki/Scarcity_(social_psychology) | 已保存 |
| 19 | 心理学 | Confidence trick（重定向到 Scam） | https://en.wikipedia.org/wiki/Confidence_trick | 已保存 |
| 20 | 逻辑学 | Slippery slope | https://en.wikipedia.org/wiki/Slippery_slope | 已保存 |
| 21 | 逻辑学 | Straw man | https://en.wikipedia.org/wiki/Straw_man | 已保存 |
| 22 | 逻辑学 | Argument from authority | https://en.wikipedia.org/wiki/Argument_from_authority | 已保存 |
| 23 | 经济史 | 2015–2016 Chinese stock market turbulence | https://en.wikipedia.org/wiki/2015%E2%80%932016_Chinese_stock_market_turbulence | 已保存 |
| 24 | 经济史 | September 2022 United Kingdom mini-budget | https://en.wikipedia.org/wiki/September_2022_United_Kingdom_mini-budget | 已保存 |
| 25 | 经济史 | Black Wednesday | https://en.wikipedia.org/wiki/Black_Wednesday | 已保存 |

候选 26 个：Indications and warnings（试了 3 种写法）、Trade-based money laundering（2 种写法）、2022 United Kingdom gilt crisis 返回 404。处理：I&W 放弃，相关内容由情报循环资料覆盖；TBML 改用 Money laundering；国债危机改用 September 2022 United Kingdom mini-budget。抓取 25/25 成功。

## 十二、Batch-10（2026-12-07，已执行）

| # | 领域 | 资料 | URL | 状态 |
|---|---|---|---|---|
| 1 | 情报分析 | Intelligence assessment | https://en.wikipedia.org/wiki/Intelligence_assessment | 已保存 |
| 2 | 情报分析 | Intelligence analysis management | https://en.wikipedia.org/wiki/Intelligence_analysis_management | 已保存 |
| 3 | 信息发现 | Domain name registrar | https://en.wikipedia.org/wiki/Domain_name_registrar | 已保存 |
| 4 | 信息发现 | Data broker | https://en.wikipedia.org/wiki/Data_broker | 已保存 |
| 5 | 信息发现 | Freedom of information | https://en.wikipedia.org/wiki/Freedom_of_information | 已保存 |
| 6 | 法证会计 | Pyramid scheme | https://en.wikipedia.org/wiki/Pyramid_scheme | 已保存 |
| 7 | 法证会计 | Madoff investment scandal | https://en.wikipedia.org/wiki/Madoff_investment_scandal | 已保存 |
| 8 | 法证会计 | Illicit financial flows | https://en.wikipedia.org/wiki/Illicit_financial_flows | 已保存 |
| 9 | 法证会计 | Know your customer | https://en.wikipedia.org/wiki/Know_your_customer | 已保存 |
| 10 | 法证会计 | Pump and dump | https://en.wikipedia.org/wiki/Pump_and_dump | 已保存 |
| 11 | 数字证据 | PDF | https://en.wikipedia.org/wiki/PDF | 已保存 |
| 12 | 数字证据 | Office Open XML | https://en.wikipedia.org/wiki/Office_Open_XML | 已保存 |
| 13 | 网络技术 | Denial-of-service attack | https://en.wikipedia.org/wiki/Denial-of-service_attack | 已保存 |
| 14 | 网络技术 | Botnet | https://en.wikipedia.org/wiki/Botnet | 已保存 |
| 15 | 心理学 | Reciprocity (social psychology) | https://en.wikipedia.org/wiki/Reciprocity_(social_psychology) | 已保存 |
| 16 | 心理学 | Foot-in-the-door technique | https://en.wikipedia.org/wiki/Foot-in-the-door_technique | 已保存 |
| 17 | 心理学 | Door-in-the-face technique | https://en.wikipedia.org/wiki/Door-in-the-face_technique | 已保存 |
| 18 | 逻辑学 | False dilemma | https://en.wikipedia.org/wiki/False_dilemma | 已保存 |
| 19 | 逻辑学 | Appeal to emotion | https://en.wikipedia.org/wiki/Appeal_to_emotion | 已保存 |
| 20 | 逻辑学 | Ad hominem | https://en.wikipedia.org/wiki/Ad_hominem | 已保存 |
| 21 | 逻辑学 | Begging the question | https://en.wikipedia.org/wiki/Begging_the_question | 已保存 |
| 22 | 经济史 | 2010 flash crash | https://en.wikipedia.org/wiki/2010_flash_crash | 已保存 |
| 23 | 经济史 | Bankruptcy of Lehman Brothers | https://en.wikipedia.org/wiki/Bankruptcy_of_Lehman_Brothers | 已保存 |
| 24 | 经济史 | Bank run | https://en.wikipedia.org/wiki/Bank_run | 已保存 |
| 25 | 经济史 | Collapse of Silicon Valley Bank | https://en.wikipedia.org/wiki/Collapse_of_Silicon_Valley_Bank | 已保存 |

候选 31 个（首轮 25、补充 6）：Mirror imaging（2 种写法）、Cognitive traps for intelligence analysis、Trade misinvoicing 返回 404；Command and control (malware) 重定向到 Botnet，重复舍弃。替补 Intelligence analysis management、Illicit financial flows、Know your customer、Pump and dump；Fusion center 备选未使用。抓取 25/25 成功。

## 十三、Batch-11（2026-12-07，已执行）

| # | 领域 | 资料 | URL | 状态 |
|---|---|---|---|---|
| 1 | 情报分析 | Fusion center | https://en.wikipedia.org/wiki/Fusion_center | 已保存 |
| 2 | 情报分析 | Intelligence failure | https://en.wikipedia.org/wiki/Intelligence_failure | 已保存 |
| 3 | 情报分析 | Cognitive bias mitigation | https://en.wikipedia.org/wiki/Cognitive_bias_mitigation | 已保存 |
| 4 | 信息发现 | Flight tracking | https://en.wikipedia.org/wiki/Flight_tracking | 已保存 |
| 5 | 信息发现 | Employment website | https://en.wikipedia.org/wiki/Employment_website | 已保存 |
| 6 | 信息发现 | Satellite imagery | https://en.wikipedia.org/wiki/Satellite_imagery | 已保存 |
| 7 | 法证会计 | Satyam scandal | https://en.wikipedia.org/wiki/Satyam_scandal | 已保存 |
| 8 | 法证会计 | Creative accounting | https://en.wikipedia.org/wiki/Creative_accounting | 已保存 |
| 9 | 法证会计 | Luckin Coffee | https://en.wikipedia.org/wiki/Luckin_Coffee | 已保存 |
| 10 | 数字证据 | Error level analysis | https://en.wikipedia.org/wiki/Error_level_analysis | 已保存 |
| 11 | 数字证据 | Reverse image search | https://en.wikipedia.org/wiki/Reverse_image_search | 已保存 |
| 12 | 数字证据 | Photo manipulation（重定向到 Photograph manipulation） | https://en.wikipedia.org/wiki/Photo_manipulation | 已保存 |
| 13 | 网络技术 | Domain generation algorithm | https://en.wikipedia.org/wiki/Domain_generation_algorithm | 已保存 |
| 14 | 网络技术 | Fast flux | https://en.wikipedia.org/wiki/Fast_flux | 已保存 |
| 15 | 网络技术 | DNS sinkhole | https://en.wikipedia.org/wiki/DNS_sinkhole | 已保存 |
| 16 | 网络技术 | Simple Mail Transfer Protocol | https://en.wikipedia.org/wiki/Simple_Mail_Transfer_Protocol | 已保存 |
| 17 | 心理学 | Escalation of commitment | https://en.wikipedia.org/wiki/Escalation_of_commitment | 已保存 |
| 18 | 心理学 | Halo effect | https://en.wikipedia.org/wiki/Halo_effect | 已保存 |
| 19 | 心理学 | Bandwagon effect | https://en.wikipedia.org/wiki/Bandwagon_effect | 已保存 |
| 20 | 逻辑学 | Argument from ignorance | https://en.wikipedia.org/wiki/Argument_from_ignorance | 已保存 |
| 21 | 逻辑学 | Fallacy of composition | https://en.wikipedia.org/wiki/Fallacy_of_composition | 已保存 |
| 22 | 逻辑学 | No true Scotsman | https://en.wikipedia.org/wiki/No_true_Scotsman | 已保存 |
| 23 | 经济史 | 2020 stock market crash | https://en.wikipedia.org/wiki/2020_stock_market_crash | 已保存 |
| 24 | 经济史 | Black Monday (1987) | https://en.wikipedia.org/wiki/Black_Monday_(1987) | 已保存 |
| 25 | 经济史 | Archegos Capital Management | https://en.wikipedia.org/wiki/Archegos_Capital_Management | 已保存 |

候选 30 个（首轮 26、补充 4），先对照本队列排除已学主题：DNS tunneling（2 种拼写）返回 404；Digital image forensics 重定向到 Digital forensics，主题已由 SK-024 覆盖，舍弃；Accounting scandals、Fallacy of division 主动舍弃。替补 Domain generation algorithm、Fast flux、Photo manipulation。抓取 25/25 成功。

## 十四、Batch-12（2026-12-07，已执行）

| # | 领域 | 资料 | URL | 状态 |
|---|---|---|---|---|
| 1 | 情报分析 | Team B | https://en.wikipedia.org/wiki/Team_B | 已保存 |
| 2 | 情报分析 | Office of Special Plans | https://en.wikipedia.org/wiki/Office_of_Special_Plans | 已保存 |
| 3 | 情报分析 | Sensemaking | https://en.wikipedia.org/wiki/Sensemaking | 已保存 |
| 4 | 信息发现 | Legal research | https://en.wikipedia.org/wiki/Legal_research | 已保存 |
| 5 | 信息发现 | Google Scholar | https://en.wikipedia.org/wiki/Google_Scholar | 已保存 |
| 6 | 信息发现 | Maritime Mobile Service Identity | https://en.wikipedia.org/wiki/Maritime_Mobile_Service_Identity | 已保存 |
| 7 | 信息发现 | IMO number | https://en.wikipedia.org/wiki/IMO_number | 已保存 |
| 8 | 法证会计 | Arthur Andersen | https://en.wikipedia.org/wiki/Arthur_Andersen | 已保存 |
| 9 | 法证会计 | Related-party transaction | https://en.wikipedia.org/wiki/Related-party_transaction | 已保存 |
| 10 | 法证会计 | Channel stuffing | https://en.wikipedia.org/wiki/Channel_stuffing | 已保存 |
| 11 | 数字证据 | MAC times | https://en.wikipedia.org/wiki/MAC_times | 已保存 |
| 12 | 数字证据 | Log file（重定向到 Logging (computing)） | https://en.wikipedia.org/wiki/Log_file | 已保存 |
| 13 | 网络技术 | DNS over HTTPS | https://en.wikipedia.org/wiki/DNS_over_HTTPS | 已保存 |
| 14 | 网络技术 | Online Certificate Status Protocol | https://en.wikipedia.org/wiki/Online_Certificate_Status_Protocol | 已保存 |
| 15 | 网络技术 | Certificate revocation list | https://en.wikipedia.org/wiki/Certificate_revocation_list | 已保存 |
| 16 | 心理学 | Milgram experiment | https://en.wikipedia.org/wiki/Milgram_experiment | 已保存 |
| 17 | 心理学 | Bystander effect | https://en.wikipedia.org/wiki/Bystander_effect | 已保存 |
| 18 | 逻辑学 | Gambler's fallacy | https://en.wikipedia.org/wiki/Gambler%27s_fallacy | 已保存 |
| 19 | 逻辑学 | Circular definition | https://en.wikipedia.org/wiki/Circular_definition | 已保存 |
| 20 | 经济史 | Sarbanes–Oxley Act | https://en.wikipedia.org/wiki/Sarbanes%E2%80%93Oxley_Act | 已保存 |
| 21 | 经济史 | Barings Bank | https://en.wikipedia.org/wiki/Barings_Bank | 已保存 |
| 22 | 经济史 | Continental Illinois | https://en.wikipedia.org/wiki/Continental_Illinois | 已保存 |
| 23 | 经济史 | Greensill Capital | https://en.wikipedia.org/wiki/Greensill_Capital | 已保存 |
| 24 | 经济史 | Bankruptcy of FTX | https://en.wikipedia.org/wiki/Bankruptcy_of_FTX | 已保存 |
| 25 | 经济史 | Herstatt Bank | https://en.wikipedia.org/wiki/Herstatt_Bank | 已保存 |

候选 30 个（首轮 25、补充 5），先对照本队列排除已学主题：Politicization of intelligence、Intelligence dissemination、Bankhaus Herstatt 返回 404（后者改用 Herstatt Bank）；Server log 与 Log file 指向同一页面，只保留一个；Settlement risk 主动舍弃（Herstatt Bank 已覆盖）。替补 Team B、Office of Special Plans、Sensemaking、Herstatt Bank。抓取 25/25 成功。

## 十五、Batch-13（2026-12-07，已执行）

| # | 领域 | 资料 | URL | 状态 |
|---|---|---|---|---|
| 1 | 情报分析 | National Intelligence Estimate | https://en.wikipedia.org/wiki/National_Intelligence_Estimate | 已保存 |
| 2 | 情报分析 | President's Daily Brief | https://en.wikipedia.org/wiki/President%27s_Daily_Brief | 已保存 |
| 3 | 信息发现 | Flag of convenience | https://en.wikipedia.org/wiki/Flag_of_convenience | 已保存 |
| 4 | 信息发现 | Ship-to-ship cargo transfer | https://en.wikipedia.org/wiki/Ship-to-ship_cargo_transfer | 已保存 |
| 5 | 信息发现 | Shadow fleet | https://en.wikipedia.org/wiki/Shadow_fleet | 已保存 |
| 6 | 信息发现 | Port state control | https://en.wikipedia.org/wiki/Port_state_control | 已保存 |
| 7 | 法证会计 | Auditor's report | https://en.wikipedia.org/wiki/Auditor%27s_report | 已保存 |
| 8 | 法证会计 | Going concern | https://en.wikipedia.org/wiki/Going_concern | 已保存 |
| 9 | 数字证据 | Forensic video analysis | https://en.wikipedia.org/wiki/Forensic_video_analysis | 已保存 |
| 10 | 数字证据 | C2PA（重定向到 Content Authenticity Initiative） | https://en.wikipedia.org/wiki/Coalition_for_Content_Provenance_and_Authenticity | 已保存 |
| 11 | 数字证据 | Digital watermarking | https://en.wikipedia.org/wiki/Digital_watermarking | 已保存 |
| 12 | 网络技术 | HTTP Strict Transport Security | https://en.wikipedia.org/wiki/HTTP_Strict_Transport_Security | 已保存 |
| 13 | 网络技术 | HTTP cookie | https://en.wikipedia.org/wiki/HTTP_cookie | 已保存 |
| 14 | 网络技术 | Content Security Policy | https://en.wikipedia.org/wiki/Content_Security_Policy | 已保存 |
| 15 | 心理学 | Stanford prison experiment | https://en.wikipedia.org/wiki/Stanford_prison_experiment | 已保存 |
| 16 | 心理学 | Pluralistic ignorance | https://en.wikipedia.org/wiki/Pluralistic_ignorance | 已保存 |
| 17 | 心理学 | Spiral of silence | https://en.wikipedia.org/wiki/Spiral_of_silence | 已保存 |
| 18 | 逻辑学 | Conjunction fallacy | https://en.wikipedia.org/wiki/Conjunction_fallacy | 已保存 |
| 19 | 逻辑学 | False equivalence | https://en.wikipedia.org/wiki/False_equivalence | 已保存 |
| 20 | 逻辑学 | Argument from analogy | https://en.wikipedia.org/wiki/Argument_from_analogy | 已保存 |
| 21 | 经济史 | Northern Rock | https://en.wikipedia.org/wiki/Northern_Rock | 已保存 |
| 22 | 经济史 | Bank of Credit and Commerce International | https://en.wikipedia.org/wiki/Bank_of_Credit_and_Commerce_International | 已保存 |
| 23 | 经济史 | Banco Ambrosiano | https://en.wikipedia.org/wiki/Banco_Ambrosiano | 已保存 |
| 24 | 经济史 | Washington Mutual | https://en.wikipedia.org/wiki/Washington_Mutual | 已保存 |
| 25 | 经济史 | Penn Central Transportation Company | https://en.wikipedia.org/wiki/Penn_Central_Transportation_Company | 已保存 |

候选 27 个，先对照本队列排除已学主题，全部返回 200。主动舍弃 Russian shadow fleet（与 Shadow fleet 重叠）、Words of estimative probability（SK-003 已覆盖）。抓取 25/25 成功。

## 十六、Batch-14（2026-12-07，已执行）

| # | 领域 | 资料 | URL | 状态 |
|---|---|---|---|---|
| 1 | 情报分析 | Satisficing | https://en.wikipedia.org/wiki/Satisficing | 已保存 |
| 2 | 情报分析 | Compartmentalization (information security) | https://en.wikipedia.org/wiki/Compartmentalization_(information_security) | 已保存 |
| 3 | 情报分析 | Need to know | https://en.wikipedia.org/wiki/Need_to_know | 已保存 |
| 4 | 信息发现 | Hawala | https://en.wikipedia.org/wiki/Hawala | 已保存 |
| 5 | 信息发现 | Internet Archive | https://en.wikipedia.org/wiki/Internet_Archive | 已保存 |
| 6 | 法证会计 | Revenue recognition | https://en.wikipedia.org/wiki/Revenue_recognition | 已保存 |
| 7 | 法证会计 | WorldCom scandal | https://en.wikipedia.org/wiki/WorldCom_scandal | 已保存 |
| 8 | 法证会计 | Parmalat | https://en.wikipedia.org/wiki/Parmalat | 已保存 |
| 9 | 法证会计 | Theranos | https://en.wikipedia.org/wiki/Theranos | 已保存 |
| 10 | 数字证据 | Mobile device forensics | https://en.wikipedia.org/wiki/Mobile_device_forensics | 已保存 |
| 11 | 网络技术 | OAuth | https://en.wikipedia.org/wiki/OAuth | 已保存 |
| 12 | 网络技术 | Single sign-on | https://en.wikipedia.org/wiki/Single_sign-on | 已保存 |
| 13 | 网络技术 | Device fingerprint | https://en.wikipedia.org/wiki/Device_fingerprint | 已保存 |
| 14 | 网络技术 | Canvas fingerprinting | https://en.wikipedia.org/wiki/Canvas_fingerprinting | 已保存 |
| 15 | 心理学 | Availability cascade | https://en.wikipedia.org/wiki/Availability_cascade | 已保存 |
| 16 | 心理学 | Self-licensing | https://en.wikipedia.org/wiki/Self-licensing | 已保存 |
| 17 | 心理学 | Status quo bias | https://en.wikipedia.org/wiki/Status_quo_bias | 已保存 |
| 18 | 心理学 | Endowment effect | https://en.wikipedia.org/wiki/Endowment_effect | 已保存 |
| 19 | 心理学 | Reactance (psychology) | https://en.wikipedia.org/wiki/Reactance_(psychology) | 已保存 |
| 20 | 逻辑学 | Texas sharpshooter fallacy | https://en.wikipedia.org/wiki/Texas_sharpshooter_fallacy | 已保存 |
| 21 | 逻辑学 | Whataboutism | https://en.wikipedia.org/wiki/Whataboutism | 已保存 |
| 22 | 逻辑学 | Equivocation | https://en.wikipedia.org/wiki/Equivocation | 已保存 |
| 23 | 逻辑学 | Motte-and-bailey fallacy | https://en.wikipedia.org/wiki/Motte-and-bailey_fallacy | 已保存 |
| 24 | 经济史 | Panic of 1907（与早期资料重复） | https://en.wikipedia.org/wiki/Panic_of_1907 | 已保存 |
| 25 | 经济史 | Lost Decades | https://en.wikipedia.org/wiki/Lost_Decades | 已保存 |
| 26 | 经济史 | Hyperinflation in the Weimar Republic | https://en.wikipedia.org/wiki/Hyperinflation_in_the_Weimar_Republic | 已保存 |
| 27 | 经济史 | Ivar Kreuger | https://en.wikipedia.org/wiki/Ivar_Kreuger | 已保存 |

候选 29 个，先对照本队列排除已学主题：Cognitive traps for intelligence analysis 返回 404；Chain of custody 已在队列中。替补 Compartmentalization (information security)、Need to know。3 个链接首次返回 429，重试通过。抓取 27/27 成功。Panic of 1907 事后发现与早期资料重复（早期资料未登记在本队列），今后选题加查学习库与技能卡索引。

## 十七、Batch-15（2026-12-07，已执行）

| # | 领域 | 资料 | URL | 状态 |
|---|---|---|---|---|
| 1 | 情报分析 | Delphi method | https://en.wikipedia.org/wiki/Delphi_method | 已保存 |
| 2 | 情报分析 | Nominal group technique | https://en.wikipedia.org/wiki/Nominal_group_technique | 已保存 |
| 3 | 情报分析 | Horizon scanning | https://en.wikipedia.org/wiki/Horizon_scanning | 已保存 |
| 4 | 信息发现 | Land registration | https://en.wikipedia.org/wiki/Land_registration | 已保存 |
| 5 | 信息发现 | Open data | https://en.wikipedia.org/wiki/Open_data | 已保存 |
| 6 | 法证会计 | Olympus scandal | https://en.wikipedia.org/wiki/Olympus_scandal | 已保存 |
| 7 | 法证会计 | HealthSouth（重定向到 Encompass Health） | https://en.wikipedia.org/wiki/HealthSouth | 已保存 |
| 8 | 法证会计 | Tyco International | https://en.wikipedia.org/wiki/Tyco_International | 已保存 |
| 9 | 法证会计 | Round-tripping (finance) | https://en.wikipedia.org/wiki/Round-tripping_(finance) | 已保存 |
| 10 | 法证会计 | Kickback（重定向到 Kickback (finance)） | https://en.wikipedia.org/wiki/Kickback_(bribery) | 已保存 |
| 11 | 数字证据 | File carving | https://en.wikipedia.org/wiki/File_carving | 已保存 |
| 12 | 数字证据 | Write blocker（重定向到 Forensic disk controller） | https://en.wikipedia.org/wiki/Write_blocker | 已保存 |
| 13 | 网络技术 | Domain fronting | https://en.wikipedia.org/wiki/Domain_fronting | 已保存 |
| 14 | 网络技术 | Anycast | https://en.wikipedia.org/wiki/Anycast | 已保存 |
| 15 | 网络技术 | Network address translation | https://en.wikipedia.org/wiki/Network_address_translation | 已保存 |
| 16 | 心理学 | Planning fallacy | https://en.wikipedia.org/wiki/Planning_fallacy | 已保存 |
| 17 | 心理学 | Curse of knowledge | https://en.wikipedia.org/wiki/Curse_of_knowledge | 已保存 |
| 18 | 心理学 | Mere-exposure effect | https://en.wikipedia.org/wiki/Mere-exposure_effect | 已保存 |
| 19 | 心理学 | Illusion of control | https://en.wikipedia.org/wiki/Illusion_of_control | 已保存 |
| 20 | 心理学 | Optimism bias | https://en.wikipedia.org/wiki/Optimism_bias | 已保存 |
| 21 | 心理学 | Fundamental attribution error | https://en.wikipedia.org/wiki/Fundamental_attribution_error | 已保存 |
| 22 | 逻辑学 | Genetic fallacy | https://en.wikipedia.org/wiki/Genetic_fallacy | 已保存 |
| 23 | 逻辑学 | Moving the goalposts | https://en.wikipedia.org/wiki/Moving_the_goalposts | 已保存 |
| 24 | 逻辑学 | Loaded question | https://en.wikipedia.org/wiki/Loaded_question | 已保存 |
| 25 | 逻辑学 | Appeal to nature | https://en.wikipedia.org/wiki/Appeal_to_nature | 已保存 |
| 26 | 经济史 | Panic of 1857 | https://en.wikipedia.org/wiki/Panic_of_1857 | 已保存 |
| 27 | 经济史 | Encilhamento | https://en.wikipedia.org/wiki/Encilhamento | 已保存 |
| 28 | 经济史 | Souk Al-Manakh stock market crash | https://en.wikipedia.org/wiki/Souk_Al-Manakh_stock_market_crash | 已保存 |
| 29 | 经济史 | Evergrande Group | https://en.wikipedia.org/wiki/China_Evergrande_Group | 已保存 |
| 30 | 经济史 | Credit Suisse | https://en.wikipedia.org/wiki/Credit_Suisse | 已保存 |

候选 31 个，先查本队列和技能卡索引，再在学习库内搜索主题词查重。Toshiba accounting scandal 返回 404 淘汰；4 个重定向指向库中没有的页面，保留。抓取 30/30 成功。

## 十八、Batch-16（2026-12-07，已执行）

| # | 领域 | 资料 | URL | 状态 |
|---|---|---|---|---|
| 1 | 情报分析 | Active measures | https://en.wikipedia.org/wiki/Active_measures | 已保存 |
| 2 | 情报分析 | Information warfare | https://en.wikipedia.org/wiki/Information_warfare | 已保存 |
| 3 | 信息发现 | Aircraft registration | https://en.wikipedia.org/wiki/Aircraft_registration | 已保存 |
| 4 | 信息发现 | Ship registration | https://en.wikipedia.org/wiki/Ship_registration | 已保存 |
| 5 | 网络技术 | Regional Internet registry | https://en.wikipedia.org/wiki/Regional_Internet_registry | 已保存 |
| 6 | 法证会计 | Lernout & Hauspie | https://en.wikipedia.org/wiki/Lernout_%26_Hauspie | 已保存 |
| 7 | 法证会计 | Qwest | https://en.wikipedia.org/wiki/Qwest | 已保存 |
| 8 | 法证会计 | Valeant Pharmaceuticals（重定向到 Bausch Health） | https://en.wikipedia.org/wiki/Valeant_Pharmaceuticals | 已保存 |
| 9 | 法证会计 | Crazy Eddie | https://en.wikipedia.org/wiki/Crazy_Eddie | 已保存 |
| 10 | 法证会计 | Phar-Mor | https://en.wikipedia.org/wiki/Phar-Mor | 已保存 |
| 11 | 数字证据 | Memory forensics | https://en.wikipedia.org/wiki/Memory_forensics | 已保存 |
| 12 | 数字证据 | Data remanence | https://en.wikipedia.org/wiki/Data_remanence | 已保存 |
| 13 | 网络技术 | Open proxy | https://en.wikipedia.org/wiki/Open_proxy | 已保存 |
| 14 | 网络技术 | Classless Inter-Domain Routing | https://en.wikipedia.org/wiki/Classless_Inter-Domain_Routing | 已保存 |
| 15 | 网络技术 | Bulletproof hosting | https://en.wikipedia.org/wiki/Bulletproof_hosting | 已保存 |
| 16 | 心理学 | Filter bubble | https://en.wikipedia.org/wiki/Filter_bubble | 已保存 |
| 17 | 心理学 | Echo chamber (media) | https://en.wikipedia.org/wiki/Echo_chamber_(media) | 已保存 |
| 18 | 心理学 | IKEA effect | https://en.wikipedia.org/wiki/IKEA_effect | 已保存 |
| 19 | 心理学 | Hostile media effect | https://en.wikipedia.org/wiki/Hostile_media_effect | 已保存 |
| 20 | 心理学 | Third-person effect | https://en.wikipedia.org/wiki/Third-person_effect | 已保存 |
| 21 | 逻辑学 | Appeal to tradition | https://en.wikipedia.org/wiki/Appeal_to_tradition | 已保存 |
| 22 | 逻辑学 | Appeal to novelty | https://en.wikipedia.org/wiki/Appeal_to_novelty | 已保存 |
| 23 | 逻辑学 | Fallacy of division | https://en.wikipedia.org/wiki/Fallacy_of_division | 已保存 |
| 24 | 逻辑学 | Argument to moderation | https://en.wikipedia.org/wiki/Argument_to_moderation | 已保存 |
| 25 | 经济史 | Australian banking crisis of 1893 | https://en.wikipedia.org/wiki/Australian_banking_crisis_of_1893 | 已保存 |
| 26 | 经济史 | Creditanstalt | https://en.wikipedia.org/wiki/Creditanstalt | 已保存 |
| 27 | 经济史 | Panic of 1819 | https://en.wikipedia.org/wiki/Panic_of_1819 | 已保存 |

候选 32 个，三步查重。Trademark search、2009 Dubai debt standstill 返回 404 淘汰；Military deception、Maskirovka 与已学的 Denial and deception（SK-050）重叠，Email spoofing 与 SK-117 重叠，主动舍弃。Active measures 首次提交遇网关错误，用同一请求号重试成功。抓取 27/27 成功。
