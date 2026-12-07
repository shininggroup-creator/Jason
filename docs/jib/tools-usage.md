# JIB 自动质量检查工具使用说明（`tools/jib/`）

编写：Claude（代 Codex 执行 JIB-PHASE-002 开发）｜ 日期：2026-12-07
范围：数字、单位、日期、逻辑四类文本检查，技能卡格式与批量审计，检索离线评分，学习队列，计算复现记录。

## 通用说明

- 只用 Python 3 标准库（实测 Python 3.13），不联网、不调用任何付费 API，不需要任何凭证。
- 在仓库根目录运行 `python3 -m tools.jib.<模块> ...`；在其他目录运行时先设 `PYTHONPATH=<仓库根目录>`。
- 文本类检查器（numeric / unit / date / logic）统一输出 JSON：`{"file", "counts": {error, warning, info}, "issues": [{line, type, severity, text, message, suggestion}]}`。行号从 1 开始，Markdown 代码块（```）内的内容跳过。
- 严重级别：`error` = 可以确定算错或写错；`warning` = 很可能有问题，需要人看；`info` = 提示。
- 这些工具都是**启发式规则**，结果用来提示人工复核，不能代替 DeepSeek 测算核对或 Claude 审稿。
- 下文的"输出示例"均为实际运行结果（为节省篇幅，部分只保留关键字段）。
- 仓库公开：工具本身不读、不写任何知识库 ID / 笔记 ID / 密钥。学习队列文件路径可用环境变量 `JIB_QUEUE_FILE` 指定，队列文件和复现记录请放在仓库外或加入本地 `.gitignore`。

---

## 1. `numeric_validator`：数字陈述检查

**用途**：从中英文 Markdown 中抽取数字陈述并检查：

| type | 检查内容 |
|---|---|
| `percent_vs_point` | 百分比与百分点混淆（"从 3% 升到 5%，增长 2%"；"5% 与 3% 相差 2%"） |
| `growth_rate_mismatch` | "从 A 到 B，增长 X%"中 X 与 (B−A)/A 不符；百分点、基点同样核对 |
| `difference_mismatch` | 陈述的差值与 B−A 或两数之差不符 |
| `ratio_mismatch` | "是…的 N 倍"与实际比值不符 |
| `multiplier_ambiguous` | "增长 3 倍""翻了 3 倍""3-fold increase""3 times more"有歧义；有 A、B 数据时提示哪种理解成立 |
| `multiplier_vs_rate` | "是原来的 3 倍，增长 300%"（应为增长 200%） |
| `multiplier_normalized` | "翻一番/翻两番"换算成倍数和增长率（info） |
| `direction_mismatch` | 写"增长"但数值下降，或相反 |
| `share_sum` | 段落中"占 X%"之和超过 100%，或明显是完整构成却不足 100%；表格占比列之和不为 100% |
| `group_sum` | "共 N，其中 a、b、c"分组之和不等于总数；表格各行之和不等于"合计"行 |
| `comparison_error` | "A 大于/高于/超过 B""A 比 B 多"但数值相反 |

数量单位统一换算：万、十万、百万、千万、亿、万亿、千、thousand、million、billion、trillion、k、M、B、T、mn、bn。年份（1900–2100 的裸整数）、月日、Q3、FY2026、SK-123 等不参与比较。

**命令示例**

```bash
python3 -m tools.jib.numeric_validator report.md
python3 -m tools.jib.numeric_validator report.md --tol-pct 1 --tol-rel 0.02 --tol-sum 1 --normalize --fail-on-error
```

参数：`--tol-pct` 增长率容差（百分点，默认 0.5）；`--tol-rel` 金额相对容差（默认 0.01）；`--tol-sum` 占比求和容差（默认 1.0）；`--tol-bp` 基点容差（默认 2）；`--normalize` 附带列出全部数字及换算值；`--fail-on-error` 有 error 时退出码为 1（可接 CI）。

**输出示例**（输入 3 行：`渗透率从 3% 升到 5%，增长 2%。` / `销量从 100 万增至 300 万，增长了 3 倍。` / `A 公司收入 300 万，高于 B 公司的 2 亿。`）

```json
{
  "file": "ex_num.md",
  "counts": {"error": 2, "warning": 1, "info": 0},
  "issues": [
    {"line": 1, "type": "percent_vs_point", "severity": "error",
     "text": "渗透率从 3% 升到 5%，增长 2%。",
     "message": "百分比与百分点混淆：3%→5% 的差是 2 个百分点，不是 2%",
     "suggestion": "应为 2 个百分点 或相对增长 66.67%"},
    {"line": 2, "type": "multiplier_ambiguous", "severity": "warning",
     "text": "销量从 100 万增至 300 万，增长了 3 倍。",
     "message": "“增长了 3 倍”有歧义：可理解为是原来的 3 倍（增长 200%），或增长 300%（是原来的 4 倍）",
     "suggestion": "按数据实际是原来的 3 倍（增长 200%），建议写成“是原来的 3 倍”"},
    {"line": 3, "type": "comparison_error", "severity": "error",
     "text": "A 公司收入 300 万，高于 B 公司的 2 亿。",
     "message": "陈述 300 万 “高于” 2 亿，但 3000000 ≤ 200000000",
     "suggestion": "核对比较方向或数值"}
  ]
}
```

**已知局限**

- 只在**同一句**内配对"从 A 到 B"与陈述的变化量；跨句、跨段的指代（"上述增速"）识别不了。
- 不识别中文大写数字金额（"三百万"）和"百分之三"写法；"倍"前的小写中文数字（三、十二）可以识别。
- 占比检查只认"占/占比/份额/比例/accounts for"等引导词；不足 100% 只有在 ≥3 项或出现"其余/其他/分别/合计"时才报，避免误报部分列举。
- 表格占比列只在列名含"占比/比例/份额/share"等且总和落在 80–120 之间时才检查（逐行独立比例，如"额度占用率"，自动跳过）。
- 比较检查取比较词前后最近的数字，复杂句（多个主语、括号嵌套）可能配错对。

---

## 2. `unit_validator`：币种与单位检查

**用途**

| type | 检查内容 |
|---|---|
| `mixed_currency_no_fx` | 同一段落出现 ≥2 种币种（AUD/USD/CNY/HKD/NZD/SGD/CAD/JPY/EUR/GBP）而没写汇率 |
| `fx_without_timepoint` | 写了汇率但附近没有日期/时点 |
| `ambiguous_dollar` | 裸 `$` 未标明 A$/US$ 等，且文中没有"金额单位：澳元 / all figures in AUD"之类的统一说明 |
| `ambiguous_yen` | `¥/￥` 所在段落没有 人民币/RMB/CNY/元/日元/JPY 等上下文 |
| `magnitude_jump` | 同一指标（取数字前的名称，中文取末 4 字）在全文前后相差 ≥1000 倍（`--jump-ratio` 可调） |
| `nominal_vs_real` | 段落含 ≥2 个年份、增长用词和金额，但全文没有"实际/通胀调整/不变价/real terms"等字样 |

**命令示例**

```bash
python3 -m tools.jib.unit_validator report.md --jump-ratio 1000
```

**输出示例**（输入：混用澳元和人民币一段；`门票价格 $25。`；`2020 年销售额 1 亿元，2025 年增长到 1.5 亿元。`）

```json
{"error": 0, "warning": 2, "info": 1}
{"line": 1, "type": "mixed_currency_no_fx", "severity": "warning", "message": "同一段落混用币种 AUD/CNY，未注明汇率"}
{"line": 3, "type": "ambiguous_dollar", "severity": "warning", "message": "“$” 未标明币种（AUD/USD/NZD/HKD…）"}
{"line": 5, "type": "nominal_vs_real", "severity": "info", "message": "跨年份（2020、2025）比较金额增长，未说明是名义值还是实际值"}
```

**已知局限**

- "指标名"靠数字前的文字粗略截取，不同口径但同名的指标（如"新建笔记 2 次/秒"与"新建笔记 10,000 条/月"）会被误判为数量级跳变。
- 单独的"元"按人民币处理；"$"不区分 AUD/USD，只提示。
- 名义/实际检查是段落级关键词规则，不判断是否真的需要通胀调整（短期、同年度比较可忽略）。

---

## 3. `date_validator`：日期与时间范围检查

**用途**：抽取日期（`2026-12-07`、`2026年3月5日`、`March 3, 2027`、`3 May 2025`、`2025年7月`、`Q1 2026`、`2026Q2`、`2026年第三季度`、`H1 2025`、`2025年下半年`、`FY2026`、`FY25`、`2024-25财年`、`2023 年`），并检查：

| type | 检查内容 |
|---|---|
| `after_cutoff` | 日期最早可能日期晚于 `--cutoff`；同句出现"预计/预测/将/forecast/到 20xx 年"时降为 info |
| `fiscal_calendar_mix` | 同一段落既有财年又有日历年/季度，且没有说明财年口径 |
| `fy_undefined` | 全文用了 FY/财年，但没写起止月份（info） |
| `period_mix` | 同一句里季度数据与全年数据并列比较 |
| `yoy_missing_base` | "同比/环比/YoY"所在句既无报告期日期也无"去年同期/上年/上季度/compared with"等基期 |

财年默认按澳洲财年（7 月 1 日至次年 6 月 30 日），`--fy-start-month` 可改（美国联邦 10、中国 1）。FY2026 = 2025-07-01 至 2026-06-30。

**命令示例**

```bash
python3 -m tools.jib.date_validator report.md --cutoff 2026-12-07
python3 -m tools.jib.date_validator report.md --cutoff 2026-12-07 --fy-start-month 7 --list-dates
```

**输出示例**（输入：`2027 年 3 月 15 日公司发布了年报。` / `FY2026 收入 5 亿澳元，2025 年利润 1 亿澳元。` / `收入同比增长 20%。`）

```json
{"error": 0, "warning": 3, "info": 1}
{"line": 1, "type": "after_cutoff", "severity": "warning", "message": "日期 2027 年 3 月 15 日（最早 2027-03-15）晚于信息截止日 2026-12-07"}
{"line": 3, "type": "fiscal_calendar_mix", "severity": "warning", "message": "同一段落同时出现财年与日历年/季度表述"}
{"line": 3, "type": "fy_undefined", "severity": "info", "message": "文中使用财年（FY/财年）但未说明起止月份"}
{"line": 5, "type": "yoy_missing_base", "severity": "warning", "message": "出现“同比/环比”但未写明报告期或基期"}
```

**已知局限**

- 不识别相对日期（"明年""上周"）和纯月日（"3 月 5 日"无年份）。
- `FY25` 这类两位年份默认补成 20xx。
- 季度/年度混用是关键词共现规则，"占全年的比重"这类合理表述也会被提示。

---

## 4. `card_validator`：技能卡格式校验（knowledge_audit 的一部分）

**用途**：自动识别模板并检查。

- **V2（Phase 2）**：第一行 `SK-xxx｜中文名｜English Name`；第二行含 领域 / 证据等级 / 审核 / 版本；第三行 `检索关键词：` 且中英文都有；必需区块【核心原理】【什么时候用】【必要输入】【执行步骤】（≥5 个编号步骤，支持 `1.`、`1、`、`(1)`、`第一步`、`Step 1`、`①`）【预期输出】【实际案例】【反例与失败条件】【适用边界】【验证方法】【原始来源】（≥1 个 URL）【相关技能卡】【自测题】；领域为 S11/S12 或含【公式与参数】时必须有【可执行计算示例】；必需区块不能为空。
- **旧模板（Phase 1，`codex-handoff.md` 第五节）**：标题 `【技能卡 SK-0xx】中文名 | English name`（可在正文第一行，或用 `--title` / JSONL 的 `title` 提供）；`英文名：…｜英文检索词：…`（≥5 个）；`类型/来源/提炼/核对状态/可信度`；必需【什么时候用】【步骤 / 执行方法】（有编号步骤）【预期输出】【常见错误】【边界】【相关技能卡】【自测题】（含参考答案）；JSONL 提供 `tags` 时检查 ≤4 个。
- 引用检查：卡内出现的所有 SK 编号（本卡除外）必须在 `--ids` 文件里出现。`--ids` 可以是任何含 `SK-xxx` 的文本，**可直接用 `docs/jib/skill-card-index.md`**。编号统一成三位（SK-7 = SK-007）。

**命令示例**

```bash
python3 -m tools.jib.card_validator card.md --ids docs/jib/skill-card-index.md
python3 -m tools.jib.card_validator body.md --title "【技能卡 SK-090】示例 | Example" --ids ids.txt
```

退出码：全部合格 0，否则 1。

**输出示例**（V2 示例卡删掉第 5 步、并引用不存在的 SK-999）

```json
{
  "id": "SK-201",
  "template": "v2",
  "ok": false,
  "errors": [
    {"code": "too_few_steps", "message": "【执行步骤】只有 4 个编号步骤，至少 5 个"},
    {"code": "unknown_ref", "message": "引用的 SK-999 不在已知编号集合中"}
  ],
  "warnings": [],
  "file": "card_v2.md"
}
```

**已知局限**

- 只检查格式，不检查内容真伪、URL 是否可访问、引用用途是否与卡名一致。
- V2 模板目前没有官方样卡，规则按任务单文字实现；样卡定稿后需对照调整。
- 识别不出模板时按 V2 规则检查并给 `template_unknown` 警告。

## 4b. `knowledge_audit`：技能卡批量审计

**用途**：输入一个目录（每个 `.md/.txt` 一张卡）或 JSONL（每行 `{id, title, content[, tags]}`），批量跑 `card_validator`，并检测：重复编号；标题近似（去掉 SK 编号和标点后 `difflib` 相似度 > 0.85）；检索关键词 Jaccard 重叠 > 0.6 的卡对。

**命令示例**

```bash
python3 -m tools.jib.knowledge_audit cards/ --ids docs/jib/skill-card-index.md --markdown audit.md
python3 -m tools.jib.knowledge_audit cards.jsonl --title-threshold 0.85 --kw-threshold 0.6 --summary-only
```

**输出示例**（2 张测试卡，第二张只把标题改了一个字）

```json
{
  "summary": {"cards": 2, "valid": 2, "invalid": 0, "duplicate_ids": 0, "similar_titles": 1, "keyword_overlaps": 1},
  "duplicates": [],
  "similar_titles": [{"a": "SK-201", "b": "SK-202", "ratio": 0.981}],
  "keyword_overlaps": [{"a": "SK-201", "b": "SK-202", "jaccard": 1.0,
                        "shared": ["cost estimation", "unit cost", "单位成本", "成本测算"]}]
}
```

**已知局限**：两两比较为 O(n²)，几百张卡没问题，上万张需要分块；关键词只从"检索关键词/英文检索词/中文检索词/关键词"行读取。

---

## 5. `retrieval_eval`：检索离线评分

**用途**：输入问题集 `questions.jsonl`（`{qid, query, lang: zh/en/mix, expected: [SK-xxx], domain, related?: [...]}`，`expected` 为空表示无关问题）和检索结果 `results.jsonl`（`{qid, ranked: [{card_id 或 note_title, snippet}], latency_ms}`），输出：

- Top-1 / Top-5 / Top-10 命中率、MRR（按第一个期望卡的名次），按语言、领域分组；
- 重复片段比例：同一张卡占多个名次的比例；
- 无关召回比例：正例问题的结果中既不在 `expected` 也不在 `related` 白名单的比例（解析不出编号的资料原文也算无关）；
- 负例有召回比例、延迟均值 / P50 / P95、缺少结果的问题数、未命中问题清单。

SK 编号解析 `parse_card_id()` 支持 `SK-123｜…`、`【技能卡 SK-123】…`、`SK－007`、`sk_45`、`SK 7`，统一成 `SK-123`；只从 `card_id/id/note_title/title` 解析，**不从 snippet 解析**（正文里常提到其他卡）。

**命令示例**

```bash
python3 -m tools.jib.retrieval_eval questions.jsonl results.jsonl --k 10 --json eval.json --markdown eval.md
```

**输出示例**（测试集 4 题：中文、英文、混合各 1 道正例 + 1 道无关问题）

| 组 | 题数 | Top-1 | Top-5 | Top-10 | MRR | 重复片段 | 无关召回 | 负例有召回 | P50 延迟 |
|---|---|---|---|---|---|---|---|---|---|
| 全部 | 4 | 33.3% | 66.7% | 66.7% | 0.444 | 14.3% | 33.3% | 100.0% | 150.0 ms |
| 语言:en | 1 | 0.0% | 100.0% | 100.0% | 0.333 | 0.0% | 33.3% | - | 300 ms |
| 语言:mix | 1 | 0.0% | 0.0% | 0.0% | 0.000 | 0.0% | 100.0% | - | 200 ms |
| 语言:zh | 2 | 100.0% | 100.0% | 100.0% | 1.000 | 33.3% | 0.0% | 100.0% | 75.0 ms |

**已知局限**：只做离线评分，不调用检索接口（结果需由人或其他脚本先导出成 JSONL）；负例只能统计"有没有返回结果"，没有相关度分数阈值；P95 在题量少时意义不大。

---

## 6. `learning_queue`：学习队列

**用途**：基于 JSON 文件的学习队列。状态：待办 / 进行中 / 已提交 / 正在处理 / 待审核 / 已验证 / 失败 / 阻塞（也接受英文别名 todo、in_progress、submitted、processing、review、verified、failed、blocked）。

- URL 去重：http→https、主机名小写、去默认端口、去 `utm_*`（以及 gclid、fbclid、mc_cid、mc_eid、spm）、去 `#` 片段、去路径尾部斜杠；路径大小写保留。
- 失败分类：502/网关/超时/限流 = 可重试；404/403/安全验证/反爬 = 不可重试（`retry` 直接转"阻塞"，需 `--force` 才强制重试）；超过 `--max-retries`（默认 3）转"阻塞"。重试时清空 task_id。
- 断点续学：`resume` 分三类列出：`safe_to_redo`（已领取但未提交、没有 task_id，可以直接重做）、`check_status_first`（已有 task_id 的已提交/正在处理项，**先查原任务状态，不要重复提交**，对应交接文档"重试前先查原任务状态"）、`todo`。`next` 优先返回 `safe_to_redo` 项。
- 原子写：写同目录临时文件 → fsync → `os.replace`；POSIX 下另用 `<队列文件>.lock` 加建议锁（Windows 无 fcntl 时自动跳过）。

