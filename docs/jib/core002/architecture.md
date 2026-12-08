# JIB-CORE-002 架构说明：知识治理与检索安全引擎

编写：dev（Claude 子任务，代 Codex 开发）｜ 日期：2026-12-08 ｜ 状态：**待审**（交 Claude 主会话架构审核）
依据：CORE-002 任务单、JIB-OPENAPI-001 补充需求、`docs/jib/phase3/standards.md`、`docs/jib/test-isolation-plan.md`、`docs/jib/codex-handoff.md`。

## 一、设计原则

1. **默认拒绝**：缺少知识库 ID、来源缺失或无法解析、归属异常、审核状态未知、配置无效、hook 输入无法解析，一律拒绝，并写明原因。
2. **只读**：原始导出只复制不修改（raw 按 sha256 寻址，0444）；不实现删除；正式库写入只有一个永远抛 `NotEnabled` 的桩。
3. **不信任自报信息**：条目的知识库归属看条目自己的 `topics`，不看"请求的是哪个库"；审核状态看 registry，不看条目自带的字段；状态升级必须有外部证据。
4. **公开仓库无敏感数据**：真实知识库 ID 只在本机配置（`JIB_GATEWAY_CONFIG` / `~/.jib/gateway.json`）；审计日志只记哈希；测试全部虚构。
5. **复用已有模块**：`card_validator.split_sections`（分段）、`knowledge_audit.audit`（格式检查、标题近似、关键词重叠）、`retrieval_eval.parse_card_id`、`common.dump_json` / `read_text`。

## 二、模块与依赖

```
config  ←── gateway ←── bench_engine
   ↑           ↑
claude_hook    │
               │
card_schema ←──┼── unified_index ←── incremental
   ↑           │        ↑                ↑
dedup ←── importer ─────┘────────────────┘
(复用) card_validator / knowledge_audit / retrieval_eval / common
```

| 模块 | 行数（约） | 职责 |
|---|---|---|
| `config.py` | 200 | 配置校验（白名单与隔离/测试库不能重叠）、账号级工具清单、审核阶梯、哈希/令牌比对 |
| `gateway.py` | 330 | `RetrievalGateway`、`Registry`、`AuditLog`、`GatewayDenied` |
| `claude_hook.py` | 100 | PreToolUse hook（stdin JSON → exit 0/2） |
| `card_schema.py` | 340 | 编号解析（SK / SK-JHS）、新旧卡解析、`promote()` |
| `dedup.py` | 120 | 可配置标准化、精确重复、近似重复 |
| `importer.py` | 530 | 适配器、完整性报告、raw store、manifest、记录版本 |
| `unified_index.py` | 330 | 统计、全量判定、版本冻结、6 份输出 |
| `incremental.py` | 150 | 快照、差异、按变化重建、测试引擎接口、写入桩 |
| `bench_engine.py` | 400 | 锁定加载、隔离检查、污染检测、四种模式、盲评、预算 |

## 三、检索安全：两道关

```
Claude 会话 ──MCP 调用──► [claude_hook: PreToolUse] ──► GetNote MCP
                              拦账号级工具 / 非白名单 topic_id / Bash 账号级 REST

Python 代码 ──► RetrievalGateway ──► backend（只能经网关调用）
                 ① 调用前：mode、topic_id 全部在允许列表；账号级工具拒绝
                 ② 调用后：逐条校验 note_id、topics、隔离库/测试库/未知库、所请求的库
                 ③ registry 审核状态：低于下限 reject / flag；已下架总是拒绝
                 ④ 缓存键 (操作, mode, topic_ids, 查询, limit)；命中后仍按当前 mode 复查
                 ⑤ 审计日志 jsonl：只有哈希
```

### 关键决策

| 决策 | 理由 | 备选 |
|---|---|---|
| 验证模式整体需要授权，不只是访问隔离库时才需要 | 更简单、更难误用；验证模式本来就只用于隔离验证 | 只在请求隔离库时检查（任务单的最低要求） |
| 账号级工具在验证模式下也拒绝 | 账号级检索会跨所有库，包括与验证无关的测试库 | 验证模式放开 |
| 正式模式中，条目 topics 只要含一个白名单外的库就拒绝（`source_mixed_unknown`），两个白名单库都含则允许 | "多库混合"的危险在于混入未知库；白名单内部共享不构成泄漏 | 只允许单库 |
| 条目必须有 note_id | 没有 ID 就无法审计、无法查 registry、无法去重 | 用标题代替 |
| 缓存命中后复查 | 即使缓存被污染或配置变更，正式模式也不会放出隔离条目；成本很低 | 只靠缓存键隔离 |
| backend 放在闭包里，只暴露 `search_knowledge_base` / `get_note` 两个方法 | 网关对外没有指向原始 backend 的公开属性；`__getattr__` 对账号级方法名直接抛拒绝 | 子类继承 backend |
| registry 中同一编号出现多次时取最低状态 | 重复编号时无法确定是哪一张，按低的算（默认拒绝） | 取最高 |
| 审计日志加盐哈希、截取 16 位 | 能关联同一 ID 的多次调用，又不泄露原值 | 完整 sha256 |
| hook 在配置缺失时仍拦截账号级工具 | 账号级工具在任何情况下都不该用，不依赖配置 | 配置缺失时全部放行 |

