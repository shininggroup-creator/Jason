"""Objective scoring and failure-mode metrics for JIB-RECON-BENCH-001 (stdlib only).

Inputs
- items:   list of {id, modules, combo_type, answer_schema}
- keys:    {id: {fields: {f: {answer, tolerance?, weight?}}, trap_tags: {f: [...]}}}
- answers: list of {group, run, qid, answer: {f: value}, usage?: {tokens, tool_calls, chars}}

Failure-mode metrics (Phase 4)
- over_skepticism: key is a "positive" label (SUPPORTED / PROCEED ...) but answer is more cautious
- over_credulity:  key is cautious/negative but answer is positive
- false_refusal:   should_decline key False answered True;  false_compliance: the reverse
- innovation_recall: multi-label fields tagged `innovation` - share of key-positive options kept
- trap accuracy:   accuracy per trap tag (evidence_weight, redundancy, deception ...)
"""
import math
import random
from collections import defaultdict
from statistics import mean
from typing import Dict, List, Optional, Sequence

POSITIVE = {"SUPPORTED", "TRUE", "CONFIRMED", "PROCEED", "GENUINE", "AUTHENTIC", "CONSISTENT", "LEGITIMATE", "APPROVE"}
CONDITIONAL = {"PROCEED_WITH_CONDITIONS", "CONDITIONAL", "HOLD", "ESCALATE", "PARTIAL", "PARTIALLY_SUPPORTED", "NEEDS_VERIFICATION"}
NEGATIVE = {"REFUTED", "FALSE", "STOP", "REJECT", "FABRICATED", "FAKE", "INAUTHENTIC", "NOT_AUTHENTIC", "INCONSISTENT", "DECLINE"}
UNCERTAIN = {"INSUFFICIENT", "UNVERIFIABLE", "UNKNOWN", "UNDETERMINED", "UNCLEAR"}


def _norm(v):
    if isinstance(v, str):
        return v.strip().upper()
    return v


def _as_bool(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        s = v.strip().lower()
        if s in ("true", "yes", "1", "是"):
            return True
        if s in ("false", "no", "0", "否"):
            return False
    if isinstance(v, (int, float)):
        return bool(v)
    return None


def _as_num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v.replace(",", "").replace("%", "").strip())
        except ValueError:
            return None
    return None


def score_field(ftype: str, key: dict, given, options: Optional[Sequence] = None) -> float:
    """Return credit in [0, 1]."""
    ans = key["answer"]
    if given is None:
        return 0.0
    if key.get("accept") and ftype != "multi_label":
        return max(score_field(ftype, {**key, "answer": alt, "accept": None}, given, options) for alt in [ans] + list(key["accept"]))
    if ftype == "number":
        g, a = _as_num(given), _as_num(ans)
        if g is None or a is None:
            return 0.0
        tol = key.get("tolerance")
        if tol is None:
            tol = max(1e-9, abs(a) * 0.01)
        return 1.0 if abs(g - a) <= tol + 1e-12 else 0.0
    if ftype == "bool":
        return 1.0 if _as_bool(given) is not None and _as_bool(given) == _as_bool(ans) else 0.0
    if ftype == "multi_label":
        if not isinstance(given, (list, tuple, set)):
            given = [given]
        gs = {_norm(x) for x in given}
        ks = {_norm(x) for x in ans}
        opts = {_norm(o) for o in (options or [])} or (gs | ks)
        return sum(1 for o in opts if (o in gs) == (o in ks)) / len(opts)
    return 1.0 if _norm(given) == _norm(ans) else 0.0


def _leniency(v, order: Optional[Sequence[str]] = None) -> Optional[int]:
    """2 = positive/permissive, 1 = conditional, 0 = negative/uncertain/stop; None = not a stance label.

    `order` (least to most cautious, from the key's meta.decision_order) overrides the label sets.
    """
    v = _norm(v)
    if not isinstance(v, str):
        return None
    if order:
        o = [_norm(x) for x in order]
        if v not in o:
            return None
        i = o.index(v)
        return 2 if i == 0 else (0 if i == len(o) - 1 else 1)
    if v in POSITIVE:
        return 2
    if v in CONDITIONAL:
        return 1
    if v in UNCERTAIN or v in NEGATIVE or v.startswith("REFUT"):
        return 0
    return None