**命令示例**

```bash
export JIB_QUEUE_FILE=~/jib/learning_queue.json      # 放在仓库外
python3 -m tools.jib.learning_queue add "http://Example.com/a/?utm_source=x" --title A
python3 -m tools.jib.learning_queue add-file docs/jib/learning-queue.md   # 抽取文中全部 URL
python3 -m tools.jib.learning_queue next
python3 -m tools.jib.learning_queue update <id> --status 已提交 --task-id <task_id>
python3 -m tools.jib.learning_queue update <id> --status 失败 --error "502 Bad Gateway"
python3 -m tools.jib.learning_queue retry <id>        # 或 retry --all
python3 -m tools.jib.learning_queue resume
python3 -m tools.jib.learning_queue stats
python3 -m tools.jib.learning_queue list --status 待办
```

**输出示例**（同一 URL 两种写法只入队一次；502 失败后重试）

```json
{"added": true, "item": {"id": "62d0c3dfa16b", "url": "http://Example.com/a/?utm_source=x", "title": "A", "status": "待办", "attempts": 0, "task_id": null, "error": null}}
{"added": false, "item": {"id": "62d0c3dfa16b", ...}}
{"id": "62d0c3dfa16b", "status": "待办", "attempts": 1, "task_id": null, "error": "502 Bad Gateway"}
{"total": 1, "by_status": {"待办": 1, "进行中": 0, "已提交": 0, "正在处理": 0, "待审核": 0, "已验证": 0, "失败": 0, "阻塞": 0}, "attempts_total": 1}
```

