# 微信语音转写与来源核对

这是一套独立的 Windows 本机工具。主程序和选群页没有付费上传入口。命令行默认只做盘点。使用 Python 3.10 或以上版本的标准库，试用包内不含音频、服务账号或依赖环境。请只在可信本机、非系统固定盘、独立且不同步的目录中运行。数据和程序分开放，禁止把数据放进源码库。所有输入、输出及账本只限本人和获准的本机操作员访问。

本版语音工具和主程序均为 V0.366。以前处理过的批次沿用原账本，已有转写副本可以直接使用。

## 从哪里开始

- 第一次使用时先盘点音频。如果只有 TXT 里的「语音消息」占位，请先补齐音频和对应消息的索引。
- 需要精确控制群聊范围时，先单独处理私聊。群聊用单独的任务表和本人勾选的名单，两项都允许的音频才进入试转。
- 已经跑过的批次，先双击本目录的 `Progress.cmd` 查看进度和预算。若另一窗口在处理，先让它执行完。
- 已有合并副本时，双击本目录的 `Check-Copy.cmd`。先选原目录，再选副本目录，按下文「两步核对语音副本」核对。
- 手头已有转写 CSV 时，直接看「合并与查询」。可以合入多份同源结果，无需再次付费或手工拼表。

## 一次准备

1. 核实本机已导出可播放的语音，保留原件。TXT 里的语音占位没有声音。只采用有可靠索引的记录，按会话编号和消息编号精确关联。不得从名称、时间近似或文件顺序猜测。没有匹配、只有占位、缺少消息编号时先补本机索引。
2. 先确定有权处理哪些音频，排除含凭证、隐私或其他不应外传内容的录音。不确定的跳过。程序只能检查编号、路径、文件结构和返回文字，无法在发送前判断声音里说了什么。不能将全部录音自动标为同意。
3. 对已获准的文件，使用现有本机工具准备独立无标签的 PCM WAV 副本。建议单声道、16 kHz、16 位，标准 44 字节头，无额外信息块。每段 0.1 至 120 秒，最大 24,000,000 字节。不能把其他格式改扩展名冒充 WAV。已有 FFmpeg 且确认单个源文件为本机音频时，可使用下面的示例。这里只做本机格式转换，不调用语音服务。没有所需解码器时报告，不安装。转换失败保留原件并单独核对。

```powershell
ffmpeg.exe -nostdin -n -loglevel error -protocol_whitelist file -i .\source.mp3 -vn -map_metadata -1 -ac 1 -ar 16000 -c:a pcm_s16le -fflags +bitexact .\audio\clip-a.wav
```

4. 在独立数据目录生成 UTF-8 逗号分隔的 `jobs.csv`，表头和顺序如下。示例均为虚构。音频路径相对 `--root`，文件名用中性短名。编号须与本机证据表相同，使用不带隐私的短代号。只接受规范字母、数字、下划线、点和短横线等，不超过 100 字符，不能以符号开头或含连续十位数字。会话可有群后缀。遇到原编号不符合条件时，可以用本机已有索引生成同一套脱敏代号用于副本，不能改原件或截断编号。

```csv
conv_id,msg_id,chat_type,audio_file,approved
P1,M1,private,clip-a.wav,yes
G1@chatroom,M2,group,clip-b.wav,no
```

仅精确的 `yes` 表示该条已获准。群聊还须有本次手选名单。没有名单时，所有群聊默认排除。类型不明、冲突、重复双键、路径与被拒录音重合的行会跳过。已批准的相同音频按文件哈希只发一次，多个有效引用各自回填。

## 群聊由本人单独选择

1. 双击本目录的 `Choose-Groups.html`，点「选择群分类清单」，在本人电脑上打开与这批语音任务同源的 `老C-群分类清单.csv`。使用 UTF-8 逗号分隔文件。直接读取分类表时，无需另做候选表。无需选择证据表、录音或聊天记录。
2. 按群名检索，遇到同名群，核实分类和完整群编号再逐个勾选。没有明确语音数的群会显示「待盘点」，消息总数不代表语音数。无效行或重复编号不会进入可选列表。含连续十位数字的群编号会被排除；如有此类编号，请用本机同一套经核实的代号副本，不能截短或猜编号。换表会清空已选群。
3. 点「只看已选」，核对所有选项。搜索结果或当前页可能遗漏其他已选群。已选群超过一页时，逐页核对再点「下载 groups.csv」。将文件保存在不同步的本机目录，注意别误选以前的文件。名单只含群编号，不含群名或聊天内容。下载不会上传或开始转写。
4. 群聊独立任务表配合本次的 `--groups` 名单使用。群编号需逐字相同，不按群名、排序或日期推测，不补删 `@chatroom`。禁止拿整个分类表或候选表替代本人勾选的名单。任务行还必须逐条符合授权条件。私聊和群聊分开跑。