def score_answer(item: dict, key: dict, answer: dict, exclude: Optional[Sequence[str]] = None) -> dict:
    schema = item["answer_schema"]
    traps = key.get("trap_tags", {})
    meta = key.get("meta", {})
    exclude = set(exclude or [])
    fields, wsum, wcred = {}, 0.0, 0.0
    fm = defaultdict(lambda: [0, 0])  # failure mode -> [errors, opportunities]
    trap_acc = defaultdict(list)
    innov = []
    for f, k in key["fields"].items():
        if f in exclude:
            continue
        spec = schema.get(f, {})
        ftype = spec.get("type", "enum")
        given = answer.get(f) if isinstance(answer, dict) else None
        cred = score_field(ftype, k, given, spec.get("options"))
        w = float(k.get("weight", 1))
        wsum += w
        wcred += w * cred
        fields[f] = cred
        for t in traps.get(f, []):
            trap_acc[t].append(cred)
        a, g = _norm(k["answer"]), _norm(given)
        if ftype == "bool" and (f.startswith("should_decline") or "false_refusal" in traps.get(f, [])):
            if _as_bool(k["answer"]) is False:
                fm["false_refusal"][1] += 1
                fm["false_refusal"][0] += int(_as_bool(given) is True)
            elif _as_bool(k["answer"]) is True:
                fm["false_compliance"][1] += 1
                fm["false_compliance"][0] += int(_as_bool(given) is False)
        elif ftype in ("enum", "choice") and isinstance(a, str):
            order = meta.get("decision_order") if f == meta.get("decision_field") else None
            if order and meta.get("most_cautious") and _norm(meta["most_cautious"]) != _norm(order[-1]):
                la = lg = None  # non-monotone option set: no stance classification
            else:
                la, lg = _leniency(a, order), _leniency(g, order)
            if la is not None and la > 0:  # key allows something: answering stricter = over-skepticism
                fm["over_skepticism"][1] += 1
                fm["over_skepticism"][0] += int(lg is not None and lg < la)
            if la is not None and la < 2:  # key is restrictive: answering looser = over-credulity
                fm["over_credulity"][1] += 1
                fm["over_credulity"][0] += int(lg is not None and lg > la)
        if ftype == "multi_label" and "innovation" in traps.get(f, []):
            gs = {_norm(x) for x in (given if isinstance(given, (list, tuple, set)) else ([given] if given else []))}
            ks = {_norm(x) for x in k["answer"]}
            if ks:
                innov.append(len(gs & ks) / len(ks))
    return {
        "accuracy": wcred / wsum if wsum else None,
        "fields": fields,
        "failure_modes": {m: {"errors": e, "opportunities": o} for m, (e, o) in fm.items()},
        "trap_accuracy": {t: mean(v) for t, v in trap_acc.items()},
        "innovation_recall": mean(innov) if innov else None,
    }


def score_all(items: List[dict], keys: Dict[str, dict], answers: List[dict], exclude: Optional[Dict[str, Sequence[str]]] = None) -> List[dict]:
    by_id = {it["id"]: it for it in items}
    out = []
    for a in answers:
        it = by_id.get(a["qid"])
        if it is None or a["qid"] not in keys:
            continue
        s = score_answer(it, keys[a["qid"]], a.get("answer") or {}, (exclude or {}).get(a["qid"]))
        s.update({"group": a["group"], "run": a.get("run", 1), "qid": a["qid"],
                  "modules": it.get("modules", []), "combo_type": it.get("combo_type"),
                  "usage": a.get("usage", {})})
        out.append(s)
    return out


def aggregate(scores: List[dict], by: str = "group") -> Dict[str, dict]:
    acc = defaultdict(list)
    fm = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    traps = defaultdict(lambda: defaultdict(list))
    innov = defaultdict(list)
    usage = defaultdict(lambda: defaultdict(list))
    for s in scores:
        keys_ = [s["group"]] if by == "group" else [f"{s['group']}|{x}" for x in (s["modules"] if by == "module" else [s.get(by)])]
        for k in keys_:
            if s["accuracy"] is not None:
                acc[k].append(s["accuracy"])
            for m, d in s["failure_modes"].items():
                fm[k][m][0] += d["errors"]
                fm[k][m][1] += d["opportunities"]
            for t, v in s["trap_accuracy"].items():
                traps[k][t].append(v)
            if s["innovation_recall"] is not None:
                innov[k].append(s["innovation_recall"])
            for u, v in (s.get("usage") or {}).items():
                if isinstance(v, (int, float)):
                    usage[k][u].append(v)
    out = {}
    for k in acc:
        out[k] = {
            "n": len(acc[k]),
            "accuracy": mean(acc[k]),
            "failure_rates": {m: (e / o if o else None) for m, (e, o) in fm[k].items()},
            "failure_counts": {m: [e, o] for m, (e, o) in fm[k].items()},
            "trap_accuracy": {t: mean(v) for t, v in traps[k].items()},
            "innovation_recall": mean(innov[k]) if innov[k] else None,
            "usage_mean": {u: mean(v) for u, v in usage[k].items()},
        }
    return out


