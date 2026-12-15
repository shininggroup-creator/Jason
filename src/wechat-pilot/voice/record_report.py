"""Rebuild a local four-table report from validated counts and fixed choices."""
from check_copy import ROUTES, STAGES, STATES, number, require


_TABLES = ("monthly", "people", "groups", "evidence")
_MONTHS = ("compared equal different lowerMonths lowerRows higherMonths higherRows "
           "onlyEvidence onlyEvidenceRows onlyMonthly onlyMonthlyRows explicitZero invalidMonths "
           "repeatedMonths dayRows invalidCountRows uncomparable undatedEvidence badMonthRows gaps").split()


def _choice(value, allowed):
    require(type(value) is str and value in allowed)
    return next(item for item in allowed if item == value)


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


def _build(raw):
    require(type(raw) is dict and raw["schema"] == "WX-LOCAL-001/1" and raw["version"] == "0.367"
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

    coverage = raw["coverage"]
    c = {key: number(coverage[key]) for key in (
        "privateRows", "groupRows", "unclassified", "privateMatched", "groupMatched", "notLinked",
        "full", "text", "summary", "media", "filteredOrBlank", "missingDateOrSide")}
    if "voiceMarkers" in coverage or "voiceTranscripts" in coverage:
        require(number(coverage["voiceTranscripts"]) <= number(coverage["voiceMarkers"]) <= c["media"])
    private = c["privateRows"] - c["privateMatched"]
    groups = c["groupRows"] - c["groupMatched"]
    unclear = c["unclassified"]
    searchable = c["full"] + c["text"]
    missing = c["missingDateOrSide"]
    require(c["privateRows"] + c["groupRows"] + unclear == evidence
            and min(private, groups) >= 0 and private + groups + unclear == c["notLinked"]
            and searchable + c["summary"] + c["media"] + c["filteredOrBlank"] == evidence
            and missing <= min(searchable, evidence - c["notLinked"]))
    different, other = _months(raw["months"], evidence)
    require((not source["sameProfile"] or c["privateMatched"] > 0)
            and (queries[0] != "已核对" or raw["months"]["compared"] > 0)
            and (queries[4] != "已核对" or c["groupMatched"] > 0))
    action = _choice(raw["next"], ("columns", "links", "search", "directions", "empty",
                                   "months", "rowChecks", "people"))
    other = other or action == "empty"
    generic = field == "通用文本列"
    ok = (passed == 5 and route == "linked" and not generic and c["full"] > 0 and
          not (issues or c["notLinked"] or missing or different or other))
    return dict(state="checked" if ok else "review", exitCode=0 if ok else 3,
                passed=passed, queries=queries, route=route, rows=rows, columnIssues=len(issues),
                unlinkedRows=c["notLinked"], privateUnlinked=private, groupUnlinked=groups,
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
        f"可查正文或文本 {report['searchableRows']} 行，列提示 {report['columnIssues']} 项。",
        f"未关联 {report['unlinkedRows']} 行，其中私聊 {report['privateUnlinked']} 行、群聊 {report['groupUnlinked']} 行、类型不明 {report['unclassified']} 行。",
        f"已关联文字中，缺日期或缺私聊发言方向 {report['missingDateOrSide']} 行。群聊只核日期。",
        f"行数不同的月份 {report['differentMonths']} 个。" + ("另有月份待核。" if report["otherMonthIssues"] else ""),
        f"查询抽查 {report['passed']}/5",
        *[f"  {label}  {state}" for label, state in zip(STAGES, report["queries"])],
        ROUTES[report["route"]],
    ]
    if report["genericSource"]:
        lines.append("来源是通用文本列，可能只是摘录。请对照本机原件确认完整原句。")
    if not report["searchableRows"] or report["columnIssues"] or "缺条件" in report["queries"]:
        step = "先核对四表列名和导出范围，确认有可查正文或文本。"
    elif report["unlinkedRows"]:
        step = "先在简报查看未关联原因，核对会话类型和共同编号，勿用同名代替。"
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
