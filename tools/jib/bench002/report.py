"""Build a markdown summary table from scores (no question text, safe for the public repo)."""
from typing import Dict, List

from . import metrics


def group_table(scores: List[dict], level_of: Dict[str, str], groups=("A", "B", "C", "D"),
                levels=("L1", "L2", "L3", "L4")) -> str:
    agg = metrics.by_group_level(scores, level_of)
    lines = ["| 级别 | " + " | ".join("%s 组" % g for g in groups) + " |",
             "|---|" + "---|" * len(groups)]
    for lv in levels:
        cells = []
        for g in groups:
            v = agg.get((g, lv))
            cells.append("—" if not v or v["accuracy"] is None else "%.1f%%（n=%d）" % (100 * v["accuracy"], v["n"]))
        lines.append("| %s | %s |" % (lv, " | ".join(cells)))
    return "\n".join(lines)


def comparison_table(scores: List[dict], base: str = "A", others=("B", "C", "D")) -> str:
    lines = ["| 对比 | 题数 | 平均差 | 95% CI | p（置换检验） |", "|---|---|---|---|---|"]
    for g in others:
        d = metrics.paired_diffs(scores, base, g)
        if not d:
            lines.append("| %s−%s | 0 | — | — | — |" % (g, base))
            continue
        ci = metrics.bootstrap_ci(d)
        p = metrics.sign_flip_test(d)
        lines.append("| %s−%s | %d | %+.3f | [%+.3f, %+.3f] | %.3f |"
                     % (g, base, len(d), sum(d) / len(d), ci[0], ci[1], p))
    return "\n".join(lines)
