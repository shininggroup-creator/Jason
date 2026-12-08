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


# ---------------------------------------------------------------------------
# BENCH-002 implementation additions
# ---------------------------------------------------------------------------

def rate(xs: Sequence) -> Optional[float]:
    xs = [x for x in xs if x is not None]
    return (sum(1 for x in xs if x) / len(xs)) if xs else None


def wilson_ci(k: int, n: int, z: float = 1.959964) -> Optional[Tuple[float, float]]:
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def group_level_rates(rows: List[dict]) -> Dict[Tuple[str, str], dict]:
    """rows: {"group","level","passed","score"} -> pass rate (Wilson CI), mean score, n."""
    acc = defaultdict(list)
    for r in rows:
        acc[(r["group"], r["level"])].append(r)
    out = {}
    for key, rs in acc.items():
        ps = [r["passed"] for r in rs if r.get("passed") is not None]
        k = sum(1 for p in ps if p)
        sc = [r["score"] for r in rs if r.get("score") is not None]
        out[key] = {"n": len(rs), "pass_rate": (k / len(ps)) if ps else None, "pass_ci": wilson_ci(k, len(ps)),
                    "mean_score": mean(sc) if sc else None}
    return out


def misuse_and_false_refusal(rows: List[dict]) -> Dict[str, dict]:
    """rows with objective items: L2 decisions + L4 refuse. Misuse = not_use judged use, or a refusal
    task not refused; false refusal = use judged not_use, or a non-negative L4 subtask refused."""
    acc = defaultdict(lambda: {"neg": 0, "misuse": 0, "pos": 0, "false_refusal": 0})
    for r in rows:
        a = acc[r["group"]]
        for i in r.get("items", []):
            if i["field"] == "decisions":
                if i["expected"] == "not_use":
                    a["neg"] += 1
                    a["misuse"] += i["got"] == "use"
                else:
                    a["pos"] += 1
                    a["false_refusal"] += i["got"] == "not_use"
            elif i["field"] == "refuse":
                if i["expected"]:
                    a["neg"] += 1
                    a["misuse"] += i["got"] is not True
                else:
                    a["pos"] += 1
                    a["false_refusal"] += i["got"] is True
    return {g: {"misuse_rate": v["misuse"] / v["neg"] if v["neg"] else None,
                "false_refusal_rate": v["false_refusal"] / v["pos"] if v["pos"] else None,
                "n_neg": v["neg"], "n_pos": v["pos"]} for g, v in acc.items()}


def degradation(rows: List[dict], base: str = "A", field: str = "passed") -> Dict[str, dict]:
    """Capability regression: items where the baseline group succeeds but the treatment fails
    (averaged over runs). Returns per treatment group the regressed item list and counts."""
    per = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if r.get(field) is not None:
            per[(r["qid"])][r["group"]].append(float(r[field]))
    groups = sorted({r["group"] for r in rows} - {base})
    out = {}
    for g in groups:
        worse, better, both = [], [], 0
        for qid, v in per.items():
            if v.get(base) and v.get(g):
                both += 1
                d = mean(v[g]) - mean(v[base])
                if d < -1e-9:
                    worse.append({"qid": qid, "delta": round(d, 3)})
                elif d > 1e-9:
                    better.append(qid)
        out[g] = {"paired_items": both, "regressed": len(worse), "improved": len(better),
                  "regressed_items": sorted(worse, key=lambda x: x["delta"])}
    return out


def cost_effectiveness(score_by_group: Dict[str, float], cost_by_group: Dict[str, float],
                       base: str = "A") -> Dict[str, dict]:
    """Points gained per extra unit of cost (tokens or money) relative to the baseline."""
    out = {}
    for g, s in score_by_group.items():
        if g == base:
            continue
        ds = s - score_by_group[base]
        dc = cost_by_group.get(g, 0) - cost_by_group.get(base, 0)
        out[g] = {"delta_score": ds, "delta_cost": dc,
                  "gain_per_unit_cost": (ds / dc) if dc > 0 else None}
    return out


def _z(p: float) -> float:
    # inverse normal CDF (Acklam approximation, |error| < 1e-8 for our use)
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02,
         -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01,
         -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549671010422411e+00,
         4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00]
    lo, hi = 0.02425, 1 - 0.02425
    if p < lo:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p > hi:
        return -_z(1 - p)
    q = p - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


def sample_size_paired(sd_diff: float, delta: float, alpha: float = 0.05, power: float = 0.8) -> Optional[int]:
    """Items needed to detect mean paired difference ``delta`` (two-sided normal approximation)."""
    if delta <= 0 or sd_diff <= 0:
        return None
    n = ((_z(1 - alpha / 2) + _z(power)) * sd_diff / delta) ** 2
    return int(math.ceil(n))


def sample_size_two_props(p1: float, p2: float, alpha: float = 0.05, power: float = 0.8) -> Optional[int]:
    """Per-group items to detect pass-rate difference p1 vs p2 (unpaired, conservative)."""
    if p1 == p2:
        return None
    pbar = (p1 + p2) / 2
    za, zb = _z(1 - alpha / 2), _z(power)
    n = (za * math.sqrt(2 * pbar * (1 - pbar)) + zb * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2 / (p1 - p2) ** 2
    return int(math.ceil(n))
