"""Dynamic update, self-correction and retrospective (RECON-BRAIN-002 round 8; SK-045, SK-013, SK-057, SK-064).

Works on the case file after new material arrives. Case fields used:
  evidence[].status = "retracted" (withdrawn / shown false), evidence[].date, evidence[].new = true
  conclusions[].date, conclusions[].history = [{"date", "probability"|"confidence", "reason", "evidence": [...]}]
  judgment.risks / assumptions / changes_if  (their "indicator" or text = what to watch)
  predictions = [{"id", "question", "p", "deadline", "criterion", "outcome", "history": [...], "review": {...}}]
  as_of = today's information date

Issues:
  U01 conclusion relies on retracted evidence: re-review; "失效" when no independent source group is left
  U02 retraction changes the ACH leader (the judgment's basis has moved)
  U03 a watched indicator / "changes_if" signal appeared in new evidence: re-judge
  U04 update without a reason; jump >= 30 points in one step citing no new evidence (over-reaction);
      new evidence against the conclusion dated after its last update, with no update (under-reaction)
  U05 prediction past its deadline with no outcome recorded
  U06 prediction cannot be scored: no deadline or no criterion
  U07 a miss (|p - outcome| >= 0.5) with no review, or a review that judges by outcome only
      (no "what was known then" / no cause among 证据, 推理, 运气, 意外)
Retrospective: Brier (binary form, 0 best, 1 worst; Brier 1950 used a two-sided form ranging 0..2),
calibration bins, and over/under-confidence = mean(p) - hit rate.
"""
from __future__ import annotations

import copy
import json
import sys
from typing import Dict, List, Optional

from tools.jib.core.dedup import normalize_text
from tools.jib.recon import ach
from tools.jib.recon.model import independence_groups, register
from tools.jib.recon.review import brier

CAUSES = ("证据", "推理", "运气", "意外")


def _hit(indicator: str, text: str) -> bool:
    key = normalize_text(str(indicator))[:6]
    return bool(key) and key in normalize_text(text)


def _p(x) -> Optional[float]:
    if isinstance(x, (int, float)):
        return float(x) / (100 if x > 1 else 1)
    return None


def _watch(case: dict) -> List[tuple]:
    j = case.get("judgment") or {}
    zh = {"risks": "风险", "opportunities": "机会", "assumptions": "假设"}
    out = [(f"{zh[k]}{i}", r["indicator"]) for k in zh for i, r in enumerate(j.get(k) or [], 1) if r.get("indicator")]
    return out + [(f"改判信号{i}", s) for i, s in enumerate(j.get("changes_if") or [], 1)]