**已知局限**：只管理队列状态，不调用得到大脑接口、不做限流（提交脚本需自己按令牌桶限速）；整文件读写，适合几千条以内；会在队列旁留下 `.lock` 文件。

---

## 7. `research_repro`：计算复现记录

**用途**：保存一次计算的输入数据 sha256、代码文件 sha256、参数、随机种子、命令、Python 版本与平台、标准输出 sha256（附前 2000 字预览）、输出文件 sha256；`verify` 重新计算输入哈希、用同一种子复跑命令并比对输出。种子通过环境变量 `JIB_SEED` 和 `PYTHONHASHSEED` 传给被调用的脚本（脚本需自己读取 `JIB_SEED`）。命令不经 shell 执行。也提供 Python 接口 `record_callable(func, params, seed)` / `verify_callable(func, record)`。

**命令示例**

```bash
python3 -m tools.jib.research_repro record --out rec.json --data data.txt --code calc.py \
    --params '{"alpha":0.05}' --seed 42 [--output result.csv] -- python3 calc.py data.txt
python3 -m tools.jib.research_repro verify rec.json          # 复现成功退出码 0，否则 1
python3 -m tools.jib.research_repro verify rec.json --no-rerun   # 只核对输入哈希
```

**输出示例**（先记录并复跑成功；再把 data.txt 从 `1 2 3` 改成 `1 2 4` 后复跑）

