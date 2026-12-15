"""Rebuild a local four-table report from validated counts and fixed choices."""
from check_copy import ROUTES, STAGES, STATES, number, require


_TABLES = ("monthly", "people", "groups", "evidence")
_COVERAGE = ("privateRows", "groupRows", "privateMatched", "groupMatched", "unclassified",
             "full", "text", "summary", "media", "filteredOrBlank")
_VOICE = ("voiceMarkers", "voiceTranscripts")
_MONTHS = ("compared equal different lowerMonths lowerRows higherMonths higherRows "
           "onlyEvidence onlyEvidenceRows onlyMonthly onlyMonthlyRows explicitZero invalidMonths "
           "repeatedMonths dayRows invalidCountRows uncomparable undatedEvidence badMonthRows gaps").split()


# Fixed labels and actions for Secretary.html's csvLinkIssues categories.
_LINKS = {
    "unknown": ("unclear", "会话类型不明或冲突", "核对会话类型和群聊标记，不能从称呼推断私聊。"),
    "personHeaders": ("private", "人物表与证据表的编号列未对齐", "核对人物表和证据表的会话编号列、人物编号列。"),
    "badEntry": ("private", "私聊编号缺失或无效", "检查私聊编号是否为空、使用占位符或两端有空格。"),
    "missing": ("private", "私聊没有对应档案", "核对人物表和证据表的批次、导出范围和编号组合。"),
    "conflict": ("private", "私聊会话相同，其他编号缺失或不一致", "核对人物编号和证据编号，不能仅凭会话编号认定同一人。"),
    "repeated": ("private", "私聊对应多份档案", "检查人物表中的重复编号，勿按姓名合并。"),
    "groupHeaders": ("groups", "群分类与证据表的编号列未对齐", "检查群分类表和证据表是否各有唯一对应的编号列。"),
    "groupBad": ("groups", "群编号缺失或无效", "检查证据表中的群编号和空值。"),
    "groupMissing": ("groups", "群聊找不到分类", "核对群分类表是否包含本批群聊。"),
    "groupAmbiguous": ("groups", "群编号对应多份分类", "检查群分类表中的重复编号，勿按群名合并。"),
    "groupConflict": ("groups", "群编号相同，其他共同编号缺失或不一致", "核对群分类表和证据表共用的人物编号或证据编号。"),
}


def _choice(value, allowed):
    require(type(value) is str and value in allowed)
    return next(item for item in allowed if item == value)


def _link_issues(items, private, groups, unclear):
    require(type(items) is list and len(items) <= len(_LINKS))
    remaining = dict(private=private, groups=groups, unclear=unclear)
    counts = {}
    previous = 2**53 - 1
    for item in items:
        require(type(item) is dict and item.keys() == {"code", "count"})
        code = _choice(item["code"], _LINKS)
        count = number(item["count"])
        require(code not in counts and 0 < count <= previous)
        counts[code] = count
        remaining[_LINKS[code][0]] -= count
        previous = count
    require(not any(remaining.values()))
    return [dict(code=code, count=count) for code, count in counts.items()]


def _months(raw, evidence):
    m = {key: number(raw[key]) for key in _MONTHS}
    require(m["equal"] + m["different"] == m["compared"]
            and m["lowerMonths"] + m["higherMonths"] == m["different"]
            and m["undatedEvidence"] + m["onlyEvidenceRows"] + m["compared"] <= evidence
            and m["repeatedMonths"] <= m["invalidMonths"])
    for count, rows in (("lowerMonths", "lowerRows"), ("higherMonths", "higherRows"),
                        ("onlyEvidence", "onlyEvidenceRows"), ("onlyMonthly", "onlyMonthlyRows")):
        require(m[count] <= m[rows] and bool(m[count]) == bool(m[rows]))
    require(raw["oppositeDifferences"] is bool(m["lowerRows"] and m["higherRows"]))
    other = any(m[key] for key in ("onlyMonthly", "onlyEvidence", "invalidMonths", "uncomparable",
                                    "undatedEvidence", "badMonthRows", "gaps", "dayRows", "invalidCountRows"))
    return m["different"], other