def check(case: dict, before: dict = None) -> List[dict]:
    """``before``: an earlier copy of the case (optional) to compare the ACH leader against."""
    register(case)
    out: List[dict] = []
    add = lambda code, target, detail, fix: out.append({"code": code, "target": target, "detail": detail, "fix": fix})
    groups = independence_groups(case)
    ev = {e["id"]: e for e in case.get("evidence", [])}
    gone = {i for i, e in ev.items() if e.get("status") == "retracted"}
    for c in case.get("conclusions", []):
        cited = [x for x in c.get("evidence", []) if x in ev]
        bad = [x for x in cited if x in gone]
        if bad:
            left = {groups.get(ev[x].get("source")) for x in cited if x not in gone}
            state = "失效（没有剩余独立来源）" if not left else f"需重审（剩余独立来源组 {len(left)} 个）"
            add("U01", c.get("id", "?"), f"所依据的证据已撤回：{'、'.join(bad)}；{state}", "重新评估结论和置信度，并在 history 中记录修改理由")
    if case.get("hypotheses"):
        now = ach.analyse(copy.deepcopy(case))["leader"]
        was = None
        if before is not None:
            was = ach.analyse(copy.deepcopy(before))["leader"]
        elif gone:                                   # no earlier copy: compare with the retracted evidence restored
            restored = copy.deepcopy(case)
            for e in restored["evidence"]:
                e.pop("status", None)
            was = ach.analyse(restored)["leader"]
        if was and now and was != now:
            add("U02", now, f"领先假设由 {was} 变为 {now}", "按新的领先假设重写结论，或说明为何维持原判断")
    newish = [e for e in case.get("evidence", []) if e.get("status") != "retracted" and (e.get("new") or e.get("date", "") > max(
        [c.get("date", "") for c in case.get("conclusions", [])] or [""]))]
    for target, ind in _watch(case):
        hits = [e["id"] for e in newish if _hit(ind, e.get("claim", ""))]
        if hits:
            add("U03", target, f"观察指标出现：“{str(ind)[:24]}”（{'、'.join(hits)}）", "按事先约定重新研判，不要把它当成例外忽略")
    for c in case.get("conclusions", []):
        hist = c.get("history") or []
        prev = None
        for h in hist:
            if not str(h.get("reason", "")).strip():
                add("U04", c.get("id", "?"), f"{h.get('date', '?')} 的修改没写理由", "每次修改都记录日期、新判断和理由（SK-013）")
            cur = _p(h.get("probability"))
            if prev is not None and cur is not None and abs(cur - prev) >= 0.3 and not h.get("evidence"):
                add("U04", c.get("id", "?"), f"{h.get('date', '?')} 一次改动 {abs(cur - prev):.0%}，却没有引用新证据", "小步更新；大幅改判须有诊断性强的新证据（SK-045）")
            prev = cur if cur is not None else prev
        last = max([h.get("date", "") for h in hist] + [c.get("date", "")])
        h_id = c.get("hypothesis")
        against = [e["id"] for e in case.get("evidence", []) if e.get("status") != "retracted" and last and e.get("date", "") > last
                   and (h_id in (e.get("contradicts") or []) or e["id"] in (c.get("against") or []))]
        if h_id and against:
            add("U04", c.get("id", "?"), f"最后一次更新后出现了反对证据：{'、'.join(against)}，结论没有更新", "评估这些证据，更新或写明不改的理由")
    asof = case.get("as_of", "")
    for p in case.get("predictions", []):
        pid = p.get("id", "?")
        if not p.get("deadline") or not p.get("criterion"):
            add("U06", pid, "预测没有截止日期或判定标准，无法记分", "写成可裁定的形式：事件、截止日期、判定标准")
        elif asof and p["deadline"] < asof and p.get("outcome") is None:
            add("U05", pid, f"已过截止日期 {p['deadline']}，没有记录结果", "记录结果并复盘")
        o = p.get("outcome")
        if o in (0, 1, True, False) and abs(float(p.get("p", 0.5)) - float(bool(o))) >= 0.5:
            r = p.get("review") or {}
            if not r:
                add("U07", pid, "判断失误但没有复盘", "复盘：当时知道什么、原因属于证据、推理、运气还是意外")
            elif not r.get("known_then") or r.get("cause") not in CAUSES:
                add("U07", pid, "复盘只看结果：缺少“当时知道什么”或原因分类", "按当时信息评价决策质量，区分决策质量与运气（SK-064）")
    return out


def retrospective(predictions: List[dict]) -> dict:
    done = [p for p in predictions if p.get("outcome") in (0, 1, True, False)]
    b = brier(predictions)
    bins: Dict[str, List[int]] = {}
    for p in done:
        lo = min(int(float(p["p"]) * 5), 4) * 20
        bins.setdefault(f"{lo}–{lo + 20}%", []).append(int(bool(p["outcome"])))
    calib = {k: {"n": len(v), "hit": round(sum(v) / len(v), 2)} for k, v in sorted(bins.items())}
    bias = round(sum(float(p["p"]) for p in done) / len(done) - sum(bool(p["outcome"]) for p in done) / len(done), 3) if done else None
    return {**b, "calibration": calib, "overconfidence": bias}


def render(case: dict, before: dict = None) -> str:
    iss = check(case, before)
    L = ["# 动态更新与复盘检查", "", f"## 待处理事项（{len(iss)}）", ""]
    L += [f"- [{x['code']}] {x['target']}：{x['detail']}。{x['fix']}" for x in iss] or ["- 无"]
    if case.get("predictions"):
        r = retrospective(case["predictions"])
        L += ["", "## 预测复盘", "", f"- 已结算 {r['n']} 条，Brier {r['brier']}（0 最好，1 最差）"]
        if r.get("overconfidence") is not None:
            tag = "偏自信" if r["overconfidence"] > 0.05 else "偏保守" if r["overconfidence"] < -0.05 else "基本校准"
            L.append(f"- 平均预测概率减实际命中率：{r['overconfidence']:+.0%}（{tag}；样本少时只作参考）")
        L += [f"- 区间 {k}：{v['n']} 条，命中率 {v['hit']:.0%}" for k, v in r["calibration"].items()]
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    case = json.load(open(argv[0], encoding="utf-8"))
    before = json.load(open(argv[1], encoding="utf-8")) if len(argv) > 1 else None
    sys.stdout.write(render(case, before))
    return 1 if check(case, before) else 0


if __name__ == "__main__":
    raise SystemExit(main())
