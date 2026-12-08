"""Shared helpers: prompt assembly, JSON extraction, usage normalisation, vendor/tier check, budget."""
import json
import re
from typing import Callable, Optional

from ..groups import approx_tokens

# provider name in tools/ai/ask.py (or "claude") -> model vendor; same vendor as the answerer = same_source
VENDOR = {"chatgpt": "openai", "gemini": "google", "deepseek": "deepseek", "kimi": "moonshot",
          "doubao": "bytedance", "qwen": "alibaba", "glm": "zhipu", "grok": "xai", "minimax": "minimax",
          "perplexity": "perplexity", "claude": "anthropic"}


class AdapterError(RuntimeError):
    pass


class BudgetExceeded(AdapterError):
    pass


def vendor_of(provider: str) -> str:
    if provider not in VENDOR:
        raise AdapterError("未知的模型提供方（unknown_provider）：%s" % provider)
    return VENDOR[provider]


def check_tier(rater_provider: str, answer_provider: str, tier: str) -> str:
    """Tier must be declared explicitly and must match vendors (never default to heterogeneous)."""
    same = vendor_of(rater_provider) == vendor_of(answer_provider)
    if tier not in ("same_source", "heterogeneous", "human", "program"):
        raise AdapterError("tier_missing_or_invalid")
    if tier == "heterogeneous" and same:
        raise AdapterError("tier_mismatch:same_vendor_declared_heterogeneous")
    if tier == "same_source" and not same:
        raise AdapterError("tier_mismatch:different_vendor_declared_same_source")
    return tier


def get_caller(caller: Optional[Callable]) -> Callable:
    if caller is not None:
        return caller
    from tools.ai import ask  # imported lazily: requests + network only when really used
    return ask.ask


_FENCE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.S)


def extract_json(text: str) -> Optional[dict]:
    """First JSON object in the reply (fenced block preferred). None if nothing parses - never guess."""
    if not text:
        return None
    cands = [m.group(1) for m in _FENCE.finditer(text)]
    s, e = text.find("{"), text.rfind("}")
    if s != -1 and e > s:
        cands.append(text[s:e + 1])
    for c in cands:
        try:
            v = json.loads(c)
            if isinstance(v, dict):
                return v
        except ValueError:
            continue
    return None


def normalize_usage(usage: Optional[dict], prompt_text: str, reply_text: str) -> dict:
    u = usage or {}
    inp = u.get("prompt_tokens", u.get("input_tokens"))
    out = u.get("completion_tokens", u.get("output_tokens"))
    if isinstance(inp, int) and isinstance(out, int):
        return {"input_tokens": inp, "output_tokens": out}
    # e.g. Gemini via ask.py only reports total_tokens: split by local estimate, mark as estimated
    pi, po = approx_tokens(prompt_text), approx_tokens(reply_text)
    tot = u.get("total_tokens")
    if isinstance(tot, int) and tot > 0 and pi + po > 0:
        pi = round(tot * pi / (pi + po))
        po = tot - pi
    return {"input_tokens": int(pi), "output_tokens": int(po), "usage_estimated": True}


class Budget:
    """USD guard for calls the engine does not meter itself (raters, adjudicator)."""

    def __init__(self, cap_usd: float = 0.0, price_in_per_1k: float = 0.0, price_out_per_1k: float = 0.0):
        self.cap, self.pin, self.pout, self.spent, self.calls = cap_usd, price_in_per_1k, price_out_per_1k, 0.0, 0

    def cost(self, inp: int, out: int) -> float:
        return (inp * self.pin + out * self.pout) / 1000

    def reserve(self, prompt_text: str, max_out: int):
        est = self.cost(approx_tokens(prompt_text), max_out)
        if self.spent + est > self.cap + 1e-12:
            raise BudgetExceeded("budget_exceeded: spent=%.4f est=%.4f cap=%.4f" % (self.spent, est, self.cap))

    def charge(self, usage: dict):
        self.spent += self.cost(usage.get("input_tokens", 0), usage.get("output_tokens", 0))
        self.calls += 1


def call(caller: Callable, provider: str, model: str, prompt: str, system: str, max_tokens: int) -> dict:
    r = caller(provider, prompt, model=model, max_tokens=max_tokens, system=system)
    if not r or not r.get("ok"):
        raise AdapterError("模型调用失败（provider_call_failed）：%s" % (r or {}).get("error", "no_response")[:200])
    return r
