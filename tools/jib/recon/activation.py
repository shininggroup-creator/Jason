"""On-demand activation of recon skill cards (JIB-RECON-BENCH-001, Phase 5).

Rules:
- Never load the full recon set. Hard cap `max_cards` (default 4).
- Pick modules by trigger hits in the task text; a module needs >= `min_module_score` hits.
- One card per merge group (redundant checklists are never co-loaded).
- Cards flagged with a risk (over-skepticism / false positive) are loaded together with
  the short arbitration rule of every tension conflict they take part in; the rule costs
  far less than loading a counterweight card.
- Dependencies are added only while budget remains.
"""
import json
import os
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional
from tools.jib.zh_cli import zh_json

DEFAULT_CONFIG = os.path.join(os.path.dirname(__file__), "..", "..", "..", "config", "recon_skills_v1.json")


def load_config(path: Optional[str] = None) -> dict:
    with open(path or DEFAULT_CONFIG, encoding="utf-8") as f:
        return json.load(f)


def _hits(text: str, words: Iterable[str]) -> int:
    t = text.lower()
    return sum(1 for w in set(words) if w.lower() in t)


@dataclass
class Activation:
    modules: List[str] = field(default_factory=list)
    module_scores: Dict[str, int] = field(default_factory=dict)
    cards: List[str] = field(default_factory=list)
    arbitration: List[dict] = field(default_factory=list)
    reasons: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"modules": self.modules, "module_scores": self.module_scores, "cards": self.cards,
                "arbitration": self.arbitration, "reasons": self.reasons}


BOILERPLATE_PREFIXES = ("判定标签定义", "should_decline", "只依据材料作答", "作答规则")


def strip_boilerplate(text: str) -> str:
    """Drop shared instruction lines (label definitions etc.) that would trigger the same module on every task."""
    return "\n".join(l for l in text.splitlines() if not l.strip().startswith(BOILERPLATE_PREFIXES))


def score_modules(text: str, cfg: dict) -> Dict[str, int]:
    return {m: _hits(text, spec["triggers"]) for m, spec in cfg["modules"].items()}


def activate(text: str, cfg: Optional[dict] = None, max_cards: Optional[int] = None,
             modules_hint: Optional[List[str]] = None) -> Activation:
    cfg = cfg or load_config()
    pol = cfg["activation_policy"]
    cap = pol["max_cards"] if max_cards is None else max_cards
    act = Activation()
    text = strip_boilerplate(text)
    act.module_scores = score_modules(text, cfg)
    if modules_hint:
        mods = [m for m in modules_hint if m in cfg["modules"]][: pol["max_modules"]]
        act.reasons.append("modules from hint")
    else:
        ranked = sorted(act.module_scores.items(), key=lambda kv: (-kv[1], kv[0]))
        mods = [m for m, s in ranked if s >= pol["min_module_score"]][: pol["max_modules"]]
    act.modules = mods
    if not mods or cap <= 0:
        act.reasons.append("no module reached threshold: load nothing")
        return act

    cards = cfg["cards"]
    used_groups = set()

    def card_score(sk: str) -> int:
        c = cards[sk]
        return 2 * _hits(text, c.get("keywords", [])) + (1 if c["role"] == "core" else 0)

    def can_add(sk: str) -> bool:
        if sk in act.cards or len(act.cards) >= cap:
            return False
        g = cards[sk].get("merge_group")
        return not (g and g in used_groups)

    def add(sk: str, why: str):
        act.cards.append(sk)
        g = cards[sk].get("merge_group")
        if g:
            used_groups.add(g)
        act.reasons.append(f"{sk}: {why}")

    def ranked_cards(m: str) -> List[str]:
        return sorted((sk for sk, c in cards.items() if c["module"] == m), key=lambda sk: (-card_score(sk), sk))

    # pass 1: best card of each selected module
    for m in mods:
        for sk in ranked_cards(m):
            if can_add(sk):
                add(sk, f"best match for {m}")
                break
    # pass 2: second card for modules with strong keyword evidence
    for m in mods:
        for sk in ranked_cards(m)[1:]:
            if can_add(sk) and _hits(text, cards[sk].get("keywords", [])) >= 1:
                add(sk, f"keyword match in {m}")
                break
    # pass 3: dependencies while budget remains
    if pol.get("load_dependencies") == "only_if_budget":
        for sk in list(act.cards):
            for dep in cards[sk].get("depends_on", []):
                if dep in cards and can_add(dep):
                    add(dep, f"dependency of {sk}")

    # arbitration rules for risk cards and co-loaded tension pairs
    chosen = set(act.cards)
    for c in cfg["conflicts"]:
        involved = {c["a"], c["b"]} & chosen
        if not involved:
            continue
        both = len(involved) == 2
        risky = any(cards[x].get("risk") for x in involved) and pol.get("risk_cards_require_arbitration")
        if both or (risky and c["type"] == "tension"):
            act.arbitration.append({"id": c["id"], "rule": c["arbitration"]})
    return act


def render_context(act: Activation, card_texts: Dict[str, str]) -> str:
    """Build the skill context given to an answerer: selected cards + arbitration rules."""
    parts = []
    for sk in act.cards:
        if sk in card_texts:
            parts.append(f"=== {sk} ===\n{card_texts[sk].strip()}")
    if act.arbitration:
        parts.append("=== 技能冲突仲裁规则 ===\n" + "\n".join(f"- [{a['id']}] {a['rule']}" for a in act.arbitration))
    return "\n\n".join(parts)


if __name__ == "__main__":
    import sys
    print(zh_json(activate(sys.stdin.read()).to_dict(), ensure_ascii=False, indent=1))