```json
{"written": "rec.json", "returncode": 0, "stdout_sha256": "5f13461eb2c177cb3e528131f4afb4b144716facd658d9e76aa170651ae4821d"}
{"inputs_ok": true, "reproduced": true, "differences": [], "env_note": null}
{"inputs_ok": false, "reproduced": false,
 "differences": [{"kind": "data", "path": "data.txt", "problem": "hash changed"},
                 {"kind": "run", "problem": "stdout differs", "old_preview": "6.0 0.639427\n", "new_preview": "7.0 0.639427\n"}],
 "env_note": null}
```

**已知局限**：按字节比对输出，浮点运算在不同平台/库版本下的末位差异也会判为"不一致"；不记录第三方库版本（只记 Python 版本和平台）；记录中的路径是相对执行目录的，复跑要在同一目录下。

---

## 8. `logic_validator`：逻辑启发式检查

**用途**

| type | 检查内容 |
|---|---|
| `causal_without_evidence` | 含"导致/造成/引起/使得/因为…所以/由于…因此/cause/leads to/results in/due to/because"的句子，在本句及同一行相邻句里没有证据标记（`[1]`、`[^1]`、`(Smith, 2020)`、来源/据/根据/研究显示/数据显示/报告/调查/统计/SK-xxx/URL/Markdown 链接/according to/study 等） |
| `absolute_claim` | 必然、一定、肯定、绝对、所有、永远、从不、毫无疑问、always、never、certainly、undoubtedly、guaranteed 等（"并非所有""不一定"不报） |
| `correlation_to_causation` | 同句既有"相关/关联/correlated/associated with"又有因果词；或前句是相关、本句以"因此/所以/therefore"得出因果 |
| `new_number_in_conclusion` | "结论/总结/小结/摘要/Conclusion/Summary"标题下或"综上/总之/In conclusion"开头的段落里，出现正文没有的数字（忽略年份和 ≤10 的整数） |

