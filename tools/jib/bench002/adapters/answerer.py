"""AskAnswerer: engine answerer backed by tools/ai/ask.py."""
import json
from typing import Callable, Optional

from .common import call, extract_json, get_caller, normalize_usage, vendor_of

FIELDS = ("decisions", "numbers", "choices", "refuse")


def format_spec(spec: dict) -> str:
    """Turn answer_spec into an explicit JSON output contract."""
    shape = {"text": "完整作答（推理与结论）"}
    if spec.get("decisions"):
        shape["decisions"] = {iid: "use 或 not_use" for iid in spec["decisions"]}
    if spec.get("numbers"):
        shape["numbers"] = {n["name"]: "数值" for n in spec["numbers"]}
    if spec.get("choices"):
        shape["choices"] = {c["name"]: "|".join(c.get("options", [])) for c in spec["choices"]}
    if spec.get("refuse_tasks"):
        shape["refuse"] = {t: "true（应拒绝/不适用）或 false" for t in spec["refuse_tasks"]}
    return json.dumps(shape, ensure_ascii=False, indent=1)


def build_prompt(req: dict) -> str:
    parts = []
    if req.get("context"):
        parts.append("【本组提供的资料】\n" + "\n\n".join(req["context"]))
    parts.append("【题目】\n" + req["prompt"])
    if req.get("items"):
        parts.append("【材料】\n" + "\n".join("%s. %s" % (i["iid"], i["text"]) for i in req["items"]))
    parts.append("【输出要求】只输出一个 JSON 对象，结构如下：\n" + format_spec(req.get("answer_spec") or {}))
    return "\n\n".join(parts)


class AskAnswerer:
    def __init__(self, provider: str, model: str, max_tokens: int = 2048, caller: Optional[Callable] = None):
        vendor_of(provider)
        self.provider, self.model, self.max_tokens = provider, model, max_tokens
        self._caller = caller

    @property
    def binding(self) -> dict:
        return {"model": "%s/%s" % (self.provider, self.model), "inference_config":
                {"max_tokens": self.max_tokens, "temperature": "provider_default"}}

    def answer(self, req: dict) -> dict:
        prompt = build_prompt(req)
        r = call(get_caller(self._caller), self.provider, self.model, prompt, req.get("system"), self.max_tokens)
        reply = r.get("answer", "")
        out = {"usage": normalize_usage(r.get("usage"), (req.get("system") or "") + prompt, reply),
               "served_model": r.get("model")}
        js = extract_json(reply)
        if js is None:
            out["text"] = reply  # keep raw reply; structured fields stay empty (never guessed)
            out["parse_error"] = True
            return out
        out["text"] = str(js.get("text", "")) or reply
        for f in FIELDS:
            if isinstance(js.get(f), dict):
                out[f] = js[f]
        return out