## 四、导入与索引：数据流

```
导出目录（只读）
  │ importer：每个文件 sha256 → 已有则跳过（记 alias）
  │           新文件 → raw/<sha256>/<名>（0444）+ manifest 条目（version，同名递增）
  │           适配器解析 → 标准化记录 → 完整性问题全部进报告
  │           记录键 note:<id> 或 file:<路径>#<编号或序号>；指纹 = 标准化后 sha256
  │           指纹不变 → 不新增；指纹变化 → 新版本，旧版 current=false
  ▼
store/records.jsonl（current 版本）+ backup_status.json + last_import_report.json
  │ unified_index：card_schema 解析每条 → 分系列统计 → dedup → knowledge_audit
  │                full_index_check → is_full_index
  ▼
out_dir（一个版本一个目录）：skill_index.json/.csv、knowledge_audit.json、3 份 md
```

### 关键决策

| 决策 | 理由 |
|---|---|
| raw 按 sha256 分目录 | 同内容只存一份；文件名冲突不会覆盖；目录名本身就是校验值 |
| 记录指纹用标准化后的正文 | 只改空白或全半角不产生新卡（任务要求"重复导入不产生重复卡"） |
| 同一 note_id 内容变化 → 新版本；不同 note_id 同一编号 → 重复编号 | 区分"同一张卡修订"和"两张卡撞号" |
| 统计中最高编号、唯一编号数、卡片数分开，覆盖率 = 唯一编号数 / 最高编号 | 任务明确要求不能把最高编号当成卡片数 |
| SK 和 SK-JHS 各自统计缺号、重复 | 补充需求；两个库编号空间独立 |
| `is_full_index` 需要备份清单 | 没有清单就不知道应有多少条，不能声称全量 |
| v0.1 冻结；目录里已有其他版本时拒绝写入 | 历史抽样索引只保留不覆盖；避免新旧版本混在一个目录 |
| 增量快照从导出目录在内存中解析，不从 store 取 | store 只增不删，无法反映"导出中消失"的笔记 |

## 五、技能卡统一结构

- 格式判定沿用 `card_validator` 的规则（第 1 行 `SK-xxx｜中文｜English` 或含【核心原理】→ 新格式；`【技能卡 SK-xxx】` 标题、"英文名："行或【步骤 / 执行方法】→ 旧格式），但编号正则扩展到 SK-JHS。
- 所有缺失字段填 `"unknown"`；证据等级只照抄，旧卡"可信度"另存 `credibility`。
- `promote()` 是唯一的升级入口，返回新对象；拒绝条件：无证据、缺二审方或日期、日期非法或晚于今天、`same_source`、二审方为 Claude 或写卡方、平级或降级、未二审直接部署。

## 六、测试引擎

```
锁定加载（sha256 不符即拒绝）→ 题目字段检查（含答案类字段即拒绝）
 → 每题 × 每模式：构建上下文（knowledge 经网关 formal；skill 注入）
   → 污染检测（作答输入 vs 每条评分标准/参考答案，去标点，扣除题目 n-gram）
   → 预算守卫（预估超上限不调用）→ 作答器 → 累计费用（超上限停止）
 → 盲评：固定种子打乱、匿名编号、评分器只见 {anon_id, 题目, 评分标准, 参考答案, 满分, 答卷}
 → 还原 → 运行记录 run-<id>.json
```

评分标准只在 `_ProtectedSet`（只存 n-gram）和盲评答卷中出现，作答器的请求只有五个固定键。

## 七、请 Claude 审核的要点

1. 验证模式"整体需要授权"、账号级工具"任何模式都拒绝"是否符合预期。
2. "待更新""可能过时"放在候选等级（默认下限下会被拒绝）是否合适（open-issues 第 14 条）。
3. 白名单内部多库共享（条目同时属于两个白名单库）允许通过是否合适。
4. `card_validator` 不支持 SK-JHS 的问题是否在本任务内修（目前没有改已有模块）。
5. hook 是否应默认把 `get_note` 等按 ID 读取的工具列为拦截（目前需要通过配置开启）。
6. 备份清单和规范化备份 JSONL 的字段名需要与 JIB-OPENAPI-001 备份员确认。