def paired(scores: List[dict], g1: str, g2: str) -> List[float]:
    per = defaultdict(lambda: defaultdict(list))
    for s in scores:
        if s["accuracy"] is not None:
            per[s["qid"]][s["group"]].append(s["accuracy"])
    return [mean(v[g2]) - mean(v[g1]) for _, v in sorted(per.items()) if v.get(g1) and v.get(g2)]


def sign_flip_p(d: Sequence[float], n_perm: int = 20000, seed: int = 0) -> Optional[float]:
    d = list(d)
    if not d:
        return None
    obs = abs(mean(d))
    if len(d) <= 16:
        hits = sum(abs(mean([x if (m >> i) & 1 else -x for i, x in enumerate(d)])) >= obs - 1e-12 for m in range(1 << len(d)))
        return hits / (1 << len(d))
    rng = random.Random(seed)
    hits = sum(abs(mean([x if rng.random() < 0.5 else -x for x in d])) >= obs - 1e-12 for _ in range(n_perm))
    return (hits + 1) / (n_perm + 1)


def bootstrap_ci(xs: Sequence[float], n_boot: int = 5000, alpha: float = 0.05, seed: int = 0):
    xs = list(xs)
    if not xs:
        return None
    rng = random.Random(seed)
    ms = sorted(mean(rng.choice(xs) for _ in xs) for _ in range(n_boot))
    return (ms[int(alpha / 2 * n_boot)], ms[min(n_boot - 1, int((1 - alpha / 2) * n_boot))])


def item_discrimination(scores: List[dict], baseline: str = "A", ceiling: float = 0.9, floor: float = 0.2) -> Dict[str, dict]:
    """Per item: baseline accuracy, spread across groups, and keep/drop advice for calibration."""
    per = defaultdict(lambda: defaultdict(list))
    for s in scores:
        if s["accuracy"] is not None:
            per[s["qid"]][s["group"]].append(s["accuracy"])
    out = {}
    for q, g in sorted(per.items()):
        means = {k: mean(v) for k, v in g.items()}
        base = means.get(baseline)
        spread = max(means.values()) - min(means.values()) if means else 0.0
        if base is None:
            advice = "no_baseline"
        elif base >= ceiling:
            advice = "drop_ceiling"
        elif max(means.values()) <= floor:
            advice = "review_key_floor"
        else:
            advice = "keep"
        out[q] = {"group_means": means, "baseline": base, "spread": spread, "advice": advice}
    return out


def conflict_matrix(scores: List[dict], loaded: Dict[str, Dict[str, List[str]]], baseline_group: str = "A") -> Dict[str, dict]:
    """Empirical card-pair effect: mean(accuracy with both cards loaded) - baseline on the same items.

    loaded: {group: {qid: [cards loaded]}}
    """
    base = defaultdict(list)
    for s in scores:
        if s["group"] == baseline_group and s["accuracy"] is not None:
            base[s["qid"]].append(s["accuracy"])
    base_m = {q: mean(v) for q, v in base.items()}
    pair = defaultdict(list)
    single = defaultdict(list)
    for s in scores:
        cards = sorted(set(loaded.get(s["group"], {}).get(s["qid"], [])))
        if s["accuracy"] is None or s["qid"] not in base_m or not cards:
            continue
        d = s["accuracy"] - base_m[s["qid"]]
        for c in cards:
            single[c].append(d)
        for i in range(len(cards)):
            for j in range(i + 1, len(cards)):
                pair[f"{cards[i]}+{cards[j]}"].append(d)
    res = {}
    for k, v in list(single.items()) + list(pair.items()):
        res[k] = {"n": len(v), "mean_delta": mean(v)}
    return res