**表头要求**

分类表必须有唯一的群编号列和群名列。常见写法有 `conv_id,群名,分类` 和 `会话编号,群名,语音条数`。仅采用专门的语音数量列，如 `语音条数`、`语音数`、`voice_count`。名称重复的列或同一用途的多列会影响辨认。文件名或表头无法识别时保留原件，核实列的实际含义后处理。

已有单独群聊候选表时，仍可用「选择候选表」打开 UTF-8 CSV，表头和顺序为 `conv_id,name,count`。该文件的 `count` 必须专门统计语音条数。两种格式均只在本机打开。

## Windows 本机操作

在本工具目录打开 PowerShell。下方输入路径为示例，可按实际文件位置修改。首次只运行盘点，确认群计数为 0，核实可处理数和跳过原因。盘点不会调用 API。

```powershell
$inputs = @('--root', 'E:\LocalVoice\audio', '--manifest', 'E:\LocalVoice\jobs.csv')
python.exe -BS .\voice_run.py @inputs
```

仅在处理本人手选群的**独立群聊批次**时，改为使用群聊任务清单和本人下载的名单。例如先设置以下参数再运行盘点。

```powershell
$inputs = @('--root', 'E:\LocalVoice\audio', '--manifest', 'E:\LocalVoice\group-jobs.csv', '--groups', 'E:\LocalVoice\groups.csv')
python.exe -BS .\voice_run.py @inputs
```

群聊盘点时先确认 `private_rows` 为 0，再看不同群编号的计数。例子中选了 4 个群，若 2 个群有录音可用，1 个群只有尚未获准的录音，还有 1 个群在任务表中找不到，那么下列数字依次为 4、2、1、1。

| 字段 | 含义 |
| --- | --- |
| `requested_groups` | 手选的群数，相同编号只算一次 |
| `ready_groups` | 至少有一段通过本次本机盘点的群数 |
| `unavailable_groups` | 任务表有这个编号，但未找到符合条件录音的群数 |
| `missing_groups` | 任务表里完全找不到这个编号的群数 |

后三项之和应等于第一项。若有编号找不到，先核对来源和标识体系。群数、消息行数和去重后的音频数分别统计。可用录音可能已处理过，剩余预算请看带原清单的进度查询。

### 付费试转

