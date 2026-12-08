"""Independent recomputation of binomial pass probabilities (L2 threshold review).

Method 1: exact rational enumeration over all outcomes via Fraction (no float pmf, no metrics.py).
Method 2: seeded Monte Carlo simulation.
Compared against metrics.binom_pass_prob and the table in standard-review.md.
"""
import itertools
import json
import random
import sys
from fractions import Fraction

from tools.jib.bench002 import metrics
from tools.jib.zh_cli import zh_json

REVIEW = {(10, 8): {0.5: 0.055, 0.7: 0.383, 0.8: 0.678, 0.9: 0.930},
          (20, 16): {0.5: 0.006, 0.7: 0.238, 0.8: 0.630, 0.9: 0.957}}


def exact_enum(p, n, k):
    """Sum probability of every sequence in {0,1}^n with >=k successes (2^n terms, exact)."""
    pf = Fraction(p).limit_denominator(1000)
    tot = Fraction(0)
    for seq in itertools.product((0, 1), repeat=n):
        s = sum(seq)
        if s >= k:
            tot += pf ** s * (1 - pf) ** (n - s)
    return float(tot)


def simulate(p, n, k, trials=200000, seed=7):
    rng = random.Random(seed)
    return sum(1 for _ in range(trials) if sum(rng.random() < p for _ in range(n)) >= k) / trials


def main(trials=200000):
    rows = []
    for (n, k), table in REVIEW.items():
        for p, claimed in table.items():
            ex = exact_enum(p, n, k)
            rows.append({"n": n, "k": k, "p": p, "review": claimed, "exact": round(ex, 4),
                         "metrics": round(metrics.binom_pass_prob(p, n, k), 4),
                         "sim": round(simulate(p, n, k, trials), 4),
                         "review_ok": abs(ex - claimed) < 0.0006})
    return rows


if __name__ == "__main__":
    out = main(int(sys.argv[1]) if len(sys.argv) > 1 else 200000)
    print(zh_json(out, ensure_ascii=False, indent=1))