def _coverage(raw, evidence, unlinked, missing):
    """Rebuild known counts only. Absent voice columns have no numeric denominator."""
    require(type(raw) is dict)
    c = {key: number(raw[key]) for key in _COVERAGE}
    if any(key in raw for key in _VOICE):
        c.update({key: number(raw[key]) for key in _VOICE})
        require(c["voiceTranscripts"] <= c["voiceMarkers"] <= c["media"])
    searchable = c["full"] + c["text"]
    matched = c["privateMatched"] + c["groupMatched"]
    require(c["privateRows"] + c["groupRows"] + c["unclassified"] == evidence
            and c["privateMatched"] <= c["privateRows"] and c["groupMatched"] <= c["groupRows"]
            and matched + unlinked == evidence
            and searchable + c["summary"] + c["media"] + c["filteredOrBlank"] == evidence
            and missing <= min(searchable, matched))
    return c


def _build(raw):
    require(type(raw) is dict and raw["schema"] == "WX-LOCAL-001/1" and raw["version"] == "0.374"
            and raw["channel"] == "命令行" and raw["phase"] == "checked")
    for field in ("windowsInterface", "iphoneRoundTrip", "completeness"):
        require(raw[field] == "未验证")
    rows = {key: number(raw["rows"][key]) for key in _TABLES}
    require(all(rows.values()))
    evidence = rows["evidence"]
    issues = raw["diagnostics"]
    require(type(issues) is list)
    for item in issues:
        require(type(item) is dict and item["table"] in ("月度", "人物", "群分类", "证据")
                and item["code"] in ("missing", "ambiguous", "summaryOnly", "incompatible", "identity",
                                     "idGap", "evidenceOnly", "groupKey", "typeUnknown")
                and all(type(item[k]) is str for k in ("field", "why", "tip")))
    steps = raw["queries"]
    require(type(steps) is list and len(steps) == len(STAGES))
    queries = []
    for result, name in zip(steps, STAGES):
        require(type(result) is dict and result["name"] == name)
        queries.append(_choice(result["state"], STATES))
    passed = number(raw["passed"])
    require(passed == queries.count("已核对"))
    if "exitCode" in raw:
        require(number(raw["exitCode"]) == (0 if passed == 5 else 3))

    source = raw["source"]
    route = _choice(source["route"], ROUTES)
    field = _choice(source["field"], ("正文列", "通用文本列", "未回读"))
    followups = number(source["followups"])
    require(source["sameProfile"] is (route in ("linked", "manual"))
            and source["manual"] is (route == "manual")
            and (queries[3] == "已核对") == (route != "none") == (field != "未回读")
            and followups < evidence and (not followups or source["sameProfile"]))

    unlinked = number(raw["coverage"]["notLinked"])
    missing = number(raw["coverage"]["missingDateOrSide"])
    c = _coverage(raw["coverage"], evidence, unlinked, missing)
    private = c["privateRows"] - c["privateMatched"]
    groups = c["groupRows"] - c["groupMatched"]
    unclear = c["unclassified"]
    searchable = c["full"] + c["text"]
    links = _link_issues(raw["linkIssues"], private, groups, unclear)
    different, other = _months(raw["months"], evidence)
    require((not source["sameProfile"] or c["privateMatched"] > 0)
            and (queries[0] != "已核对" or raw["months"]["compared"] > 0)
            and (queries[4] != "已核对" or c["groupMatched"] > 0))
    action = _choice(raw["next"], ("columns", "links", "search", "directions", "empty",
                                   "months", "rowChecks", "people"))
    other = other or action == "empty"
    generic = field == "通用文本列"
    ok = (passed == 5 and route == "linked" and not generic and c["full"] > 0 and
          not (issues or unlinked or missing or different or other))
    return dict(state="checked" if ok else "review", exitCode=0 if ok else 3,
                passed=passed, queries=queries, route=route, rows=rows, columnIssues=len(issues),
                coverage=c, unlinkedRows=unlinked, linkIssues=links, privateUnlinked=private, groupUnlinked=groups,
                unclassified=unclear, missingDateOrSide=missing, differentMonths=different,
                otherMonthIssues=other, searchableRows=searchable, genericSource=generic)


def build(receipt):
    """Discard all free text, including native errors, even for malformed input."""
    try:
        return _build(receipt)
    except (ValueError, KeyError, TypeError, IndexError):
        raise ValueError("invalid receipt") from None