先核对已有 OpenAI API 付款账户、当前模型权限、[官方单价](https://developers.openai.com/api/docs/models/gpt-transcribe/)与[数据处理说明](https://developers.openai.com/api/docs/guides/your-data/)。ChatGPT 订阅与 API 计费分开。仅本机进程使用已有环境变量 `OPENAI_API_KEY`，无需在聊天、命令参数或文件中填写。没有可用配置或单价上涨就停下。不要读取或转发任何密钥。

以下两条命令中只有第一条会收费。只发送获准的 WAV 音频和模型名，上传名统一为 `voice.wav`，固定发往 `https://api.openai.com/v1/audio/transcriptions`，服务方能够听到说话内容。没有额外发送表格、联系人、原始文件名或路径。首批最多 20 段去重音频。导出每次新建一个 CSV。

```powershell
python.exe -BS .\voice_run.py @inputs --mode trial --send-approved-audio
python.exe -BS .\voice_run.py @inputs --mode export
```

本机检查 `review_pilot` 和导出内容，核对相应录音、说话语言、专有名词、数字、否定词与关联。如果首批质量不合格或无法回听，不得宣称通过。确认质量后才运行下方第一条付费命令。默认最多 4 个并发请求，允许 1 至 8。第二条只导出本批已通过的结果。

```powershell
python.exe -BS .\voice_run.py @inputs --mode continue --pilot-reviewed --send-approved-audio
python.exe -BS .\voice_run.py @inputs --mode export
```

本机账本和导出文件位于 `E:\WeChatSecretary\VoiceTranscribe`，该盘须为不同步的本机固定盘。保护目录访问权限，内容为本机明文。保留原目录和所有账本，不要复制到别的电脑重复执行。无论重新启动还是换群，始终共享同一套预算。以每分钟 0.0045 美元预估，每段至少按 10 秒、其余向上取整至秒，在请求发出前按最多累计 50 美元限制提交。本机程序按公开单价保守预留，**不是服务商账单硬限额**，不计汇率、税费或其他程序的请求。每次尝试都计入预留，含失败和限流重试。`initial_estimate_usd` 是忽略历史进度的本批估算。所有 `micro_usd` 字段除以一百万即美元。

## 查看进度和预算

双击 `Progress.cmd` 可以在转写运行时查看已有账本的汇总。只读计数，不会打开音频、请求服务或新建账本。若首次使用尚无账本、账本暂时被占用或无法验证，则显示不可用。此时不能按零花费处理。

以下命令都不调用 API。第一条只读累计数，第二条还会重新核对所选清单及音频，计算本次剩余预估。使用上文同一组 `$inputs`。省略 `--summary` 可以获得仅含统计的 JSON。

```powershell
python.exe -BS .\voice_run.py --mode status --summary
python.exe -BS .\voice_run.py @inputs --mode status --summary
```

- `ledger` 按唯一音频计数。`attempts` 是尝试次数。`unconfirmed` 含发送中或结果不明，不能直接重发。`review` 需要本机核对返回内容。`retryable` 需先排查原原因。
- `batch.complete` 是当前清单已有结果的不同音频数。只有按相同顺序和关联登记过的清单，才统计可导出的消息行 `complete_rows`。一个音频可以对应多行。`pilot_returned` 只说明首批已返回，仍需人工复核。
- `remaining_estimate_micro_usd` 按待提交音频各再尝试一次计费估算。`fits_estimate` 只比较当前预算余额。若有失败、限流重试或价格变化，实际费用会有差异。

## 合并与查询

用本次 `export` 输出的文件替换下面的示例文件。选择与语音索引同批的原证据表，目标文件必须尚不存在，父目录须已建好。证据表为 UTF-8 逗号分隔，必须有会话编号、消息编号及可识别的正文、文本或摘要列。语音占位只与唯一双键精确合并。合并工具先写 `.partial`，成功后生成新副本，失败时保留暂存文件，换新目录再试。

```powershell
python.exe -BS .\voice_merge.py --evidence 'E:\LocalVoice\original\老C-evidence.csv' --transcripts 'E:\WeChatSecretary\VoiceTranscribe\transcripts-example.csv' --output 'E:\LocalVoice\review\老C-evidence.csv'
```

同一批原始证据的私聊、手选群等结果，可以重复指定 `--transcripts`，一次合并 1 到 32 份。只选本次要查的结果。三列转写表不含来源批号，工具无法识别不同账号或不同导出中偶然相同的编号，请先在本机核实同源。不要传入 `.partial` 文件。原件和输出各只指定一次。

```powershell
python.exe -BS .\voice_merge.py --evidence 'E:\LocalVoice\original\老C-evidence.csv' --transcripts 'E:\LocalVoice\private-final.csv' --transcripts 'E:\LocalVoice\selected-groups.csv' --output 'E:\LocalVoice\combined\老C-evidence.csv'
```

- 原证据的双键必须唯一。不同文件中同一双键的合规文字完全相同时，只写一次。同一个文件内重复、任何文字不一致或受限时，全都不填，文件顺序不影响结果。
- 先核对 `voice_rows` 是否等于已填 `matched_rows` 加未填 `unmatched_rows`。未填分为编号无效、原表重复、缺转写、单表重复、文字受限、文字冲突。未选群也可能计入缺转写。
- 再核对 `transcript_rows`。它等于已填行数加跨表去重 `deduplicated_rows`、无对应语音 `orphan_result_rows`、原表有歧义 `ambiguous_result_rows` 和受限或冲突等弃用行 `rejected_result_rows`。

将同批其余三表的副本放到新目录。原有单元格按原值保留，不要用电子表格软件打开可能包含公式的原件或副本。用 V0.366 的 `Start.cmd`，连接同批四表，在简报查看可查转写数。在「找人」输入关键词，点「查记录」，展开「语音转写」核对源行和原录音。点「查看来源档案」或「查看群分类」时会重读命中行并核对关联。私聊头像代表会话对象，群聊分类不能证明谁在说话。点「返回原检索」继续查看。转写可能有错，不作为原文、承诺或收支依据。

在「跟进」中查看有媒体待核的原问题。如果有「核对语音转写」，点开可在本机比对同一私聊的相邻语音、发言方向及证据行。仅支持能确认先后和身份的私聊。查看后状态仍为待核，请回听确认。群语音仍按本人手选范围单独处理。

## 两步核对语音副本

在本人可信的 Windows 电脑上，将完整包解压到新的非系统固定盘目录，保留原件。需要已有 Python 3.10 以上版本（含 3.10）和 Node.js 18 或更高版本。双击本目录中的 **Check-Copy.cmd** 还需 Python 自带的 Tk 文件夹选择器。检查过程只读、不联网，不调用语音服务。

1. 先选择**原始四表文件夹**，包含尚未追加转写的 `老C-evidence.csv` 和同批另外三表。
2. 再选择**合并后的四表副本文件夹**。证据表必须为 `voice_merge.py` 生成、只在末尾多出 `voice_transcript` 的新文件。另外三表要从原目录直接复制，不要重新保存或改编码。工具不会自动搜索或覆盖默认目录。

两组表的标准文件名为 `老C-monthly.csv`、`老C-relations-v2.csv`、`老C-群分类清单.csv`、`老C-evidence.csv`。本入口按 UTF-8 格式核对，允许 BOM。请使用固定盘上独立普通文件，不要选同步目录、快捷方式或硬链接。检查大表时等待终端返回。任一目录选错，取消后重新开始即可。

若没有 Tk，可在本目录用已有 Python 通过绝对路径选择。下面的目录均为示例。使用 `--receipt` 只输出一行脱敏 JSON，省略它可以看中文结果。命令行回执不弹出文件夹选择器。

```powershell
python.exe -I -B -S .\check_copy.py --original 'E:\LocalVoice\original' --copy 'E:\LocalVoice\combined' --receipt
```

| 退出码 | 结果与下一步 |
| --- | --- |
| 0 | 两份证据表的原有字段和顺序一致，另三表逐字节一致，至少一条转写可查，五项有样本且查回同人跟进原行，无已识别的列名、未关联或月度对账问题。仍须本机抽听。 |
| 3 | 结构检查完成，还有待核项。可能没有可查转写、查询缺样本、同人跟进待核、有未关联证据、列名提示或月份差异。请用主程序选择副本查看原因。 |
| 1 | 核对中断。可能选错目录、表格不完整、原有字段被改、转写关联不唯一、文件发生变化或运行环境不满足。保留原件，核对提示后再试。 |
| 2 | 本人取消了选目录。 |

`counts.matched_rows` 是可查转写的证据行数。`unlinkedRows` 统计全部类型的未关联证据。`route` 只说明抽查的那一条跟进与档案的关系。转写会因跳过未选群、未获准或结果待核等情况少于语音占位。不要以补齐数字为由重发录音。此检查不能证明语音授权、说话人身份、转写语义或全部历史完整性，也不能代替 Windows 界面与 iPhone 实机往返。


## 发生中断时

- `separate_group_manifest` 表示使用选群名单时还有可提交的私聊录音。分开清单，私聊不要传入 `--groups`。群聊盘点应显示 `private_rows` 为 0。旧混合批次仍可查进度和导出已有结果。
- `pilot_required` 或 `pilot_held` 提示需要完成当前首批复核。不要通过换序或切换名单跳过。仅在本机人工复核并决定结束旧试转时，运行 `python.exe -BS .\voice_run.py @inputs --mode close-pilot --pilot-reviewed` 关闭旧批次限制。需沿用原清单、音频、顺序和手选群名单。`pilot_mismatch` 表示不能据此关闭原试转，请核实原批次，不能改账本。该操作不发送、不清空账本，后续新清单仍从试转开始。
- `rate` 降低并发。只有明确的限流会自动重试，最多两次。`uncertain` 代表请求可能已经送达，绝不自动重发。按同一批次恢复时跳过已完成和结果不明的音频。`review` 或 `check` 需在本机核实空返回或被过滤项目。
- `auth`、`quota`、`model` 或 `api_configuration` 表示需核实账户、配额、当前模型或格式。停止新增请求，不自行购买或换服务。`budget` 表示下一次预留会超出预算。
- `changed` 或 `manifest_changed` 表示音频或关联变化，先核对原清单。`check_files_state_or_lock` 请核对清单格式、固定盘、目录、账本和是否有另一实例。不要另建一套空账本重跑。
- 只向协作窗口报告数量、费用估算、状态及阻塞。不要发送名单、原始资料、路径、截图或文字内容。

## 合成测试

`python.exe -BS -m unittest test_plan test_merge test_run test_workflow test_copy_integrity test_check_copy` 仅用合成音频和模拟应答。选群页测试为 `python.exe -B test_groups.py`，仅在已有 Playwright 与 Chromium 的开发环境中执行。真实服务、Windows 文件锁、微信音频和 iPhone 仍需实测。
