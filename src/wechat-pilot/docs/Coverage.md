# 离线试用版功能核对表

按用户提出的场景编号整理。可用指列出的窄范围流程可操作。部分表示仅覆盖其中一步，未接入表示没有该能力。每行描述当前边界。自动测试按流程抽查，未逐项进行真人验收。

基础流程见 test_pilot.py，报价和承诺见 test_followup.py，事项及日历见 test_work.py，群聊、报价计算、文件、报告及跨浏览器恢复见 test_tools.py。 执行 python -I -B -S test_coverage.py 可核对编号和所引用的检查文件是否齐全。仅验证清单关联，不能替代业务验收。

|编号|场景|状态|范围与缺口|
|---|---|---|---|
|001|重要消息筛选|部分|线索排序，早报先列三条，风险可展开。报价变化按订单汇总，按报告日筛选后直达待核原话，见 test_deal_brief.py。早报与待办可核对未推荐询价，独立风险和承诺仍保留，见 test_lead_brief.py。早报按报告日直达待核回访，见 test_callback_brief.py。批量导入优先核对暂停联系且仍有事项的人，见 test_batch_review.py。简报剩余人数与恢复上次位置见 test_batch_brief.py 按人优先核对及只播报人数见 test_reply_priority.py。|
|002|未回复消息|部分|按发问方向标出待核话题，单列简短回应和未匹配答复。仅覆盖部分证据表短句。见 test_sheet_waiting.py。待核对优先工作消息加密交接，见 test_reply_transfer.py。按未推荐原因分页核对多单、时间与后续线索，见 test_reply_skip.py。同一订单下区分部分款式、尺码和颜色，见 test_reply_variant.py。按话题保留推迟回答的部分及回复证据，见 test_reply_partial.py。标明前天、昨天和今天的片段可换算具体日期，见 test_wechat_relative.py。只带时间的多行单聊可指定同一天并确认发言方向，见 test_wechat_day.py。按日期筛选表格后提示同代号后续记录，可单独延长到最近日期，见 test_window_replies.py。可按订单整理 2 至 6 条手填答复，见 test_combined_reply.py。可按头像逐人核对并优先定位等待最久的人，见 test_reply_people.py。分订单核对连续提问、部分答复、暂缓和取消，话题规则可能误判，见 test_inbox.py 按人优先核对及只播报人数见 test_reply_priority.py。|
|003|群聊总结|部分|在本机页面由证据对照群分类，须有共同编号。脚本验证见 test_sheet_panel.py，浏览器待验。按同名编号从证据返回群分类表，未推测负责人。见 test_csv_routes.py。可查本机群分类结果，不从分类推断群聊结论。见 test_local_tables.py。单群分类速览与翻页、提及和负责人建议，同单后续对照与核对任务。依赖明确单号和输入顺序，无法判断最终决定和完成状态，见 test_group.py、test_group_order.py|
|004|语音转写|部分|已接浏览器本机中文单句听写接口，实音识别待验，不读取微信语音文件。本机听写控制见 test_voice.py。需真机核对中文口音、停顿和误听。|
|005|无效信息过滤|可用|忽略与撤销，早晚报按联系人和通知开头合并相同全文，支持预览、展开、暂停和恢复，不影响微信通知，见 test_fold.py|
|006|好友档案|可用|按临时档案编号回顾，保留本次已确认头像并分开发言方向。见 test_sheet_recap.py。承诺列表沿用本次档案编号及已确认头像，发言方向另列。见 test_sheet_pledges.py。同名档案按本次编号区分，网页可手选并确认临时头像，实拍照片待验。见 test_sheet_identity.py。往来变化默认临时编号，核实同一人后可看本机头像。见 test_wx_periods.py。跨批查询可经逐会话确认显示同代号本机头像见 test_memory_wx_faces.py。保存前预估共用头像人数，可跳回纠错，见 test_shared_preview.py。共用头像分组复核及草稿、跟进对象提示，见 test_shared_faces.py。按名单选图自动跳过已勾选的人，支持返回原图纠错，见 test_album_queue.py。按筛选名单批量选图并限制候选范围，见 test_scoped_album.py。缺照片时优先显示有待核对消息的联系人并可直接补头像，见 test_missing_faces.py。批量头像核对可按状态逐张定位，见 test_photo_jump.py。相册多图可按照片指定联系人并拦截重复，见 test_album.py。单条可选附图，切换代号重置选择，见 test_single_face.py。可随多条交接附头像，核对同名冲突并保护已有头像，见 test_message_face.py。加密头像包可跨代号手动指定并拦截重复，见 test_photo_remap.py。导入前区分同名联系人见 test_alias_split.py、test_wechat_receive.py。单人头像可粘贴和拖入，见 test_photo_paste.py，真机待测。单张头像本地裁剪与遮屏清理见 test_crop.py。重名照片手动指定代号见 test_photo_assign.py。本地 vCard 内嵌照片匹配见 test_vcard.py。大头像网格与缺图筛选见 test_gallery.py。独立加密头像交接与冲突保护见 test_photo_pack.py。交接时核对本机头像与相似代号见 test_identity.py。本机选图、批量头像和加密恢复见 test_avatars.py。查人，保存分类及资源备注。批量追加可核对重合代号、另用新代号或跳过，保留原档案，见 test_table_intake.py、test_table_identity.py 跟进头像放大见 test_face_zoom.py。|
|007|自动分类|部分|采购与供货自动建议、双向线索单独核对、每页批量确认及撤销，同事自述和多种身份单独核对，无明确线索需手动分类，支持头像和称呼，见 test_classify.py、test_classify_roles.py|
|008|历史关系|可用|按可核对的会话与人物编号查看跨年往来天数及双方行数，不推算亲疏。见 test_sheet_recap.py。可在明确的联系人关联范围按月查词并核对发言方向。见 test_sheet_topics.py。两表共同编号列有歧义或列名不一致时停止联查。见 test_sheet_identity.py。按同一会话及已识别的人物编号回顾历年往来。见 test_sheet_track.py、test_csv_routes.py。同批人物与证据按共同编号往返，未生成关系推断。脚本验证见 test_sheet_panel.py，浏览器待验。本机人物和证据表双向核实，多编号需同时匹配。见 test_csv_routes.py。本机人物表只读检索并按编号查证据，不跨表推断关系。见 test_local_tables.py。共用截止日比较连续两期发言、双方发言天数和跨期中断，按条核实来源。见 test_wx_periods.py。月度回顾显示当月私聊和群聊会话数，关系表按临时代号逐月列双向发言量，不推断亲密度。见 test_life_review.py。单文件本机核对页，见 test_local_audit.py。跨文件序号间隔可在本机定位相邻行，见 test_memory_receipt.py。批次失败可交接脱敏故障位置，见 test_memory_remaining.py。可预览并复制脱敏对账差额摘要，见 test_memory_totals.py 和 test_memory_db_compare.py。年表和近况按发言情况筛选日期、跨页定位与返回，见 test_memory_yearly.py。跨年度首条文字与两个 30 天窗口对照，见 test_memory_yearly.py。跨批中断后独立诊断剩余文件，见 test_memory_remaining.py。七类预期批量录入及合计核对，见 test_memory_totals.py。跨批冲突双向定位与脱敏提示，见 test_memory_diagnostics.py。跨批查询前核对预期编号、缺批与重复，见 test_memory_batch_numbers.py。跨批年度往来与匹配数分列，缺年提示及定位见 test_memory_yearly.py。跨批匹配按会话聚合与返回原页见 test_memory_focus.py。跨批查询可用临时编号隐藏代号见 test_memory_mask.py。本机 SQLite 与 WX1 可分私聊群聊对照见 test_memory_db_compare.py。本机 SQLite 汇总查看与云端隔离见 test_memory_db_view.py。第一版 SQLite 逐会话声明数、解析数与入库数对账见 test_memory_db_counts.py。离线核对 SQLite 表结构与字段映射缺口见 test_memory_schema.py。wx1 摘要数量回执及来源序号间隔检查见 test_memory_receipt.py。wx1 跨批只读统计及过滤对账见 test_memory_counts.py。wx1 当天同一会话跨批上下文见 test_memory_neighbors.py。wx1 按年定位与全结果翻页见 test_memory_pages.py。wx1 多批只读查询和跨批冲突阻断见 test_memory_multibatch.py。wx1 秒级查阅和四列预览见 test_memory_wx1.py。纠错后重新计算相识证据、愿望和人数，见 test_memory_rejected.py。按原话记录相识核对结果并随加密备份恢复，见 test_memory_judgment.py。按说法与发言方核对多条相识线索，见 test_memory_accounts.py。分开核对最早消息与介绍人、场合或加微信线索，见 test_memory_meeting.py。从大表原话核对当天相邻双方消息，见 test_memory_context.py。按最早主题记录查找相关人并核对历年双方往来，见 test_memory_people.py。流式回顾大表中的历年本人陈述，见 test_memory_table.py。按主题回顾跨年陈述与双方往来，见 test_memory_topic.py。逐年比对表格与本页覆盖和疑似重复，见 test_memory_years.py。暂缓名单支持加密恢复，见 test_table_pending.py。当前批次可重选原表校验范围并继续核对暂缓代号，见 test_table_resume.py。表格追加可跳过未逐个核对的重合代号，见 test_table_hold.py。同名历史记录可在临时副本手动拆分、立即撤回，受限消息不移动，见 test_history_split.py。按联系人查看经导入的时间线|
|009|关系图谱|可用|手动登记有向或双向关系，显示共同联系人、归档及恢复，见 test_links.py|
|010|人脉搜索|可用|人物和证据搜索结果均可进入联系前回顾。编号歧义时不以人名关联。见 test_sheet_recap.py。同一批编号在人物搜索与证据结果中保持相同临时标签。见 test_sheet_identity.py。本机页面可按称呼或稳定编号查人物。脚本验证见 test_sheet_panel.py，浏览器待验。完整编号精确查询，关联后在当前范围继续按词查找。见 test_csv_routes.py。可按人物表实际字段搜索称呼或编号。见 test_local_tables.py。按本期方向、此前双方发言和编号组合搜索。见 test_wx_periods.py。导入前可检索表内代号、核对往来日期与本机照片，见 test_table_people.py。可用最近查看筛选当前页面打开过的联系人，见 test_recent_faces.py。头像候选支持称呼、分类和备注组合匹配，见 test_person_lookup.py。事项可按代号及称呼检索全样本，见 test_recipient.py。多关键词检索代号、资料及往来|
|011|生日纪念|可用|月日登记、闰日调整、未来 30 天清单及草稿，见 test_care.py|
|012|重要事件|可用|客户档案可直接建事项，列表与导出按代号精确筛选，见 test_person_work.py。建事项并设置优先级和时间|
|013|人情往来|可用|wx1 跨批区分双向帮助回顾、意愿与求助见 test_memory_help_batches.py。双向帮助回顾见 test_memory_help.py。记忆库试批结构检查见 test_memory_contract.py。按发言方区分帮助回顾、自述、意愿与求助，核对上下文后手动登记，见 test_memory_help.py。手工双向登记与统计、作废恢复、自选待致谢、草稿、撤销与备份，不自动发送，见 test_exchanges.py|
|014|维护提醒|部分|从待核提问点开对应原句，可起草通用提醒，手动确认后保存。见 test_sheet_waiting.py。展开承诺来源可起草通用提醒。演示模式不提供写入。见 test_sheet_pledges.py。核实证据后可起草独立提醒，需本人补全并确认，未自动关联联系人。脚本验证见 test_sheet_panel.py，浏览器待验。英文退订与拒联暂停主动建议，仅拒接电话单独提示，见 test_holds_english.py。按个人间隔提示，已安排客户不重复建议，手动及来信拒联限制跨入口生效，待核提醒优先于新回访建议，依赖当前样本，见 test_holds.py、test_lead_alert.py、test_callback.py|
|015|拜访问候|部分|支持拜访安排及按称呼生成的中英文问候，未发送。拜访预填见 test_travel.py，称呼语气见 test_style.py。需分别核对两种语言的称呼。|
|016|潜客识别|部分|部分英文询价和采购意向可识别，见 test_english_leads.py。来信购买意向与询价证据、同单合并及终止后重开，排除拒联与风险，商机列表、汇总及语音计数一致。模糊表述和无编号取消需核对，见 test_leads.py、test_lead_brief.py|
|017|客户需求|部分|按客户和订单汇总历次需求、定位变更、预填报价和核实事项，单条明确订单可逐行带入 2 至 30 项商品，多条或歧义须复核，见 test_needs.py、test_need_lines.py|
|018|跟进周期|部分|完成后逐期顺延，每天和每周从当前期推进，月末和闰年保留原定日期偏好。仅在本机生成，见 test_cycles.py|
|019|流失预警|部分|可筛选上期有记录本期未见的会话，不推断客户流失。见 test_wx_periods.py。按个人来信间隔中位数提示异常，排除已排期、暂停和拒联线索，旧样本仅回看，未验证流失预测，见 test_cadence.py|
|020|老客激活|部分|可按停顿后双方再次发言回查前后记录，不代发消息。见 test_wx_periods.py。按天数建立回访，手工回访按客户及明确单号对照同单来信并打开原事项。逐批记录已核来信，支持恢复及补录提示。仅限当前样本，未代发消息，见 test_callback.py、test_callback_read.py、test_callback_brief.py|
|021|商机|部分|询价筛选接入商机金额，按客户与单号取最新保存报价，按币种统计未过期在跟订单。分列尚未核对的变更金额。取消和成交需手动标记，未预测成交率，见 test_deals.py、test_deal_changes.py|
|022|询价|部分|同一提问可分开核对报价和运费的回应，仍需核实实际价格。见 test_sheet_waiting.py。询价词筛选及同单历史需求核对，可预填明确规格和数量，可带入合规单号，支持多规格逐行计价和改量重算，单价与期限需手填，见 test_needs.py、test_need_lines.py|
|023|报价后追踪|部分|按联系人、订单及报价版本分组，提示取消及跨单风险。在商机金额核对保存后同单变更并登记跟进，支持分批核对、恢复待核及追加提醒。早报有后续变更时先查看最新线索。可按版本手动登记已发、撤销、筛选新版未登记及核价，见 test_quote_sent.py。本轮已登记时保留改稿前同单变化与已核记录，关闭后另存重开，见 test_deal_round.py。未自动验证发送，无编号需人工核实，见 test_deal_changes.py、test_deal_check.py、test_deal_brief.py|
|024|未成交原因|可用|手选原因、重开及周月汇总，按事项统计，见 test_followup.py|
|025|资源匹配|部分|按产品区分停供，地区分筛、按相关采购验收及拒收排列、带入比价，未核实供货能力，见 test_match.py、test_supply.py|
|026|供应商库|部分|手工分类、关键词查找、供货冲突隔离并回查档案与采购及拒收历史，未核资质，见 test_supply.py|
|027|历史采购|部分|按采购事项、有效批次代号和已结束检索，分单位汇总验收并查看拒收依据，未接采购系统。采购批次回归见 test_delivery.py。再以两个计量单位检索旧单，核对数量未被相加。|
|028|供应商比较|部分|需求候选带入、同规格含运费比价、最长交期、历史验收及采购预填，未核资质和税费，见 test_suppliers.py|
|029|交货跟踪|部分|将交期问题与同单发货表述对照，不自动确认发货。见 test_sheet_waiting.py。支持分批验收、待补筛选、作废和防提前结单，可按合同讨论稿建立待核实批次，未接实时物流，见 test_delivery.py 和 test_contract_tasks.py|
|030|质量问题|部分|记录拒收原因、处理结果，筛选待处理批次并可重新核实，未接外部售后系统。拒收流程见 test_delivery.py。|
|031|应收|可用|本机证据表把应收候选与实际收款分开，不生成已到账状态。见 test_sheet_cash.py。手工单据、分笔核对、余额和逾期，见 test_ledger.py|
|032|应付|可用|按币种独立统计手工应付和待核余额，无付款操作，见 test_ledger.py|
|033|报价变化|可用|手动保存历史版本、同条件单价变化及复用。同单预览及历史版本支持商品增减、数量、单价和小计差异，见 test_prices.py、test_order_revision.py|
|034|对账|部分|本机四表逐行回查收支原句，按发言月核实后按币种汇总。见 test_sheet_cash.py。月度回顾按币种逐笔手动核实收支，报价和应收无法计入，勾选只保留在本次查看中。见 test_life_review.py。分笔核对、撤回、脱敏清单总额与累计已核只读比对，未逐笔匹配外部流水或验证到账，见 test_statement.py|
|035|财务遗漏|部分|月报按月份核对收付，缺记录和未核实均不当作零收入。见 test_sheet_month.py。提示优先列空白、币种不明及重复金额，缺项不补零。见 test_sheet_cash.py。同月同类同币种同额候选整组暂不合计，不识别跨月重报。见 test_life_review.py。按工作事项核对缺单、反向、作废、缺代号、已结有余额，人工补录，未记录的业务无法发现，见 test_gaps.py|
|036|工作安排|部分|支持恢复原消息或已保存联系人，见 test_restore_party.py。跟进编辑可核对原消息及联系人差异，见 test_work_origin.py。今明两天的安排支持头像核对、组合搜索和定位提醒，见 test_day_faces.py。行动句和相对日期提取|
|037|员工反馈|部分|代记反馈与下一步，保留原备注及交接历史，未接入员工端，见 test_team.py|
|038|进度|可用|回看工作推进、遇阻返工与交付表述的逐月变化，不等于项目完成率。见 test_life_review.py。状态、责任人、变更记录。事项更新与完成记录见 test_history.py。|
|039|未完成提醒|部分|页内提醒与日历导出。关联询价变化时到期先核对，保留手动安排。已发参考版按设备日期提示到期及近期过期，按同版核实事项去重，保留改名后关联并校验跨设备补入，见 test_quote_expiry.py、test_expiry_link.py。后台及未关联提醒无法判断，见 test_lead_alert.py|
|040|部门协调|部分|按负责人筛选团队任务、转交、撤销及时间冲突检查，未共享分派，见 test_team.py|
|041|项目归档|部分|同项目列表及导出按代号、范围和完整项目匹配，匿名流程单独核对，见 test_project_focus.py。按完整项目和联系人动态归档本地工作事项，区分进行中、待收尾和已归档，支持查漏、历史、重开移出，见 test_project_archive.py。可核对已导入同单来信并登记内部核实，见 test_archive_letters.py。早报从最后事项结束下一分钟起筛选变更，补记备注不推迟提醒，旧版时间估算，见 test_archive_brief.py 和 test_archive_anchor.py。未归集外部原件或实时消息|
|042|时间线|可用|月报按时间定位本人原句，原句展开后可回顾关联往来。见 test_sheet_month.py。按年筛选本人想法，保留其他年份的说法，同日多种表述标记待核。见 test_sheet_ideas.py。按导出年月查看有记录天数，回查问题及承诺后可返回原年份。见 test_sheet_recap.py。可按原表先后核对同单同主题的多次变化，无法排序时需人工复核。见 test_sheet_pledges.py。逐月查词按导出年月倒序，日期无效的行另列。见 test_sheet_topics.py。可从带明确订单标记的原表记录查看同单的前后日期。另见 test_csv_routes.py。见 test_sheet_identity.py。按相邻有记录的导出日期查原表，月级时间不补日期。见 test_sheet_track.py、test_csv_routes.py。联系人及单项变更历史。项目变更时间线见 test_history.py，联系人档案另须核对原话顺序。|
|043|负责人|可用|可设置及检索。负责人变更见 test_history.py，交接筛选见 test_team.py。|
|044|项目变更|可用|查单时固定原文字列，排除相似单号、网址片段和其他人的同号记录。见 test_sheet_identity.py。本地工作项目按联系人汇总跨事项变更，含已结束、筛选、转入隔离和回查，旧记录不补推，见 test_history.py|
|045|延期风险|部分|按原约日期筛选改期、取消及已做表述，暂不判定逾期或完成。见 test_sheet_pledges.py。按联系人和订单比对交期、核对更正、预览流程改期，批次需人工核实，见 test_delay.py|
|046|我的承诺|部分|当月本人承诺、改期和已做表述按日期列出，需核对实际履约。见 test_sheet_month.py。从同一档案进入本人承诺及改期线索，按原句回看。见 test_sheet_recap.py。本机证据表识别部分本人承诺短句，能回看来源和明确同单后续。见 test_sheet_pledges.py。按明确单号回顾本人发言，未标号的改口需另查。见 test_sheet_identity.py。可从本人承诺回查改期或取消，不自动勾选履约。见 test_sheet_track.py、test_csv_routes.py。月度回顾给出本人承诺候选的源文件位置，不推断已完成。见 test_life_review.py。翻页保留待办草稿并可定位，见 test_memory_task_drafts.py。可在本次查询内调整已建待办的标题与核对时间，见 test_memory_followup.py。手动确认后另建独立个人待办，见 test_memory_followup.py。未核实保存的标记防误清空，见 test_memory_guard.py。承诺标记本机加密保存与恢复，见 test_memory_progress.py。承诺人工标记与撤销，见 test_memory_manual.py。按多种后续表述筛选承诺，见 test_memory_trail_filter.py。跨批查同一发言方同单后续，见 test_memory_trail.py。跨批按主题核对本人行动句，见 test_memory_promises.py。支持常见英文承诺和同单完成线索，见 test_english_promises.py。第一人称行动句，按订单和主题核实改期、兑现与取消，支持撤销，见 test_promises.py。批量新增承诺按方向核对，见 test_batch_review.py|
|047|对方承诺|部分|从联系前回顾进入对方承诺，也可检查与本人提问有关的承诺及改期。见 test_sheet_recap.py。按方向复核其他人的承诺。已标群聊不参与，私聊标记不明的候选仅供手动回查。见 test_sheet_pledges.py。按明确单号核对对方说法，群内无人物编号时仍需核实发言人。见 test_sheet_identity.py。可从对方陈述回查前后有记录的日期，群聊会话不等于个人。见 test_sheet_track.py、test_csv_routes.py。翻页保留待办草稿并可定位，见 test_memory_task_drafts.py。可在本次查询内调整已建待办的标题与核对时间，见 test_memory_followup.py。手动确认后另建独立个人待办，见 test_memory_followup.py。未核实保存的标记防误清空，见 test_memory_guard.py。承诺标记本机加密保存与恢复，见 test_memory_progress.py。承诺人工标记与撤销，见 test_memory_manual.py。按多种后续表述筛选承诺，见 test_memory_trail_filter.py。跨批查同一发言方同单后续，见 test_memory_trail.py。跨批按主题核对对方行动句，见 test_memory_promises.py。英文第一人称承诺按发言方向归类，见 test_english_promises.py。对方行动句，同发言方后续核对，缺编号与多主题需人工确认，见 test_promises.py。按对方承诺筛选本批联系人并逐人核对，见 test_batch_progress.py|
|048|等待回复|部分|同单承诺或改期线索附在未核问题下，不自动认定为具体答复。见 test_sheet_recap.py。本人和对方的提问分开核对，支持多话题、取消、追问、跨月回话和回读原句。见 test_sheet_waiting.py。按人和明确订单核对我方提问、部分回话、取消及手工等对方事项，报价另查，无编号及语义需人工确认，见 test_waiting.py|
|049|截止日期|部分|部分明确日期和今天、今晚、明天、后天按发言日期推算，原约与改期分开显示。见 test_sheet_pledges.py。英文承诺支持常见相对日及明确日期，见 test_english_promises.py。相对日、星期及日期推算，交期歧义与日期合法性检查，需确认，见 test_delay.py|
|050|长期遗漏|部分|快捷筛选把较早的候选排在前面，可限定最晚提问日期。缺少可靠编号时需手动核对。见 test_sheet_waiting.py。按本机到期和资料间隔分级，支持手动登记电话或面谈日期，无实时同步，见 test_revisit.py|
|051|模仿语气|部分|可参考重复草稿开头设置称呼语气，仅模板正文，见 test_style.py|
|052|区分对象|部分|证据卡区分关联档案和实际发言方向，头像不代表发言人。见 test_sheet_identity.py。分类预选熟悉或简洁。回复语气回归见 test_style.py。对同一问题切换对象后需重新核对称呼。|
|053|多语言|部分|英文报价请求与延迟答复分话题核对，见 test_english_leads.py。中英场景模板，无通用翻译|
|054|长消息精简|部分|自动或临时摘取变更、限制与期限，可定位原文，规则不能确认最终有效版本，见 test_digest.py|
|055|回复风险|部分|承诺与敏感词提示，对方明确拒联时停用部分草稿入口，见 test_holds.py，逐类对照单条原消息和草稿的编号、价格、单位、日期及税运条件，需人工核实，见 test_facts.py|
|056|文件分类|部分|按名称后缀推测、按类筛选，未识别实际业务归属，见 test_versions.py|
|057|图片识别|部分|可选本机 Tesseract，英文送货单识别、校对和交货事项见 test_ocr.py。中文及真机待验，未接微信相册|
|058|合同报价检索|部分|支持搜索证据表已有整列文字，未保存的部分不补全。见 test_local_tables.py。文本及 DOCX 检索，可选本机 PDF 文字层、物理页码与空页提示。未接扫描件和旧版 DOC，见 test_pdf.py 本机附件检索见 test_attachments.py，Word 正文检索见 test_word.py。|
|059|版本管理|部分|跨次核对当前和历史指纹、停用、备份、两版差异待办，无原件库及签署认证，见 test_register.py、test_versions.py|
|060|模糊查询|部分|本机页面分块读取联合文字列，支持组合检索和翻页。脚本验证见 test_sheet_panel.py，浏览器待验。证据文字列联合检索，标注命中列，同一行不重复显示。保留关联范围，支持返回上次检索。见 test_csv_routes.py。本机四表支持同一单元格多词与全角匹配，不作语义扩展。见 test_local_tables.py。表内可按话题和发言方向定位联系人并保留上下文，见 test_table_topic.py。所选文件的顺序字符匹配|
|061|约会识别|部分|明确单日单时的会议和拜访原话可预填时间，未自动认定约定。由原话进入预约见 test_meeting.py。|
|062|冲突检查|部分|同负责人重叠提示，可用脱敏 ICS 核对本人事项和外部忙时，支持异地 IANA 时区和夏令时检查，支持每日和每周定时会议、间隔及 EXDATE 例外。支持每月固定日期、第几个星期几、单次取消及改期。支持指定月份年度、全天重复和工作日筛选。整组改期未支持，见 test_calendar.py、test_zones.py、test_series.py、test_calendar_month.py、test_calendar_year.py|
|063|会前人物资料|可用|联系前回顾一次扫描汇总双方问题、承诺、改期及月度往来，支持查原句。见 test_sheet_recap.py。会议卡片汇总工作联系人资料、待办、承诺与往来，按编号筛选，见 test_meeting.py|
|064|谈判资料|部分|会前显示报价与交付相关原话，可另行对比条款，未给出价格建议。按联系人和订单过滤会前资料见 test_meeting.py。|
|065|会后任务|可用|继承会议信息，记录责任人，回看任务状态，不发送消息，见 test_meeting.py|
|066|行程管理|可用|按城市、日期、负责人和行程代号查看工作行程及导出日历，见 test_travel.py|
|067|出行提醒|部分|手动页内提醒或导出日历。时区及出行日历见 test_calendar_travel.py。系统通知需真机另外核实。|
|068|当地人脉|可用|按城市备注筛选工作联系人，排除暂不联系，无定位。城市匹配及暂停联系过滤见 test_travel.py。|
|069|顺路拜访|部分|同城拜访建议及时间预留，不计算实际路线。同城拜访预填见 test_travel.py。|
|070|出差事务|部分|可选原约定时区对照当地时间，勾选导出工作日历，见 test_calendar_travel.py。按城市和行程代号安排拜访及出行，未接入交通预订|
|071|家庭日期|部分|可按年循环，支持临时核对外部年度全天忙时，未同步家庭日历，见 test_calendar_year.py|
|072|家庭事务|部分|家庭照顾的月度文字线索仅限本人，未自动生成日程。见 test_life_review.py。可按范围筛选及更新。家庭范围查询见 test_search.py。只用虚构事项检查修改后是否留在原范围。|
|073|购物维修|可用|家庭清单、估算与实付、超支提示、到期复查和周期重置。仅手工记录，不下单，见 test_shopping.py|
|074|家庭旅行|部分|可建立家庭出行事项。出行与家庭范围隔离见 test_travel.py。手工验证虚构旅行保存后不会进入工作清单。|
|075|私人隔离|部分|月报默认关闭身体、心情和作息分类，返回月报后收起原句及已核金额。见 test_sheet_month.py。想法列表默认隐藏具体短语和原句，限本机确认后回看，遮屏解除选表。见 test_sheet_ideas.py。本机回顾默认汇总数字，点开后回读选中的原句。关闭或遮屏清空本次选择。见 test_sheet_recap.py。逐月收支不保留原句副本，查看时回读指定行，遮屏清空结果。见 test_sheet_cash.py。逐月查词仅保留本次聚合数字，关闭查表丢弃会话内查询。见 test_sheet_topics.py。本次四表头像仅在页面内临时使用，覆盖取消、换文件、遮屏与异步预览中断。见 test_sheet_identity.py。接入自检只报告分类数量，取消或异常不返回部分结果。见 test_sheet_track.py、test_csv_routes.py。网页仅允许本机文件或回环地址选表，遮屏清空选择。脚本验证见 test_sheet_panel.py，浏览器待验。关联范围仅在本次窗口保留，换表或遮屏清空，源表变化停止核实。见 test_csv_routes.py。四表查询仅读本机固定文件，部分敏感值过滤。见 test_local_tables.py。往来变化仅限本地，逐条点开原话，遮屏清除。见 test_wx_periods.py。月度摘要仅供离线文件和本机启动页使用，遮屏清除选择。摘要与 CSV 明文保存在实验区。见 test_life_review.py。核对微信记录入口不展示原话。跨批过滤全角及不可见字符，见 test_memory_mask.py、test_memory_counts.py。周月报排除朋友、家人及非工作事项。可选自动遮屏，未实现用户权限隔离。工作出行过滤见 test_travel.py，自动遮屏见 test_auto_pause.py。|
|076|经验沉淀|部分|按月追溯复盘与教训的消息位置，未自动判定因果。见 test_life_review.py。资料库支持按范围和关键词检索当前笔记、核实有效期、撤回及历史正文修订，未自动提炼。资料检索和版本核对见 test_library.py。|
|077|决策记录|部分|在相同措辞下并列正反说法、回忆和自述实现，未判定当下决定。见 test_sheet_ideas.py。按月对照决策、改变或放弃线索，未判定两条消息属于同一决定。见 test_life_review.py。可检索决策、查旧版和更新依据，未自动评估结果。决策检索见 test_library.py。|
|078|产品知识库|部分|产品资料按版本和核实状态筛选，过期提示与旧版修订见 test_library.py，支持手选文本、DOCX 和本机 PDF 检索摘录，无自动同步|
|079|常见问答|部分|汇总客户重复问句，按标题关联已有知识笔记，答案需手工核对。重复问句入口见 test_tools.py。另需检查没有匹配笔记时不会生成虚构答案。|
|080|案例|部分|办结或未成交工作可人工提炼案例、修订与检索，不自动判断成败，见 test_cases.py|
|081|异常付款|部分|收款变更、代付及相邻催促或保密要求核对，不验证账户，见 test_payment.py、test_context.py|
|082|诈骗风险|部分|验证信息、远程协助和组合风险提示，简报正文遮挡与核实待办，限定同人同日十分钟邻近短句，见 test_payment.py、test_context.py|
|083|合同一致性|部分|两版逐行差异、唯一模板数值高亮、按行号建核对待办，不能判断法律效力，见 test_clauses.py|
|084|投诉预警|部分|按人和订单整理重复反馈、解决表述与再次反馈，支持关联事项，无实时监控，见 test_service.py|
|085|重复操作|可用|同一份加密简报的同一回执，首次合并补入一项，重复补入零项。重新导出的同选项不算同一文件。见 test_pocket_trial.py。同一范围内重复证据或消息编号对应的收支候选全部暂缓，同月同额需另核。见 test_sheet_cash.py。重复粘贴、提醒与相似事项检查。单聊支持逐行纠错、分钟去重和超长提示，见 test_intake.py。CSV、TSV 多联系人导入去重见 test_table_intake.py，批量纠错及无原文清单见 test_table_issues.py。本批按人核对、跳过已核对、撤销及返回筛选位置见 test_batch_progress.py。独立加密进度跨天恢复及错批校验见 test_batch_archive.py|
|086|作息学习|部分|明确选择后查看作息和运动自述的记录日期，按需对照原句。见 test_sheet_month.py。可用本人方向回查逐月睡眠自述，不能据此判断真实作息或健康。见 test_sheet_topics.py。按月查睡眠和运动等自述及发言天数，不推断实际作息或疾病。见 test_life_review.py。按近 28 天工作工时和可选发言时间推荐提醒时段，区分周末、避开已知冲突。无后台追踪或系统日历接入，见 test_rhythm.py|
|087|称呼习惯|部分|从手改开头或最近两份同人归档草稿建议称呼、语言和语气，手动确认后保存，同名需区分，见 test_style.py|
|088|办事流程|部分|工作流程模板可编辑、检查冲突、批量建事项并防重，同批步骤可整体改期，无自动条件分支，见 test_flows.py、test_shift.py|
|089|纠错记忆|部分|按样本保存与复用愿望组合，支持加密恢复，见 test_memory_saved.py。手动合看不同愿望表达并保留原话，见 test_memory_combine.py。大表无需关键词即可回顾跨年愿望和原话，见 test_memory_discovery.py。按不同日期汇总本人愿望与后续改口线索，见 test_memory_wishes.py。同一表格跨年保留待确认选择并支持逐条取消，见 test_memory_pending.py。按人复核大表原话并记入本页标记，见 test_memory_marks.py。按人按年核对本人原话并标记认可、过往或误判，见 test_memory.py。可单独解除和恢复付款关联，不暂停原提醒，支持存档与加密恢复，未跨样本学习，见 test_corrections.py|
|090|快捷口令|可用|可输入本机月报或月报示例，按月直接打开证据线索。见 test_sheet_month.py。提供本机长期想法、长期想法示例及固定的虚构入口。见 test_sheet_ideas.py。新增本机人物回顾和人物回顾示例固定口令。见 test_sheet_recap.py。新增本机等谁回复、本机承诺复查与等谁回复示例三个固定口令。见 test_sheet_waiting.py。内置操作和自定义别名即时提示，保留原文搜索，连续查询可用受限只读别名，见 test_search.py 和 test_voice_alias.py|
|091|Siri|部分|日常菜单保持 14 项，五个虚构示例仅通过示例入口打开。脚本检查菜单和月报入口，手机待验。见 test_sheet_month.py。网页列出 14 个固定入口，可供快捷指令打开。仅 Chromium 验证，未安装快捷指令，支持手动登记，Siri 唤起待真机测试，见 test_iphone.py|
|092|语音指令|部分|支持固定短句试播及限时试说，模拟检查见 test_readback.py。听写和朗读分开自检，超时后可重试。单次校对、连续只读查询与本机别名、中文时间转提醒草稿。test_voice.py 验证文字与模拟接口，未验真机麦克风 按人优先核对及只播报人数见 test_reply_priority.py。|
|093|手机简报|部分|加入两条虚构安排的随身简报测试，支持从电脑本轮入口直接核对回执，保留原件可重开。见 test_pocket_trial.py。可只为当前已选工作批量附照片和代号，导出前可撤回，见 test_pocket_group_faces.py。首页消息卡片按屏幕宽度排列头像和时间，见 test_brief_layout.py。简报和回执可就地放大附带头像，见 test_pocket_faces.py。误勾可逐次撤销并恢复原联系人及焦点，见 test_pocket_undo.py。逐人核对可跳过已核对分组，合并回执后保留联系人，见 test_pocket_next.py。可单独附代号、显示文字头像并按客户核对待办，见 test_pocket_alias.py。可按联系人或项目当前筛选生成当日加密安排，见 test_pocket_scope.py。支持断网重开后合并回执、筛选未核对项和撤销，见 test_pocket_merge.py、test_reader.py。可手动缓存独立阅读页，断网重开、解密和损坏检查见 test_reader.py，Safari 待验。按事项选择附带头像与代号，回执不含照片，见 test_pocket_faces.py。简报和回执系统分享模拟及原件一致性见 test_pocket_share.py。加密核对回执与原文件匹配见 test_pocket_reply.py。加密只读随身简报、跨日换算和临时核对见 test_pocket.py。今天与明天安排、提醒和线索可从固定入口打开，窄屏测试通过，可单独记录 Safari 操作，待真机|
|094|远程查电脑|部分|快照等待超时恢复与过期结果隔离，见 test_pc_retry.py。电脑可手动刷新，标注变化并更新导出，见 test_pc_refresh.py。Check-PC.cmd 可生成本地磁盘余量等级与默认端口快照，加密后手动移至手机查看，见 test_pc_health.py。无远程实时查询，Windows 和 iPhone 真机未验。|
|095|审批|部分|合并草稿保留问题关联，恢复后核对头像、订单与原问题见 test_review_sources.py。草稿收件人头像及同称呼提醒见 test_recipient.py。本机逐稿确认后复制，改稿失效、退回、归档和加密恢复见 test_reviews.py。未接跨设备审批、身份验证或发送|
|096|自启|部分|Welcome.cmd 提供不加载工作资料的入口，可由本人配置 Windows 登录快捷方式，见 docs/Windows.md 和 test_welcome.py。默认未启用，未验 Windows 登录流程|
|097|异常提醒|部分|双端加密自检拒绝方向错误、过期或旧轮回执，见 test_roundtrip.py。导入异常分类和纠错报告见 test_table_issues.py。手动启动错包和端口占用提示见 test_launch.py，保存与版本冲突提示、备份事项差异核对，加密、存储、测试文件回读自检，双端报告分离自动检查与手动记录，见 test_device.py、test_devices.py|
|098|加密备份|可用|跨设备追加后可重打包并恢复更新后的核对进度，见 test_wechat_progress.py。JSA1 加密恢复，同样本仅补新事项、提醒去重，偏好除外，见 test_merge.py。单文件恢复样本和本批进度、继续核对、再次备份及旧格式兼容见 test_batch_bundle.py。同批选择性合并进度和补入事项时保留进度见 test_batch_merge.py|
|099|日志撤销|部分|撤销测试合并或改动原勾选时，取消本轮测试通过标记。见 test_pocket_trial.py。消息状态可撤销，同页撤销流程改期，团队任务最后一笔交接可跨重开撤销，未覆盖所有事项，见 test_shift.py、test_team_undo.py|
|100|紧急暂停|部分|导出中断后丢弃晚到的测试简报，不提供旧的回执入口。见 test_pocket_trial.py。遮屏清空往来回顾和选择，中断统计不会继续展示。见 test_sheet_track.py、test_csv_routes.py。查表中断时放弃后续读取，遮屏清空结果与选择。脚本验证见 test_sheet_panel.py，浏览器待验。主页与弹窗遮屏，暂停提示、停止语音、撤销当前草稿复制确认、拦截未完成的加密备份下载。可选切后台和空闲遮屏，同标签页刷新时读取会话状态。无法锁定系统或撤回已提交操作，见 test_pause.py、test_auto_pause.py|
|101|私人早报|可用|截至所选日的待核实线索，含当前归档项目的后续变更入口、逐条核实、恢复及本机保存，见 test_archive_brief.py 和 test_archive_read.py|
|102|晚间复盘|可用|按所选日展示往来及处理情况。所选日回顾见 test_deal_brief.py。另需比对同日已处理和待处理消息。|
|103|每周商机|可用|过去七日询价、报价、承诺及风险。周报入口见 test_tools.py，敏感支付过滤见 test_payment.py。需核对统计起止日期。|
|104|每月经营|部分|同页核对月度表和证据表覆盖范围，回看已核收支及交付线索。见 test_sheet_month.py。逐月核对货款、工资、成本与退款，已核经营收支差与利润分开。见 test_sheet_cash.py。可逐月核对回款等文字记录，摘要单列，不推算利润。见 test_sheet_topics.py。本机页面可按月度表已有列检索，财务口径尚待核对。脚本验证见 test_sheet_panel.py，浏览器待验。按导出年月查月度表和同月证据，不推算本月收入。见 test_csv_routes.py。支持查看本机月度表现有列，不推算缺失收入。见 test_local_tables.py。月度回顾对照 20 类关键词、按币种复核工资货款成本退款，缺证不估算净利润。见 test_life_review.py。月初至所选日按币种回算已核收付、到期和逾期余额，逐单选入，非成交收入，见 test_monthly.py|
|105|工作日志|部分|按月分开工作活动、遇阻返工、交付表述和本人承诺，不能据此估算工时。见 test_sheet_month.py。可逐月回查本人提到的工作关键词和相关证据。见 test_sheet_topics.py。可回顾逐月工作表达与发言天数，非考勤。见 test_life_review.py。事项进展、登记和作废工时留痕，不自动记录其他活动。工时与重叠检测见 test_hours.py。事项变更见 test_history.py。|
|106|多步口令|部分|汇总多个栏目并去重，流程口令预览后可建立多项跟进，不执行外部操作，见 test_flows.py|
|107|自主排程|部分|周期生成、冲突检查及空闲时段建议，流程冲突后试算后七天。ICS 检查无跳过时可按原时长预填改期建议，改期保存前复查并确认风险。未同步外部日历，见 test_shift.py、test_reschedule.py、test_calendar_save.py|
|108|低风险自主处理|部分|规则归类及去重，不对外操作。归类建议见 test_classify.py，导入重复过滤见 test_table_gaps.py。|
|109|微信邮件日历|部分|备份与数据目录共用磁盘检查，仅用模拟卷布局测试，见 test_backup_disks.py。Windows 两目录属性核对及重叠提示，未验证真机，见 test_backup_folders.py。多个月份一次复核并按月核算新增、暂缓和跳过数，见 test_table_months.py。选一次表格即可从比对进入月度补录预览，换表清空原预览，见 test_table_reuse.py。按月份预览缺失消息，重选原表校验后继续暂缓名单，见 test_table_gaps.py。脱敏四列表可按月核对本页匹配范围，见 test_table_audit.py。日历导出校验本地夏令时歧义并保留提醒原时刻，见 test_calendar_export.py。最多 200 MB 的脱敏四列表可按日期与代号分段筛选后预览，见 test_table_window.py。分别显示扫描产物分类、用户自报备份状态和本页导入量，见 test_scan_review.py。加密交接可从勾选消息中指定跟进来源，见 test_receipt_follow.py。单条导入可转跟进，重复消息可继续关联事项，见 test_capture_follow.py。单条微信文字可同时给新联系人或空头像档案补图，见 test_capture_photo.py。多条加密片段可跨时区保留秒数，见 test_precise_transfer.py。整批含秒可按秒排序去重并存档，见 test_seconds.py。微信消息头支持中文日期、上下午与英文 AM/PM，见 test_message_clock.py。双代号单聊可点选自己并核对收发方向，见 test_speaker.py。分行消息头与跨行定位见 test_wechat_split.py。页内快速粘贴、消息头核对和多条分流见 test_wechat_quick.py。接收端逐条选择和同分钟核对见 test_wechat_receive.py。按新增范围分组加密交接见 test_wechat_fresh.py。多行单聊文本可预览、定位错误和确认导入，见 test_wechat_blocks.py。联系人代号预填和纯文字拖放已模拟验证，见 test_wechat_drop.py。已导入文字可按人勾选多条加密转入另一浏览器，见 test_wechat_multi.py。手选一条可离线加密转入另一浏览器，见 test_wechat_transfer.py。微信手选单条可直接粘贴，核对代号、方向、时间并去重追加，见 test_wechat_capture.py。手选脱敏 TXT 单聊、CSV 或 TSV 批量对话，见 test_intake_file.py、test_table_intake.py。可导出 ICS 并手动比对选定 ICS 忙时。脱敏邮件片段与同客户同单来信比对，复用在办事项，见 test_mail_review.py。单一本地时段可预填待核实会议，查重并检查已登记时段，见 test_mail_slot.py。未连接邮箱、实时微信或双向同步，见 test_calendar.py|
|110|远程文件|部分|测试回执必须匹配原加密文件，能识别口令错误、损坏和错选旧文件。见 test_pocket_trial.py。离线包可重复复核完整目录及文件内容，见 test_local_delivery.py。离线交付校验及防覆盖，Windows 实机待验，见 test_local_delivery.py。支持手选脱敏 TXT 加密交接、另一端核对和另存，见 test_work_text.py。未接入远程目录或自动传输，未验真机|
|111|全语音连续|部分|播报区分跨日、时段已过及未设结束时间，校验最近结束时间，见 test_brief_slots.py。手机播报稿可按时区偏移检查过期并手动朗读，见 test_brief_file.py。工作简报可手动触发本机朗读，见 test_brief_audio.py。前台连续只读查询，8 句或 60 秒停止，可选结束听写后本机播报日期与数量，模拟事件见 test_sequence.py、test_readback.py，未验真机及全语音操作|
|112|开车免手|部分|浏览器本机连续查询中可授权说「听工作简报」，见 test_readback.py 模拟检查。可手动导出无姓名的播报稿，见 test_phone_brief.py。尚未验证 Siri、锁屏或车载免手，停车后设置测试。|
|113|多AI调度|部分|本地按任务生成分工，手工回执按轮次和角色核对，检查立场冲突并生成决策草稿。支持本轮加密续办。未调用模型或验证来源，见 test_panel.py、test_round.py|
|114|报价单草稿|可用|最多三十行同币种商品小计、有效期及文本下载，不含税运费，见 test_terms.py|
|115|合同草稿|部分|货物买卖讨论稿复用报价并列出缺项，可按报价分批交货并核对各行总量、日期和地点代号，核对验收单位和检查时间后可整组登记，见 test_contract_tasks.py。未做法律审查或签署，见 test_terms.py 和 test_contract_delivery.py|
|116|Excel和PDF|可用|报价 XLSX 静态快照和浏览器打印另存 PDF，已在 Chromium 核对分页，见 test_export.py|
|117|时间分析|可用|按主题比较上月和去年同月，缺月份与无本人可查行单列。见 test_sheet_month.py。按明确表达日期去重，回忆及自述实现不重复计入表达天数。见 test_sheet_ideas.py。点月份回看同一关键词、选定发言方向的证据，分开标记缺月和未知日期。见 test_sheet_topics.py。按月统计本人、其他和方向未知的证据行，未知日期另列。见 test_sheet_track.py、test_csv_routes.py。支持 30、60、90 和 180 天共同窗口，按导出日计算。见 test_wx_periods.py。月度回顾显示 12 个月趋势、缺月和跨年覆盖，按可分析文字量对比比例。见 test_life_review.py。手动工时、计划及分期统计，同人合并重叠，见 test_hours.py|
|118|年度目标|可用|可按月对照本人目标、偏好、否定和回忆，以来源为准。见 test_sheet_month.py。按目标或偏好相同措辞查看跨年重复及反例，点开回读表内原句。见 test_sheet_ideas.py。可从跨年关键词回到同月匹配文字，愿望与后续结果须人工核实。见 test_sheet_topics.py。逐月追踪长期方向、改口线索，保留最多三处来源位置。见 test_life_review.py。时间线可定位原话并返回原会话和页码。按日期区分回忆、改口与自述实现，同日多种说法提示核对。wx1 跨批核对反复提到的愿望与改口线索见 test_memory_wx_wishes.py。按核对年及范围统计关联行动完成数、缺口及到期数，见 test_goals.py|
|119|AI成本预算|部分|按月及币种估算输入输出费用并提示超支，不接入账单或外部扣费控制，见 test_budget.py|
|120|手机面板|部分|可下载不含身份或文件摘要的勾选回传测试结果，仅在内存模拟界面验证，手机实机待核。见 test_pocket_trial.py。简报与回执可停止等待和重试，丢弃晚到结果，见 test_pc_retry.py。加密交接文件和粘贴兼容 Windows 换行，见 test_portable_text.py。双端自检过期重试与版本、方向诊断，见 test_probe_recovery.py。接收页解密后识别测试与回执，原标签页核对，见 test_probe_route.py。接收页区分承诺标记与消息交接，兼容旧标记，见 test_memory_mark_route.py。手动回执可分次补入，冲突须另行核对，见 test_local_resume.py。本地接入手动回执与双端记录汇总分开核对，见 test_local_receipt.py。双端验收可分次补齐同版记录，失败保留原进度，见 test_device_add.py。旧版验收记录可隔离回看，见 test_device_history.py。可合并核对双端自检与加密往返记录，导出缺项摘要，见 test_device_summary.py。简报回执可与本机工作逐项对照，见 test_pocket_compare.py。自检可粘贴加密测试与回执，见 test_probe_copy.py。手动复制密文与拒绝后下载见 test_cipher_copy.py。新增接收页拖入文件和主动粘贴密文，见 test_receive_drop.py。统一接收交接文件与快捷入口见 test_receive.py，实机待验。新增双端往返自检，分离浏览器测试和硬件验收，见 test_roundtrip.py。加密交接提供系统文件分享与下载回退，模拟接口见 test_wechat_share.py，系统选择器待真机验证。追加后保留其他客户核对标记和原事项关联，见 test_wechat_progress.py。同一联系人最多 100 条勾选交接，预览重复并可调整代号，见 test_wechat_multi.py。可加密交接单条消息、换算时间和去重追加，独立浏览器验证见 test_wechat_transfer.py。增加微信单条固定入口和 Windows 同页启动，见 test_launch.py、test_wechat_capture.py。响应式网页和手动设备自检。窄屏单聊粘贴支持中文时间和错误行定位，可手选 TXT 文件和下载示例，见 test_intake.py、test_intake_file.py。未验证 iPhone 或实时同步|