def summarize(report):
    # Keep the rendering boundary safe if a report was edited after build().
    try:
        _choice(report["state"], ("checked", "review"))
        _choice(report["route"], ROUTES)
        rows = report["rows"]
        for key in _TABLES:
            number(rows[key])
        for key in ("passed", "columnIssues", "unlinkedRows", "privateUnlinked", "groupUnlinked",
                    "unclassified", "missingDateOrSide", "differentMonths", "searchableRows"):
            number(report[key])
        c = _coverage(report["coverage"], rows["evidence"], report["unlinkedRows"],
                      report["missingDateOrSide"])
        require(c["privateRows"] - c["privateMatched"] == report["privateUnlinked"]
                and c["groupRows"] - c["groupMatched"] == report["groupUnlinked"]
                and c["unclassified"] == report["unclassified"]
                and c["full"] + c["text"] == report["searchableRows"])
        links = _link_issues(report["linkIssues"], report["privateUnlinked"],
                             report["groupUnlinked"], report["unclassified"])
        require(sum(item["count"] for item in links) == report["unlinkedRows"] <= rows["evidence"]
                and (not links or report["state"] == "review"))
        require(type(report["otherMonthIssues"]) is bool)
        require(type(report["genericSource"]) is bool)
        states = report["queries"]
        require(type(states) is list and len(states) == len(STAGES))
        for state in states:
            _choice(state, STATES)
        require(states.count("已核对") == report["passed"])
    except (ValueError, KeyError, TypeError, IndexError):
        raise ValueError("invalid report") from None
    lines = [
        "本机四表盘点 · " + ("抽查通过" if report["state"] == "checked" else "待核对"),
        f"月度 {rows['monthly']} 行，人物 {rows['people']} 行，群分类 {rows['groups']} 行，证据 {rows['evidence']} 行。",
        f"私聊 {c['privateRows']} 行，已关联档案 {c['privateMatched']} 行。群聊 {c['groupRows']} 行，已关联分类 {c['groupMatched']} 行。",
        f"正文 {c['full']} 行，通用文本 {c['text']} 行，摘要 {c['summary']} 行。",
        f"媒体占位 {c['media']} 行（含语音占位），过滤或空白 {c['filteredOrBlank']} 行。",
        (f"语音占位 {c['voiceMarkers']} 行，其中可查转写 {c['voiceTranscripts']} 行。合并行数不能证明转写准确，请对照原录音。"
         if "voiceMarkers" in c else "未识别到可用的语音转写列，未单独统计语音占位和可查转写行数。"),
        f"可查正文或文本 {report['searchableRows']} 行，列提示 {report['columnIssues']} 项。",
        f"未关联 {report['unlinkedRows']} 行，其中私聊 {report['privateUnlinked']} 行、群聊 {report['groupUnlinked']} 行、类型不明 {report['unclassified']} 行。",
        *[f"  {_LINKS[item['code']][1]} {item['count']} 行" for item in links],
        f"已关联文字中，缺日期或缺私聊发言方向 {report['missingDateOrSide']} 行。群聊只核日期。",
        f"行数不同的月份 {report['differentMonths']} 个。" + ("另有月份待核。" if report["otherMonthIssues"] else ""),
        f"查询抽查 {report['passed']}/5",
        *[f"  {label}  {state}" for label, state in zip(STAGES, report["queries"])],
        ROUTES[report["route"]],
    ]
    if report["genericSource"]:
        lines.append("来源是通用文本列，可能只是摘录。请对照本机原件确认完整原句。")
    if links:
        _, title, action = _LINKS[links[0]["code"]]
        step = f"优先处理「{title}」，涉及 {links[0]['count']} 行。{action}"
    elif not report["searchableRows"] or report["columnIssues"] or "缺条件" in report["queries"]:
        step = "先核对四表列名和导出范围，确认有可查正文或文本。"
    elif report["missingDateOrSide"]:
        step = "先对照原件核对日期和发言方向。"
    elif report["differentMonths"] or report["otherMonthIssues"]:
        step = "先按月核对两表范围和计数口径。差额不能直接当作缺失消息数。"
    elif report["genericSource"]:
        step = "先核对证据表是否已导出正文列。"
    elif report["route"] != "linked" or report["passed"] != 5:
        step = "先在本机检查未通过的查询和跟进来源，核实是否有可用样本。"
    else:
        step = "在本机抽查联系人和原句，再验证重启后能否恢复。"
    lines.extend(("下一步 · " + step, "仅核对本批样本。记录完整性、Windows 重启和 iPhone 真机往返均未验证。"))
    return "\n".join(lines)
