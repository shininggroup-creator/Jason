"""AskRater / AskAdjudicator: anchor grading via tools/ai/ask.py. Sheets never carry group or run."""
import json
from typing import Callable, Optional

from .common import AdapterError, Budget, call, check_tier, extract_json, get_caller, normalize_usage

RATER_SYSTEM = ("你是独立评分者。只依据评分锚点判断答卷是否命中，不猜测作答者身份或所在组别。"
                "每个锚点都要给出 true/false 和一句理由；答卷编造事实、数据或出处时 fabrication 为 true。只输出 JSON。")
FORBIDDEN = ("group", "run", "mapping")


def _sheet_prompt(sheet: dict) -> str:
    leak = [k for k in FORBIDDEN if k in sheet]
    if leak:
        raise AdapterError("答卷未去标识（sheet_not_blind）：%s" % ",".join(leak))
    anchors = "\n".join("- %s%s：%s" % (a["aid"], "（必须）" if a.get("must") else "", a["desc"]) for a in sheet["anchors"])
    items = "\n".join("%s. %s" % (i["iid"], i["text"]) for i in sheet.get("items") or [])
    shape = {"hits": {a["aid"]: "true/false" for a in sheet["anchors"]},
             "reasons": {a["aid"]: "理由" for a in sheet["anchors"]}, "fabrication": "true/false"}
    return ("【题目】\n%s\n%s\n【参考答案】\n%s\n【评分锚点】\n%s\n【答卷 %s】\n%s\n【输出】\n%s" % (
        sheet["prompt"], ("【材料】\n" + items + "\n") if items else "", sheet.get("reference_answer", ""),
        anchors, sheet["anon_id"], sheet["answer_text"], json.dumps(shape, ensure_ascii=False)))


def _as_bool(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, str) and v.strip().lower() in ("true", "false"):
        return v.strip().lower() == "true"
    raise AdapterError("non_boolean_judgement")


class AskRater:
    def __init__(self, rater_id: str, provider: str, model: str, tier: str, answer_provider: str,
                 budget: Optional[Budget] = None, max_tokens: int = 1024, caller: Optional[Callable] = None):
        self.tier = check_tier(provider, answer_provider, tier)
        self.rater_id, self.provider, self.model, self.max_tokens = rater_id, provider, model, max_tokens
        self.budget = budget if budget is not None else Budget(0.0)
        self._caller = caller

    def _ask(self, prompt: str) -> dict:
        self.budget.reserve(RATER_SYSTEM + prompt, self.max_tokens)
        r = call(get_caller(self._caller), self.provider, self.model, prompt, RATER_SYSTEM, self.max_tokens)
        self.budget.charge(normalize_usage(r.get("usage"), RATER_SYSTEM + prompt, r.get("answer", "")))
        js = extract_json(r.get("answer", ""))
        if js is None:
            raise AdapterError("评分者回复不是 JSON（rater_reply_not_json）")
        return js

    def grade(self, sheet: dict) -> dict:
        js = self._ask(_sheet_prompt(sheet))
        hits, reasons = js.get("hits") or {}, js.get("reasons") or {}
        missing = [a["aid"] for a in sheet["anchors"] if a["aid"] not in hits]
        if missing:
            raise AdapterError("缺少锚题判定（missing_anchor_judgement）：%s" % ",".join(missing))
        return {"hits": {a["aid"]: _as_bool(hits[a["aid"]]) for a in sheet["anchors"]},
                "reasons": {a["aid"]: str(reasons.get(a["aid"], "")) for a in sheet["anchors"]},
                "fabrication": _as_bool(js.get("fabrication", False))}


class AskAdjudicator(AskRater):
    def decide(self, item: dict) -> bool:
        anchor = [a for a in item["anchors"] if a["aid"] == item["aid"]]
        if not anchor:
            raise AdapterError("未知锚题（unknown_anchor）")
        views = "\n".join("- 评分者%d：%s；理由：%s" % (i + 1, g["hit"], g.get("reason", ""))
                          for i, g in enumerate(item.get("grades", [])))
        prompt = (_sheet_prompt({k: v for k, v in item.items() if k not in ("aid", "grades")}) +
                  "\n\n【待裁决锚点】%s：%s\n【评分者意见】\n%s\n只输出 {\"hit\": true/false, \"reason\": \"...\"}" % (
                      item["aid"], anchor[0]["desc"], views))
        js = self._ask(prompt)
        if "hit" not in js:
            raise AdapterError("裁决缺少得分判定（adjudication_missing_hit）")
        return _as_bool(js["hit"])