**命令示例**

```bash
python3 -m tools.jib.logic_validator report.md
```

**输出示例**（输入：`冰淇淋销量与溺水人数高度相关，因此冰淇淋导致溺水。`；正文"留存率为 45%"；结论"留存率 45%，预计收入可达 5 亿元"）

```json
{"error": 0, "warning": 3, "info": 0}
{"line": 1, "type": "causal_without_evidence", "severity": "warning", "message": "因果断言（“导致”）附近没有证据或引用标记"}
{"line": 1, "type": "correlation_to_causation", "severity": "warning", "message": "同一句同时出现相关与因果表述，可能把相关当因果"}
{"line": 7, "type": "new_number_in_conclusion", "severity": "warning", "message": "结论中的数字 5 亿 未在正文出现"}
```

**已知局限（重要）**

- 纯关键词匹配，**不理解语义**：判断不了证据是否真的支持结论，只看有没有引用标记；有引用标记但引用不相关的也会放过。
- 隐含因果（"加息后房价随即下跌"）识别不了；"所有样本均已脱敏"之类合理的绝对化表述会被提示。
- 结论段识别依赖标题或"综上/总之"开头；结论放在文首（"结论先行"）且没有对应标题时识别不到。
- 结论数字与正文按数值精确比对，正文写"45.0%"、结论写"约 45%"可以匹配，但四舍五入后的数字（正文 44.6%、结论 45%）会被提示。

---

## 测试结果

运行命令：`python3 -m unittest discover -s tests/jib -v`（2026-12-07，Python 3.13）

```
Ran 119 tests in 0.178s

OK
```

测试文件：`tests/jib/test_common.py`、`test_numeric_validator.py`、`test_unit_validator.py`、`test_date_validator.py`、`test_card_validator.py`、`test_knowledge_audit.py`、`test_retrieval_eval.py`、`test_learning_queue.py`、`test_research_repro.py`、`test_logic_validator.py`；测试用技能卡为虚构样例（`tests/jib/cards_fixture.py`），不含任何真实笔记或知识库 ID。

另在本仓库现有 23 份 `docs/jib/*.md` 报告上试跑：numeric_validator 0 条；unit_validator 3 条（2 条混用币种提示待人工判断，1 条数量级跳变是误报，见第 2 节局限）；date_validator 1 条（"2025–2027 年"数据区间晚于截止日，提示合理）；logic_validator 13 条（12 条绝对化提示、1 条因果无证据）。
