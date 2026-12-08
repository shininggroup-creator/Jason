"""Context builders for the five groups. Every build returns what the answerer will see plus a
log of exactly what was retrieved/injected and its size, so runs are auditable.

A baseline | B knowledge (retriever) | C skill | D knowledge + skill | E equal-length general reference
E is length-matched to the C context of the same question (± tolerance) and must pass the same
contamination check as every other context.
"""
from typing import Callable, Dict, List, Optional

GROUPS = {"A": (), "B": ("knowledge",), "C": ("skill",), "D": ("knowledge", "skill"), "E": ("reference",)}


def approx_tokens(text: str) -> int:
    """Conservative token estimate: CJK char = 1 token, other text ~4 chars/token."""
    cjk = sum(1 for ch in text if "一" <= ch <= "鿿")
    return cjk + (len(text) - cjk + 3) // 4


def _clip(text: str, max_tokens: int) -> str:
    if approx_tokens(text) <= max_tokens:
        return text
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if approx_tokens(text[:mid]) <= max_tokens:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo]


class ContextBuilder:
    """retriever(query, limit) -> [{"id", "title", "content"}]  (scoped KB search, e.g. core gateway)
    skills: {card_id: text}; references(card_id) -> [{"id", "title", "content"}] general material."""

    def __init__(self, retriever: Optional[Callable] = None, skills: Optional[Dict[str, str]] = None,
                 references: Optional[Callable] = None, retrieval_limit: int = 5,
                 max_context_tokens: int = 6000, reference_tolerance: float = 0.15):
        self.retriever = retriever
        self.skills = skills or {}
        self.references = references
        self.limit = retrieval_limit
        self.max_ctx = max_context_tokens
        self.tol = reference_tolerance

    def _skill_text(self, card: str) -> str:
        if card not in self.skills:
            raise KeyError("缺少技能卡（skill_missing）：%s" % card)
        return _clip(self.skills[card], self.max_ctx)

    def build(self, group: str, question: dict) -> dict:
        if group not in GROUPS:
            raise ValueError("未知分组 %s" % group)
        parts, log = [], []
        card = question.get("card")
        for kind in GROUPS[group]:
            if kind == "knowledge":
                if self.retriever is None:
                    raise RuntimeError("no_retriever")
                hits = self.retriever(question["prompt"], self.limit) or []
                budget = self.max_ctx
                for h in hits:
                    t = _clip(str(h.get("content") or ""), budget)
                    if not t:
                        break
                    budget -= approx_tokens(t)
                    parts.append(t)
                    log.append({"kind": "knowledge", "id": h.get("id"), "title": h.get("title"),
                                "tokens": approx_tokens(t)})
            elif kind == "skill":
                t = self._skill_text(card)
                parts.append(t)
                log.append({"kind": "skill", "id": card, "tokens": approx_tokens(t)})
            elif kind == "reference":
                if self.references is None:
                    raise RuntimeError("no_references")
                target = approx_tokens(self._skill_text(card))
                got, buf = 0, []
                for r in self.references(card) or []:
                    if got >= target:
                        break
                    t = _clip(str(r.get("content") or ""), target - got)
                    if not t:
                        continue
                    buf.append(t)
                    got += approx_tokens(t)
                    log.append({"kind": "reference", "id": r.get("id"), "title": r.get("title"),
                                "tokens": approx_tokens(t)})
                if target and abs(got - target) > self.tol * target:
                    raise RuntimeError("参考材料长度不匹配（reference_length_mismatch）：%d/%d" % (got, target))
                parts += buf
        ctx_tokens = sum(x["tokens"] for x in log)
        return {"group": group, "context": parts, "log": log, "context_tokens": ctx_tokens}
