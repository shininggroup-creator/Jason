# JIB-BUSINESS-SPRINT-001 商业情报快速迭代试验：综合报告

- **执行**：Claude 统筹。3 个方向调查、A/B 两组、独立核查者，共 6 个独立子会话，同一模型版本。
- **时间**：2026-12-08 23:58 至 12-09 约 00:25（UTC），约 30 分钟，在 90 分钟预算内。
- **数据源**：只用内置网页搜索与抓取（WebSearch、WebFetch、curl 公开页）。
  - 未用 Firecrawl、Tavily、Exa、Perplexity、`tools/ai/ask.py` 等付费调用。
  - 未注册、未登录、未出价、未联系任何人。
- **口径**：金额统一 AUD。"不含 GST"写作 ex GST。凡写"假设"的都没有取得报价。
- **时效**：调查时拍卖尚未结束，拍卖数据只能作价格样本。招标信息以平台原页为准。

---

## 第一部分：三个方向各 5 个真实案例

### A. 工程招标

【已公开】表示有编号和截止日；【推测】表示按工程阶段推断，不是订单。

| # | 项目 / 地点 | 业主 | 阶段 | 截止 | 需要的材料与服务 | 资格与限制 | AI 额外价值 | 未确认 | 来源 |
|---|---|---|---|---|---|---|---|---|---|
| A1 | 【已公开】Royal Darwin Hospital 癌症中心室外空气预处理机组 + BMS 更换，T26-1383，Darwin NT | NT Dept of Logistics and Infrastructure | RFQ，12-04 发布 | **2027-01-21 14:00 ACST**；踏勘 12-15 10:00，须登记 | AHU（须控制 LINAC 机房湿度）、BMS、拆旧、调试、临时环境控制 | **须 CAL 认证**；本地含量权重 ≥30%；已有 28 家本地商登记关注 | 从需求描述（锈蚀、湿度失控）提炼卖点；指出分包超过 10 万也可能须 CAL | 预算；规格书（下载须注册）；指定品牌 | [NT Tenders](https://tendersonline.nt.gov.au/Tender/Details/26594?status=Current) |
| A2 | 【已公开】Borroloola 电站扩容，RFT0861，NT 偏远社区 | Power and Water Corporation | 公开招标 | **2027-02-09 14:00 ACST** | 发电或储能、开关柜、变压器、控制、偏远物流（按项目性质推测） | 须 CAL | 扩容起因是"新用户申请接入"，可以反查接入方，找下游项目 | 设备清单；金额 | [NT Tenders](https://tendersonline.nt.gov.au/Tender/Details/26596?status=Current) |
| A3 | 【已公开】New England Hwy Maitland 西行线升级 ROI，NSW | Transport for NSW | 意向登记，用于选入围名单 | 2026-12-11（**仅见于搜索摘要，未核实**） | 沥青、混凝土、排水、护栏、交通管制（后续分包） | 总包须 TfNSW 预审资格 | ROI 阶段就能锁定以后的入围总包 | 官方页、编号、截止日 | [聚合站](https://www.australiantenders.com.au/tenders/631273/new-england-highway-maitland-westbound-upgrade-registration-of-interest-roi) |
| A4 | 【推测】Coomera Hospital，600 床，QLD | Queensland Health；总包 Multiplex | 前期工程施工中；主合同预计 2027-01 签署 | 无 | 推测有中央厨房、冷库、仓储、物流系统设备包（公告**没有**提到） | 向总包投；Buy Queensland 政策 | **平台上看不到的机会**：参照 New Melton Hospital 厨房设备包（2026-10 截止）推算发包时间 | 规模、发包时间和渠道 | [QLD Gov](https://www.qld.gov.au/government/news-and-publications/newsroom/coomera-hospital-takes-shape-with-major-contractor-locked-in)；[参照招标](https://www.australiantenders.com.au/tenders/626625/kitchen-equipment-new-melton-hospital-project) |
| A5 | 【推测】NSW 新建学校管线，如 Austral、Bella Vista 新高中，各 A$100–250M | School Infrastructure NSW | 管线公示，预计 2026 Q4 发包 | 无 | 推测有食品技术教室厨房、食堂、实验室家具 | 总包须 NSW 预审资格 | 管线表与各校规划文件交叉比对，提前测算设备需求 | 页面无更新日期 | [SINSW 管线](https://www.schoolinfrastructure.nsw.gov.au/what-we-do/we-partner-with-industry/tender-pipeline/building-contractor) |

**旁证：同类需求真实存在。** 以下商用厨房、制冷设备招标在近几个月出现过，都已截止：
- 塔州 Hospitals South Production Kitchen；
- New Melton Hospital 厨房设备（只供货）；
- Temora Hospital；
- Kalgoorlie TAFE（2026-11-27 截止）。

**未找到当前仍开放的商用厨房招标。**

### B. 中澳设备价差

- **汇率**：RBA 2026-12-08，A$1 = USD 0.6561。
- **关税**：ABF 官方表，独立核查已确认。8427.10 和 8438.10.90 的一般税率为 5%，凭 ChAFTA 中国原产地证明为 Free（Schedule 12）。
- **运费、清关、认证、安装**：全部为假设区间。

| # | 设备 | 中国价（链接） | 澳洲价，ex GST（链接） | 估计到岸成本 | 条件性毛利 | 强制认证 | 需求证据 | 主要风险 |
|---|---|---|---|---|---|---|---|---|
| B1 | EP F4 1.5t 锂电托盘车 | US$700，MOQ 1（[madeinchina.com](https://www.madeinchina.com/mall/show-Ep-F4-1500kg-1-5ton-Li-ion-Lithium-Battery-Electric-Pallet-Truck-with-CE_748003.html)） | 原厂 **1,890**（[machines4u](https://machines4u.com.au/view/advert/EP-1-5t-Pallet-Jack-F4-electric-24V-Compact-and-Versatile/990177)，已核实） | 单台 2,000–3,200；整柜 1,370–1,900 | 单台为负；整柜 −350 至 +460/台 | 充电器 EESS（见第三部分 C7）；锂电按危险品运输 | 原厂在澳有 50 台现货 | 商标字段为 KAD，不是 EP；平台不是 Made-in-China.com；与原厂直营竞争 |
| B2 | 100kg/24h 台下制冰机 | US$560（[Alibaba](https://www.alibaba.com/product-introduction/Professional-Automatic-Ice-Maker-68kg-80kg_1601279756883.html)） | Blizzard SN-101B 促销 3,172（[KW Commercial](https://www.kwcommercial.com.au/product/blizzard-sn-101b-under-bench-ice-maker)） | 1,350–1,550，另加合规费 | 15–40%，须卖 20 台以上分摊合规费；只卖 5 台约为零 | RCM/EESS；是否需要 WaterMark 未确认；HFC 冷媒须许可证 | KW 缺货，排单 3–4 周 | 中国页规格不全（冷媒、储冰量）；上门售后成本 |
| B3 | 1000L 双门展示冷柜 | US$500–1,000，取 750（[Made-in-China](https://ahsocool.en.made-in-china.com/product/wNkxJcZyyWhb/China-1000L-Double-Glass-Door-Cooler-for-Drinks-and-Beverages.html)） | Thermaster LG-1000GE 2,357（[SCK](https://www.sydneycommercialkitchens.com.au/brands/fed/thermaster/thermaster-lg-1000ge-2-glass-door-upright-drink-fridge)） | 整箱 1,650–1,900；拼箱 1,950–2,300 | 整箱 10–25%（须一次进 27 台）；拼箱 0–10% | **GEMS（MEPS）强制**、RCM、HFC 许可 | 同类 SKU 多 | 须压货，不符合"按单代采" |
| B4 | 20L 行星搅拌机 | US$258–340，取 340（[Alibaba](https://www.alibaba.com/product-introduction/20L-High-Quality-Powerful-Bowl-Volume_1600200041528.html)） | Apuro GL191-A 2,200–3,000（[Handy Imports](https://www.handyimports.com.au/apuro-planetary-mixer-20ltr-gl191-a.html)，[CEO](https://commercialequipmentonline.com.au/products/apuro-planetary-mixer-20ltr)） | 950–1,150 | 35–55%（**条件见右**） | RCM/EESS，AS/NZS 60335.2.64 | 5 家以上经销商在卖 | **核查发现规格不一致**：Alibaba 页标题写 1.1kW，规格表写 0.75kW；搅拌机可能归入 8509/8479 税目；Apuro 多家标停产 |
| B5 | DZ-400 腔式真空包装机（反例） | US$950 样品价（[Alibaba](https://hl.en.alibaba.com/product/60173495639-50017454/DZ_400_2T_Hualian_Vacuum_Chamber_Sealer.html)） | 约 790–980（[BuyWisely](https://buywisely.com.au/product/vevor-dz-4002f-automatic-vacuum-sealer-food-vacuum-sealing-packing-machine-220v)） | 高于售价 | **负** | RCM | — | VEVOR 已在澳洲按接近出厂价零售 |

**比价规则执行情况：**
- 中国价取小批量档，不取最低批量价。
- 澳洲价取不含 GST 的经销商实价或促销价，不取 RRP 最高价。
- 毛利**未扣**销售渠道费用、资金成本和退货。实际净利会低于上表。

### C. 澳洲二手设备

- **平台**：5 个拍品都在 GraysOnline，由 Slattery 处置。
- **状态**：都是"按现状出售、未测试、只能自提"。**调查时拍卖都未结束，当前价不是成交价。**
- **价格口径**：市场价都是挂牌价，没有取得同类成交记录（Grays 的已售数据须登录）。

| # | 设备 | 城市 | 调查时价格 | 结束（AEDT，已核实） | 状况 | 可比价 | 买家佣金 | 其他成本（假设） | 条件性利润 | 链接 |
|---|---|---|---|---|---|---|---|---|---|---|
| C1 | 2020 Kubota U55-4，2,451h，带 6 个铲斗 | Darwin（Yarrawonga NT） | $35,100，**未达保留价**，196 次出价 | 12-09 18:00；须 12-11 前提货 | 可行驶，有小划痕 | 挂牌价两组差异大（见第三部分） | 机械分档 25/16.5/11.5/9%；累进还是整档**未确认** | 运出 NT 0–6,000；整备 1–3k | 落槌 ≤$38–40k 时约 +$2–8k；按保留价买入大概率接近零 | [Grays](https://www.grays.com/lot/0023-23503185/earth-moving-and-mobile-plant/2020-kubota-u55-4-hydraulic-excavator) |
| C2 | Rational CPC201 20 盘蒸烤箱，415V | Milperra NSW | $1,700，无保留价 | 12-09 18:30 | Fair，未测试 | 二手 CMP201 带保修 $16k 含 GST；新机 $47k+ | 25%（条款原文；页面另写 20%，两处冲突） | 检测 0.5–1.5k；大修 2–4k | 落槌 $3k 时 −0.3k 至 +3.7k | [Grays](https://www.grays.com/lot/0012-23503181/catering-restaurant/rational-electric-clima-plus-20-tray-combi-oven) |
| C3 | 2013 Toyota 8FG25 叉车，3,401h，不能行驶 | Elimbah QLD（企业管理人处置） | $3,210，已达保留价 | 12-09 19:00 | 故障码 E67-1、EAS-1 | 挂牌 $9.9–20.5k，多数 $18–19k | 机械分档 | 维修 0.5–5k（**最大变量**） | 落槌 $5k、维修 $2k 时 +$2–6k；维修到 $5k 时持平 | [Grays](https://www.grays.com/lot/0020-23503283/forklifts/2013-toyota-8fg25-2-5t-lpg-forklift-non-mobile) |
| C4 | 2017 Toyota 32-8FG25 叉车 | Pinkenba QLD | $3,100，已达保留价 | 12-09 20:00 | 挂"无刹车"禁用牌；描述自相矛盾 | 同上 | 25% | 刹车 0.5–2.5k | 只有刹车问题时 +$3–7k | [Grays](https://www.grays.com/lot/0017-23503190/forklifts/2017-toyota-32-8fg25-lpg-forklift) |
| C5 | 托盘货架一批（12 立柱、46 横梁） | Pinkenba QLD（清算） | $131，无保留价 | 12-09 19:00 | 正常磨损，品牌未知 | 二手横梁 $29.7/根 | 25% | 拆运 200–500 | $0–1,000 | [Grays](https://www.grays.com/lot/0031-23503149/warehousing-pallet-racking/pallet-racking) |

---

## 第二部分：最值得继续调查的 3 个机会，以及全部评级

**结果：没有案例达到 S 级。** 原因是三个方向都缺同一类关键证据：
- 实际成交价；
- 运费和认证的真实报价；
- 招标规格书。

| 优先 | 机会 | 评级 | 理由 | 下一轮最便宜的验证 |
|---|---|---|---|---|
| 1 | **公立项目商用厨房、制冷设备包**（A4、A5 及已截止同类招标）× 合规的进口设备，供给厨房设备承包商 | A | 需求真实且反复出现（近 4 个月至少 4 个同类招标）；平台上看不到 Coomera 这类未来设备包 | 读 New Melton 等已截止招标的规格与评标要求：是否接受进口品牌、要求哪些认证和本地保修 |
| 2 | **故障叉车维修转售**（C3 类：管理人处置、低小时数） | A | 可比挂牌多、流动性好、单笔小、可以反复做 | 跟踪 Grays 叉车拍品的实际落槌价（结束后公开页可见的部分）和常见故障码的维修费 |
| 3 | **20L 行星搅拌机等小型厨房电器按单代采**（B4，B2 次之） | A | 价差最大、单台小、可以拼箱 | 确认规格是否真有 1.1kW、HS 归类和 RCM 转证费；Apuro 停产后的替代款售价 |

**全部评级：**

| 评级 | 案例 |
|---|---|
| A | B2 |
| B | A1（向持 CAL 的总包供货）、A2、A3、B3、C1、C2、C4 |
| C | B1（原厂直营压价、品牌与平台存疑）、B5（价格倒挂）、C5（利润太小） |

---

## 第三部分：A/B 对照结果及原始证据

### 设计

- **案例**：每个方向 1 个，共 3 个：A1 T26-1383、B1 EP F4、C1 Kubota。
- **两组相同的条件**：
  - 初始任务文件相同（`ab_task.md`，存私人草稿区）；
  - 数据源规则相同；
  - 时间上限都是 25 分钟；
  - 模型相同，各自在独立会话中执行，互相看不到对方答案。
- **B 组额外要求**：必须实际调用 `tools/jib/recon/api.py`。
  - 三个案例共调用接口 29 次（depth、requirements、source_map、all、verification、gaps --domain import_supplier、risk_opportunity、voi、stopping）。
  - 原始输出 149 段。
  - **已核实调用真实发生**：我用 B 组提交的 3 份案件 JSON 重跑 `run all`，得到相同结构的真实输出。
- **独立核查**：盲核 12 条关键陈述，核查者不知道陈述出自哪一组。

### 结果

| 维度 | A 组（基础） | B 组（侦察大脑 V1.1） |
|---|---|---|
| 结论与评级 | B / C（单台）、B（批量） / B | B / C / B，**与 A 组基本相同** |
| B 组有、A 组漏掉的有效情报 | — | ① CAL 也预审**分包商**（NT 超过 10 万的投标），核查**成立**，但改革中门槛可能调到 20 万；② ACL 第 7 条进口商视同制造商、召回义务、T/T 预付保障（来自 `import_supplier` 清单 D07/D08/D05，**直接由工具产生**），核查 s7(1)(e) **成立**；③ 信息价值（VOI）给出"先查同型号成交价，不必先验机"的顺序 |
| A 组有、B 组漏掉的有效情报 | ① 中国卖家商标字段为 **KAD**，不是 EP；② **怀疑平台域名**，核查**成立**：madeinchina.com 不是 Made-in-China.com（WIPO D2006-0130）；③ Darwin 本地卖和运东海岸卖两种情景的出价表 | B 组只写了"没有显示 EP 授权"，没有发现平台身份问题 |
| 来源 | 两组都有部分官方来源只看了搜索摘要（NT 指南、议会答复） | 标注了来源性质，拍卖行和卖方写为 interested，更规范 |
| 计算错误 | 汇率取 0.66（第三方站）；"29 家关注"实为 28 家 | 汇率自填 0.65"无依据"（RBA 为 0.6561）；**EESS 等级写成 Level 2**，核查为 Level 3，且是否在范围存疑 |
| 价格分歧（未解决） | Kubota 转售估 $55–65k，东海岸挂牌 | Kubota 转售估 $45–50k（引用 machines4u 6 个挂牌样本） |
| 风险识别 | 知识产权与平台真伪、锂电危险品运输、圣诞季时间窗 | 产品责任与召回、预付款、分包 CAL、锂电危险品运输 |
| 工具误报 | 不适用 | G3 约 9 条误报（共 18 条）、1 条日期误推断、V01 半误报、stopping 与 voi 结论冲突。**B 组都识别出来了，没有因此改错结论** |
| 墙钟时间 | **180 秒** | **409 秒**（约 2.3 倍） |
| Token | **108,709** | **157,064**（+44%） |
| 工具调用 | 21 次 | 34 次 |

**两组都漏掉的一点：** ACL 第 7 条只在"制造商在澳洲**没有**营业场所"时适用。EP 原厂在澳洲有子公司。如果货是 EP 正品，该条可能不适用；如果实际是 KAD 等其他厂的贴牌，则适用。B 组把这条风险写成了无条件成立。

**Kubota 价格分歧：** 核查者打不开两个挂牌站，只拿到 1 个澳洲样本（2021 年、3,167h、$64,500 + GST），**判定不了哪组对**。这正是"挂牌价不等于成交价"的数据缺口。

**结论（只有 3 个案例，不宣称能力全面提升）：**
1. **增益可以归因于工具的：** 进口清单补进 ACL、召回、预付款三项风险；J07 迫使案例 1 把"直接投标"和"分包供货"拆成两个假设，并补上反证标注。这两项有工具输出为证，不是模型随机差异。
2. **很可能是模型随机差异的：** A 组发现 KAD 商标和平台问题，B 组没发现。B 组的进口清单里有 D01（主体真实性、同名冒用）和 D10（商标），**但清单只报"缺这项"，没有促使 B 组去核验平台身份**。
3. **B 组新增的错误：** EESS 等级（来自 B 组自己的判断，不是工具）；把 ACL 风险写成无条件。
4. **成本：** Token +44%，时间约 2.3 倍。决策结论没变，新增 2–3 条有效情报。**在"快速筛选"场景下性价比一般；在要下钱的深度核查阶段更有价值。**

**原始证据：** 两份报告、B 组的 3 份案件 JSON 和调用记录、核查表，都在本会话私人草稿区（`/tmp/claude-0/s/235136540313/scratchpad/abA`、`abB`、`verify.md`），未提交到公开仓库。容器回收后会丢失，需要的话请 Jason 指示另存位置。

---

## 第四部分：与房地产试验相比，可以跨行业复用的能力

**可比基础有限：** 仓库内房地产只有 BUGFIX-001 的 JPIS 原始案例（2 条矛盾误报）。V1.0 试运行反馈表 `trial/feedback-log.md` 是空的。下表的"房地产"一列来自 `12-JPIS房地产情报适配.md` 的映射，不是实测结果。

| 能力 | 房地产对应 | 商业调查中实际起作用了吗 |
|---|---|---|
| 来源性质 interested 与 V05（利益相关方数字只作主张） | 中介宣传对比成交 | **是**。拍卖行、卖家、经销商被标为 interested，结论没有依赖卖方说法 |
| V01 口径 | 中位价还是均价、挂牌还是成交 | **是**。两种运费口径分开给区间，没有取平均 |
| freshness 与 `max_age_days` | 房源过期 | **是**。运费报价过期 69 天被发现 |
| gaps 加项目清单 | JPIS 风险清单 | **是**（进口清单）。但招标和二手设备没有清单 |
| depth 加 voi | 是否过度调查 | **是**。案例 3 给出明确的下一步顺序 |
| J07 加 ACH | 增长原因是否有证据 | **是**。三个案例都纠正了假设标注 |
| V03 阶段（规划、批准、开工） | 轨道站是否开工 | **有潜力，本轮未用上**。方向 A 的"已公开 / 推测"划分，正好对应阶段阶梯 |

**跨行业的共同问题：**
- **挂牌价不等于成交价。** 二手设备、拍卖和房地产一样，拿不到成交价。属于**数据缺口**，不是能力问题。
- **规则检查靠文字表面推断，误报多。** 房地产的矛盾误报是按字段推断假设关系，商业调查的 G3、G5、日期误推断是按文字匹配。两者都不是基于显式标注做判断，属于**通用能力缺口**。

---

## 第五部分：能力缺陷，以及最值得下一轮验证的 1 个问题

已按 13 类格式写入 7 条反馈，存在仓库外的 `~/.jib/feedback/jib-business.jsonl`，与房地产 `jpis` 分开。

| 类别 | 能力 | 问题 | 问题类型 |
|---|---|---|---|
| 不必要风险警告 | gaps | G3 只用指标文字前 6 个字匹配证据（`gaps.py:60`），约一半误报 | 工具错误 |
| 工具调用失败 | gaps | G5 用正则扫 claim 和 note，**不读 `coverage` 字段**；ach A03 和 consistency 读这个字段，三者口径不一致（已用虚构案例复现） | 工具错误 |
| 不必要风险警告 | freshness | absence 证据没填 date 时，从正文年份推断日期，误报过期 708 天 | 工具错误 |
| 错误推断 | stopping | 与 voi 冲突：voi 认为仍有值得做的查询，stopping 却判停；修正标注的日志步骤也被计入饱和 | 推理或判断能力缺口 |
| 遗漏 | verification、source_map | 识别不了"同名平台"冒用，清单 D01 只报缺口、不推动核验 | 通用情报能力缺口 |
| 知识或技能缺口 | gaps | 招标和二手设备没有领域清单 | 行业知识缺口（数据，由专项项目自建） |
| Token 消耗 | cost_control | +44% token，约 40% 时间花在写案件 JSON | 调查效率问题 |

**下一轮最值得验证的 1 个通用问题：证据和检查项之间靠文字表面匹配关联，导致误报**（G3 最典型，G5 和日期推断同源）。
- **证据**：B 组三个案例共 18 条 G3，约 9 条误报。G5 用虚构案例可以稳定复现。房地产 BUGFIX-001 也是"不按显式标注判断"导致的误报。
- **复现条件**：requirement 指标的措辞与 evidence.claim 不同，但语义上已经观察到，运行 `api.run("gaps", case)` 即可。
- **改进建议，未实施**：
  - 优先使用显式关联（evidence 写明对应的 question 或指标，absence 一律按 `kind` 加 `coverage` 判定）；
  - 字面匹配降为兜底，并在结果里标"低置信"。
- 按七步规则，下一步是先写会失败的测试再修，独立复审后由 Jason 确认。**本轮没有改正式代码，没有新增技能卡，没有改知识库。**

---

## 第六部分：实际耗时、Token、费用及未完成事项

**耗时：** 墙钟约 30 分钟。

| 环节 | 用时 |
|---|---|
| 三个方向并行 | 2.5–5 分钟 |
| A/B 两组并行 | 3–7 分钟 |
| 独立核查 | 3.5 分钟 |
| 统筹与写报告 | 其余时间 |

- 子会话自报的用时（15–30 分钟）**明显高于实际**，不可信。以系统计时为准。

**Token：**

| 会话 | Token |
|---|---|
| 方向 A | 109,229 |
| 方向 B | 132,493 |
| 方向 C | 134,335 |
| A 组 | 108,709 |
| B 组 | 157,064 |
| 核查 | 124,900 |
| **子会话合计** | **766,730** |

- 主会话没有计量。

**费用：**
- 没有新增付费 API 调用，额外费用 0。
- 订阅额度消耗无法单独折算成美元。

**未完成事项：**
1. Kubota 等 5 件拍品的最终成交价。12-09 07:00–09:00 UTC 结拍后可以复核，正好用来检验两组的转售估价和出价上限。
2. Kubota 澳洲挂牌和成交样本：两个挂牌站拒绝访问，没有核实。
3. NT 标书全文须注册账户，按规定没有注册。
4. Maitland ROI 截止日只见于搜索摘要，没有核实。
5. ChAFTA 对搅拌机实际归类税目的适用情况。
6. 制冰机是否需要 WaterMark。
7. 工业用充电器是否在 EESS 范围内。
8. 所有运费、认证费都没有询价。按规则未联系供应商或货代。

**本轮到此停止，等待 Jason 决定下一轮方向。**
