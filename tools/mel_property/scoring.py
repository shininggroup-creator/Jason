"""100 分评分体系：区域与单套房屋分开评分，否决项单列，显示数据可信度，做权重敏感性分析。

每个维度输入为 0–1 的子分（由分析员或脚本给出），附可信度 0–1。
- 否决项（产权、结构、洪水、污染、规划、法律）任一为 "veto" → 不出总分；"verify" → 出分但标“待核实”，不得进入推荐。
- 可信度低时把总分显示为区间，不给虚假精度。
"""
from __future__ import annotations

import random

# v1（2026-12-08 首期使用，保留以便复现历史结果）
WEIGHTS_V1 = {
    "growth": 30,        # 长期升值潜力
    "resilience": 25,    # 历史抗跌及保值能力
    "land": 15,          # 土地价值及稀缺性
    "value_gap": 10,     # 当前价格与合理价值差距
    "liquidity": 10,     # 转售流动性
    "infrastructure": 5, # 未来基础设施及发展潜力
    "yield_cost": 5,     # 租金收益及持有成本
}
# v2（JPIS-PRIORITY-002，价格、性价比、涨幅优先）
WEIGHTS = {
    "price_value": 25,         # 当前价格及低估程度
    "growth_potential": 25,    # 未来 5–10 年升值潜力
    "land_value": 20,          # 土地价值及土地面积性价比
    "history_resilience": 15,  # 历史涨幅、抗跌及恢复能力
    "liquidity": 10,           # 转售流动性
    "yield_cost": 5,           # 租金回报及持有成本
}
VETO_KEYS = ("title", "structure", "flood", "contamination", "planning", "legal")


def score(subscores: dict[str, float], confidence: dict[str, float] | None = None,
          vetoes: dict[str, str] | None = None, weights: dict[str, float] | None = None) -> dict:
    w = weights or WEIGHTS
    tot_w = sum(w.values())
    missing = [k for k in w if subscores.get(k) is None]
    vetoes = vetoes or {}
    hard = [k for k, v in vetoes.items() if v == "veto"]
    verify = [k for k, v in vetoes.items() if v == "verify"]
    if hard:
        return {"status": "否决", "score": None, "reasons": hard}
    pts = sum(w[k] * max(0.0, min(1.0, subscores[k])) for k in w if k not in missing)
    avail_w = sum(w[k] for k in w if k not in missing)
    conf = confidence or {}
    c = sum(w[k] * conf.get(k, 0.5) for k in w if k not in missing) / avail_w if avail_w else 0.0
    # 缺失维度按 0 分计（不奖励信息缺失），同时降低可信度
    c *= avail_w / tot_w
    s = pts / tot_w * 100
    half = round((1 - c) * 15, 1)  # 可信度越低区间越宽，最宽 ±15 分
    return {
        "status": "待核实" if verify or missing else "可评",
        "score": round(s, 1) if c >= 0.6 else None,
        "range": (round(max(0, s - half), 1), round(min(100, s + half), 1)),
        "confidence": round(c, 2),
        "missing": missing,
        "verify": verify,
    }


def rank(items: dict[str, dict], weights=None) -> list[tuple[str, float]]:
    out = []
    for name, it in items.items():
        r = score(it["sub"], it.get("conf"), it.get("vetoes"), weights)
        if r.get("status") == "否决":
            continue
        mid = sum(r["range"]) / 2
        out.append((name, round(mid, 1)))
    return sorted(out, key=lambda x: -x[1])


def sensitivity(items: dict[str, dict], n: int = 500, spread: float = 0.35, seed: int = 7,
                weights: dict[str, float] | None = None) -> dict[str, dict]:
    """随机扰动权重（每个权重乘以 [1-spread, 1+spread] 的均匀随机数），统计各对象名次分布。"""
    rnd = random.Random(seed)
    w0 = weights or WEIGHTS
    base = {name: i + 1 for i, (name, _) in enumerate(rank(items, w0))}
    stats = {k: [] for k in base}
    for _ in range(n):
        w = {k: v * rnd.uniform(1 - spread, 1 + spread) for k, v in w0.items()}
        for i, (name, _) in enumerate(rank(items, w)):
            stats[name].append(i + 1)
    res = {}
    for k, rs in stats.items():
        rs.sort()
        res[k] = {"base_rank": base[k], "median_rank": rs[len(rs) // 2], "p10": rs[int(len(rs) * 0.1)],
                  "p90": rs[int(len(rs) * 0.9) - 1], "top3_share": round(sum(r <= 3 for r in rs) / len(rs), 2)}
    return res
