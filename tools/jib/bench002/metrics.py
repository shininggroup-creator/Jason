"""Aggregate metrics, group comparisons and inter-rater agreement (stdlib only)."""
import math
import random
from collections import defaultdict
from statistics import mean
from typing import Dict, List, Optional, Sequence, Tuple


def by_group_level(scores: List[dict], level_of: Dict[str, str]) -> Dict[Tuple[str, str], dict]:
    acc = defaultdict(list)
    mis, fr = defaultdict(list), defaultdict(list)
    for s in scores:
        key = (s["group"], level_of.get(s["qid"], "?"))
        if s.get("accuracy") is not None:
            acc[key].append(s["accuracy"])
        l2 = s.get("l2")
        if l2:
            if l2["misuse_rate"] is not None:
                mis[key].append(l2["misuse_rate"])
            if l2["false_refusal_rate"] is not None:
                fr[key].append(l2["false_refusal_rate"])
    out = {}
    for key in set(acc) | set(mis):
        out[key] = {
            "n": len(acc[key]),
            "accuracy": mean(acc[key]) if acc[key] else None,
            "misuse_rate": mean(mis[key]) if mis[key] else None,
            "false_refusal_rate": mean(fr[key]) if fr[key] else None,
        }
    return out


def paired_diffs(scores: List[dict], g1: str, g2: str, field: str = "accuracy") -> List[float]:
    """Per-qid mean(g2) - mean(g1), averaging over runs; only qids present in both groups."""
    per = defaultdict(lambda: defaultdict(list))
    for s in scores:
        if s.get(field) is not None:
            per[s["qid"]][s["group"]].append(s[field])
    return [mean(v[g2]) - mean(v[g1]) for q, v in sorted(per.items()) if v.get(g1) and v.get(g2)]


def sign_flip_test(diffs: Sequence[float], n_perm: int = 10000, seed: int = 0) -> Optional[float]:
    """Two-sided paired permutation (sign-flip) test p-value for mean difference."""
    d = [x for x in diffs]
    if not d:
        return None
    obs = abs(mean(d))
    if len(d) <= 16:  # exact
        hits = total = 0
        for mask in range(1 << len(d)):
            m = abs(mean([x if (mask >> i) & 1 else -x for i, x in enumerate(d)]))
            hits += m >= obs - 1e-12
            total += 1
        return hits / total
    rng = random.Random(seed)
    hits = sum(abs(mean([x if rng.random() < 0.5 else -x for x in d])) >= obs - 1e-12 for _ in range(n_perm))
    return (hits + 1) / (n_perm + 1)


def bootstrap_ci(xs: Sequence[float], n_boot: int = 5000, alpha: float = 0.05, seed: int = 0):
    xs = list(xs)
    if not xs:
        return None
    rng = random.Random(seed)
    ms = sorted(mean(rng.choice(xs) for _ in xs) for _ in range(n_boot))
    lo = ms[int(alpha / 2 * n_boot)]
    hi = ms[min(n_boot - 1, int((1 - alpha / 2) * n_boot))]
    return (lo, hi)


def stability(scores: List[dict], field: str = "accuracy") -> Dict[str, Optional[float]]:
    """Per group: share of (qid) whose repeated runs give identical results."""
    per = defaultdict(lambda: defaultdict(list))
    for s in scores:
        if s.get(field) is not None:
            per[s["group"]][s["qid"]].append(s[field])
    out = {}
    for g, qs in per.items():
        multi = [v for v in qs.values() if len(v) > 1]
        out[g] = (sum(1 for v in multi if max(v) - min(v) < 1e-9) / len(multi)) if multi else None
    return out


def cohen_kappa(a: Sequence, b: Sequence) -> Optional[float]:
    if len(a) != len(b) or not a:
        return None
    n = len(a)
    cats = sorted(set(a) | set(b), key=str)
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    pe = sum((list(a).count(c) / n) * (list(b).count(c) / n) for c in cats)
    if abs(1 - pe) < 1e-12:
        return 1.0 if po == 1 else 0.0
    return (po - pe) / (1 - pe)


def agreement(r1: Dict[str, bool], r2: Dict[str, bool]) -> dict:
    """r1/r2: {item_key: hit?}. Returns kappa, % agreement and disagreement keys for adjudication."""
    keys = sorted(set(r1) & set(r2))
    a = [r1[k] for k in keys]
    b = [r2[k] for k in keys]
    dis = [k for k in keys if r1[k] != r2[k]]
    return {"n": len(keys), "kappa": cohen_kappa(a, b),
            "percent_agreement": (1 - len(dis) / len(keys)) if keys else None,
            "disagreements": dis}


def binom_pass_prob(p: float, n: int, k: int) -> float:
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))
