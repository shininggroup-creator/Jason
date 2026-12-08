# JPIS：Jason 房地产情报系统

版本 0.1.0（第一、二阶段最小可用版）｜ 分支 `codex/property-intelligence` ｜ 开发：Claude ｜ 更新：2026-12-08

## 一、定位
每天自动采集、积累数据、识别房源变化并出日报的系统，不是一次性报告。公开仓库只放通用代码；数据库、预算、候选房源、日报全部在 `private/jpis/`（已 gitignore，写入前由 `jpis/privacy.py` 检查，路径在仓库内且未被忽略就拒绝写入）。

## 二、结构
| 模块 | 作用 | 阶段 |
|---|---|---|
| `jpis/db.py` | SQLite，15 张业务表 + `properties` 房屋档案表；每条记录带 source_id、collected_at、valid_from、confidence、version；`predictions` 只追加（触发器禁止改、删） | 1 ✅ |
| `jpis/sources.py` | 来源登记 13 个；realestate.com.au、domain.com.au 网页登记为 blocked，永不访问；Domain API 未授权前停用；VG 只接受手动下载文件 | 1 ✅ |
| `jpis/adapters/base.py` | 适配器框架：失败隔离、重试退避、限速、运行记录、增量写入（同值跳过，官方修订新增版本） | 1 ✅ |
| `jpis/adapters/official.py` | ABS（大墨尔本独立屋中位价与成交量、RPPI、CPI、维州失业率）、RBA 现金利率 | 1 ✅ |
| `jpis/adapters/files.py` | CSV/Excel 导入：历史价格、成交、郊区、房源扫描、VG 文件；逐行质量检查，坏行记录不中断；拒绝混合房屋类型 | 1–2 ✅ |
| `jpis/growth.py` | 1/3/5/10/15/20/30 年涨幅、CAGR、实际增长、最大回撤、下跌与恢复时长、波动率、超额增长、周期表现、样本量检查；中位价、指数、重复成交分开 | 1 ✅ |
| `jpis/listings.py` | 新上市、降价/提价、重新上市、流拍、Under Offer、成交、拍卖日期、长期未成交、跨平台合并、预算筛选（两种口径） | 2 ✅ |
| `jpis/report.py` | 中文日报（私密目录）；无合格房源时直说 | 2 ✅ |
| `jpis/scheduler.py`、`jpis/pipeline.py` | Australia/Melbourne 时区（自动夏令时）；07:00 采集、07:30 评分、08:00 日报、周日周报、每月 1 日模型；重复运行防护、失败重跑、超时接替 | 4（逻辑完成，未部署） |
| 估值、评分入库、提醒规则 | 复用 `tools/mel_property/scoring.py`、`costs.py` | 3、4 待做 |
| FastAPI、Streamlit | — | 5 待做 |

复用而不重写：`tools/mel_property`（历史统计、印花税与成本、100 分评分与敏感性、VG 解析、地址规范化）；侦察大脑 V1.0 工具（`tools/jib/recon`）用于证据鉴别和 ACH，JPIS 不修改其代码。

## 三、用法
```bash
python3 -m jpis.cli init
```
```bash
python3 -m jpis.cli collect
```
```bash
python3 -m jpis.cli import-listings scan.csv agency_sites agency_pages --day 2026-12-08
```
```bash
python3 -m jpis.cli growth "Greater Melbourne" --until 2026-Q2
```
```bash
python3 -m jpis.cli report
```
```bash
python3 -m jpis.cli tick
```
`tick` 是调度入口，可以每 15 分钟调用一次：只运行已到期、尚未成功的任务，重复调用安全。

## 四、关键规则（已有测试覆盖）
- 房源消失只记 missing；连续 14 天记 withdrawn_or_unknown；只有明确 sold 或成交记录才算成交。
- 扫描不完整（分页缺失、来源失败、有坏行）时不推断任何房源消失。
- 预算未配置时不做预算筛选；口径未确认时报告同时列“纯房价”和“含税费”两种判断。
- 有 veto 级风险的房屋不进入排名。
- 指导价与成交价分开存放。

## 五、测试
`tests/jpis/test_jpis.py`：32 项（去重、价格变化、消失不等于成交、增长、回撤、通胀调整、版本修订、坏数据、来源失败与重试、限速、禁止访问的来源、调度、夏令时、重复防护、断点续跑、隐私路径、预测不可改）。全仓库 525 项通过。

## 六、自动运行：当前状态（如实）
**尚未部署，没有在后台运行。** 调度逻辑已写好并经测试，但需要一个能保存私密数据库的运行环境。云端会话的容器每次重建，`private/` 不会保留。可选方案见 `progress.md` 第三节，需 Jason 选择。
