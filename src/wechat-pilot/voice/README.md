# 微信语音转写与来源核对

这是一套独立的 Windows 本机工具。主程序和选群页没有付费上传入口。命令行默认只做盘点。使用 Python 3.10 或以上版本的标准库，试用包内不含音频、服务账号或依赖环境。请只在可信本机、非系统固定盘、独立且不同步的目录中运行。数据和程序分开放，禁止把数据放进源码库。所有输入、输出及账本只限本人和获准的本机操作员访问。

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

在本机另做候选表，UTF-8 CSV 表头为 `conv_id,name,count`，只列群聊。只在本机打开 `Choose-Groups.html`，选择这份表，逐个勾选并下载 `groups.csv`。下载不收费，不发音频。名单只保留编号。候选表最多 5,000 行、2 MiB。按群名检索时注意同名群的编号。将下载位置选在不同步的本机目录。私聊清单和群聊清单建议分开跑，避免已批准的群混进私聊首批。群批次另加 `--groups` 参数，使用本人本次选择的名单。禁止用候选表直接代替手选名单。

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

## 合并与查询

用本次 `export` 输出的文件替换下面的示例文件。选择与语音索引同批的原证据表，目标文件必须尚不存在，父目录须已建好。证据表为 UTF-8 逗号分隔，必须有会话编号、消息编号及可识别的正文、文本或摘要列。语音占位只与唯一双键精确合并。合并工具先写 `.partial`，成功后生成新副本，失败时保留暂存文件，换新目录再试。

```powershell
python.exe -BS .\voice_merge.py --evidence 'E:\LocalVoice\original\老C-evidence.csv' --transcripts 'E:\WeChatSecretary\VoiceTranscribe\transcripts-example.csv' --output 'E:\LocalVoice\review\老C-evidence.csv'
```

如果私聊和不同批群聊都要查，先在本机合并各**互不重叠**批次的最新转写 CSV，只保留一次表头 `conv_id,msg_id,transcript`。同批首轮和最终导出只用最终版本。禁止拼接原聊天表。重复双键无法安全回填。

将同批其余三表的副本放到新目录。原有单元格按原值保留，不要用电子表格软件打开可能包含公式的原件或副本。用 V0.364 的 `Start.cmd`，连接同批四表，在简报查看可查转写数。在「找人」输入关键词，点「查记录」，展开「语音转写」核对源行和原录音。转写可能有错，不作为原文、承诺或收支依据。

## 发生中断时

- `pilot_required` 或 `pilot_held` 提示需要完成当前首批复核。不要通过换序或切换名单跳过。仅在本机人工复核并决定结束旧试转时，运行 `python.exe -BS .\voice_run.py @inputs --mode close-pilot --pilot-reviewed` 关闭旧批次限制。该操作不发送、不清空账本，后续新清单仍从试转开始。
- `rate` 降低并发。只有明确的限流会自动重试，最多两次。`uncertain` 代表请求可能已经送达，绝不自动重发。按同一批次恢复时跳过已完成和结果不明的音频。`review` 或 `check` 需在本机核实空返回或被过滤项目。
- `auth`、`quota`、`model` 或 `api_configuration` 表示需核实账户、配额、当前模型或格式。停止新增请求，不自行购买或换服务。`budget` 表示下一次预留会超出预算。
- `changed` 或 `manifest_changed` 表示音频或关联变化，先核对原清单。`check_files_state_or_lock` 请核对清单格式、固定盘、目录、账本和是否有另一实例。不要另建一套空账本重跑。
- 只向协作窗口报告数量、费用估算、状态及阻塞。不要发送名单、原始资料、路径、截图或文字内容。

## 合成测试

`python.exe -BS -m unittest test_plan test_merge test_run test_workflow` 仅用合成音频和模拟应答。选群页测试为 `python.exe -B test_groups.py`，仅在已有 Playwright 与 Chromium 的开发环境中执行。真实服务、Windows 文件锁、微信音频和 iPhone 仍需实测。
