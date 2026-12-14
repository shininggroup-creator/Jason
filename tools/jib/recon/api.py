"""Unified capability interface of the recon brain (JIB-RECON-APPLICATION-001).

One entry point for every specialist project (JPIS property, future business / supply-chain / competition
intelligence). It only wraps the existing recon tools; it adds no sector knowledge.

    from tools.jib.recon import api
    api.capabilities()                         # list: key, 中文名, required case sections
    api.run("verification", case)              # one capability -> envelope
    api.run_many(["depth", "judgment"], case)  # several, in order
    api.run("all", case)                       # standard pass (see STANDARD)

    python3 -m tools.jib.recon.api list
    python3 -m tools.jib.recon.api run verification case.json [--depth 专业] [--before old.json]
                                       [--domain NAME --checklist path.json]

Envelope (API_VERSION 1.0):
  {"api_version", "capability", "name_zh", "status": "pass" | "issues" | "error",
   "issues": [{"code", "target", "detail", "fix"}], "result": <capability-specific>,
   "warnings": [...],   # input-quality hints that do not stop the run
   "error": null | {"type": "input_missing" | "input_invalid" | "internal", "message", "missing": [...]}}

Guarantees: the caller's case is never modified (deep copy); no network, no file writes, no paid calls; no
GetNote / formal knowledge access (that only goes through tools.jib.core.gateway after security acceptance).
Exit codes of the CLI: 0 pass, 1 issues, 2 error.
"""
from __future__ import annotations

import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import copy
import json
import sys
from typing import Callable, Dict, List, Optional

from tools.jib.recon import (ach, budget, claims, consistency, contradictions, depth, gaps, judgment, requirements,
                             review, source_map, timeliness, update, verification, voi)
from tools.jib.recon.model import duplicate_sources, independence_groups, register, source_origin

API_VERSION = "1.0"
RISK_CODES = {"J04", "J05"}
STANDARD = ["depth", "requirements", "source_map", "verification", "freshness", "dedup", "independence",
            "contradictions", "gaps", "ach", "judgment", "stopping"]


class InputMissing(ValueError):
    def __init__(self, missing: List[str]):
        super().__init__("缺少输入：" + "、".join(missing))
        self.missing = missing


def _need(case: dict, *keys: str) -> None:
    miss = [k for k in keys if not case.get(k)]
    if miss:
        raise InputMissing(miss)


def _req(case: dict) -> dict:
    _need(case, "requirement")
    return case["requirement"]


def _codes(items: List[dict]) -> List[dict]:
    """Normalise the various issue shapes of the existing tools to {code, target, detail, fix}."""
    out = []
    for i in items or []:
        out.append({"code": i.get("code") or i.get("type", ""),
                    "target": i.get("target") or i.get("conclusion") or i.get("evidence") or i.get("id", ""),
                    "detail": i.get("detail") or i.get("message", ""),
                    "fix": i.get("fix") or review.FIX.get(i.get("type", ""), "")})
    return out


# -- capability implementations: each returns (issues, result) --------------------------------------------

def _requirements(case, **_):
    req = _req(case)
    return _codes(requirements.check(req)), {"plan": requirements.plan(req)}


def _collection_plan(case, **_):
    req = _req(case)
    issues = requirements.check(req) + source_map.check(req)
    return _codes(issues), {"order": requirements.plan(req), "budget": case.get("budget") or budget.DEFAULT}


def _source_map(case, **_):
    req = _req(case)
    sugg = {}
    for q in req.get("sub_questions", []):
        t = q.get("text", "")
        sugg[q.get("id")] = [c.get("id") or c.get("name") for c in
                             source_map.suggest(source_map.topics_of(t), source_map.jurisdictions_of(t))][:8]
    return _codes(source_map.check(req)), {"suggested_channels": sugg}


def _source_reliability(case, **_):
    _need(case, "sources")
    register(case)
    table = [{"source": s.get("id"), "reliability": s.get("reliability") or "未评级",
              "origin": source_origin(s, case) or "未标注"} for s in case.get("sources", [])]
    issues = [i for i in claims.check_kinds(case) if i["type"] == "低可靠来源的事实"]
    issues += [i for i in consistency.check(case) if i["type"] == "依据全为对方自述"]
    return _codes(issues), {"sources": table}


def _independence(case, **_):
    _need(case, "sources")
    register(case)
    groups = independence_groups(case)
    return [], {"groups": groups, "n_groups": len(set(groups.values()))}


def _dedup(case, **_):
    _need(case, "sources")
    register(case)
    pairs = duplicate_sources(case)
    return [{"code": "重复来源", "target": f"{d['a']}、{d['b']}", "detail": d["reason"],
             "fix": "按同一来源组计一票，不要把转载或同源报告当成独立佐证"} for d in pairs], {"pairs": pairs}


def _verification(case, **_):
    _need(case, "evidence")
    register(case)
    contradictions.update_ledger(case)
    issues = [i for i in claims.check_kinds(case) if i["type"] != "低可靠来源的事实"]
    return _codes(issues) + verification.check(case), {}


def _freshness(case, **_):
    _need(case, "evidence")
    register(case)
    ages = timeliness.check(case)
    bad = [a for a in ages if a["status"] in ("过期", "无日期", "日期晚于基准日")]
    return [{"code": "时效：" + a["status"], "target": a["evidence"],
             "detail": f"日期 {a['date'] or '未知'}，距基准日 {a['age_days']} 天" if a["date"]
             else ("没有日期字段（正文中的年份不作为证据日期）" if a.get("text_dates_ignored") else "没有日期"),
             "fix": "核实最新情况，或注明信息时点"} for a in bad], {"ages": ages}


def _gaps(case, domain=None, checklist=None, **_):
    if checklist and not domain:
        raise InputMissing(["domain（使用 checklist 时须指明清单名）"])
    register(case)
    return _codes(gaps.check(case, domain, checklist)), {"indicators": gaps.indicator_status(case)[1]}


def _contradictions(case, **_):
    _need(case, "evidence")
    register(case)
    contradictions.update_ledger(case)
    open_ = contradictions.open_items(case)
    issues = []
    for c in open_:
        t = review.CX_TYPE.get(c.get("kind"))   # 假设证据相反 -> result.hypothesis_balance, not an issue
        if t:
            issues.append({"code": t, "target": c["id"], "detail": f"{c['kind']}：{c.get('subject', '')}",
                           "fix": review.FIX[t]})
    issues += [{"code": "证据自相矛盾", "target": x["evidence"], "detail": "、".join(x["hypotheses"]),
                "fix": review.FIX["证据自相矛盾"]} for x in contradictions.self_contradicting(case)]
    issues += [i for i in verification.check(case) if i["code"] == "V05"]
    return issues, {"ledger": case.get("contradictions", []),
                    "hypothesis_balance": contradictions.hypothesis_balance(case)}


def _ach(case, **_):
    _need(case, "hypotheses", "evidence")
    res = ach.analyse(case)
    return _codes([f for f in res["flags"] if f["code"] != "A04"]), res


def _risk_opportunity(case, depth_level="专业", **_):
    _need(case, "judgment")
    j = case["judgment"]
    issues = [i for i in judgment.check(case, depth_level) if i["code"] in RISK_CODES]
    tri = case.get("triage") or {}
    return _codes(issues), {"risks": j.get("risks", []), "opportunities": j.get("opportunities", []),
                            "red_flags": tri.get("red_flags", []), "critical_unknowns": tri.get("critical_unknowns", [])}


def _voi(case, **_):
    _need(case, "voi")
    res = voi.plan(case["voi"])
    return [], res


def _cost_control(case, **_):
    register(case)
    rep = budget.replay(case)
    issues = []
    if rep.get("over_analysis_steps"):
        issues.append({"code": "过度调查", "target": "log", "detail": f"停止点之后又做了 {rep['over_analysis_steps']} 步",
                       "fix": "到停止点就出结论；继续查须写明哪条结果会改变决策"})
    dep = depth.decide(case) if case.get("triage") else None
    if dep and dep.get("hold_or_decline"):
        issues.append({"code": "核查成本高于金额", "target": "triage", "detail": "核查费用不低于决策金额且有严重风险",
                       "fix": "暂缓或放弃交易，而不是降低核查标准"})
    return issues, {"replay": rep, "depth": dep}


def _depth(case, **_):
    _need(case, "triage")
    res = depth.decide(case)
    issues = [{"code": "调度阻断", "target": "triage", "detail": b, "fix": "补齐分诊字段后再定档"}
              for b in res.get("blockers", [])]
    return issues, res


def _judgment(case, depth_level="专业", **_):
    _need(case, "judgment")
    return _codes(judgment.check(case, depth_level)), {}


def _stopping(case, depth_level="专业", **_):
    register(case)
    reasons, issues = [], []
    rep = budget.replay(case) if case.get("log") else {}
    if rep.get("stop_at"):
        reasons.append("过程回放：" + rep.get("reason", ""))
    if case.get("hypotheses") and case.get("evidence"):
        a = ach.analyse(case)
        if any(f["code"] == "A04" for f in a["flags"]):
            reasons.append("ACH：领先假设无不符，对手假设各有至少两组独立不符（A04）")
    if case.get("voi"):
        v = voi.plan(case["voi"])
        if v.get("stop"):
            reasons.append("信息价值：" + v["stop_reason"])
    if case.get("judgment"):
        issues = [i for i in judgment.check(case, depth_level) if i["code"] in ("J09", "J10")]
    return _codes(issues), {"stop": bool(reasons), "reasons": reasons, "replay": rep}


def _update(case, before=None, **_):
    _need(case, "evidence")
    return _codes(update.check(case, before)), {}


def _retrospective(case, **_):
    _need(case, "predictions")
    issues = [i for i in update.check(case) if i["code"] in ("U05", "U06", "U07")]
    return _codes(issues), update.retrospective(case["predictions"])


def _full_check(case, **_):
    res = review.run_all(case)
    return _codes(res["corrections"]), {k: res[k] for k in ("summary", "stop", "duplicate_sources")}


CAPS: Dict[str, dict] = {
    "requirements": {"zh": "情报需求拆解", "fn": _requirements, "needs": ["requirement"]},
    "collection_plan": {"zh": "信息收集计划", "fn": _collection_plan, "needs": ["requirement"]},
    "source_map": {"zh": "来源地图", "fn": _source_map, "needs": ["requirement"]},
    "source_reliability": {"zh": "来源可靠性判断", "fn": _source_reliability, "needs": ["sources"]},
    "independence": {"zh": "独立证据识别", "fn": _independence, "needs": ["sources"]},
    "dedup": {"zh": "重复信息排除", "fn": _dedup, "needs": ["sources"]},
    "verification": {"zh": "信息真实性验证（含口径、阶段、外推、利益相关数据）", "fn": _verification, "needs": ["evidence"]},
    "freshness": {"zh": "信息时效检查", "fn": _freshness, "needs": ["evidence"]},
    "gaps": {"zh": "信息缺口识别", "fn": _gaps, "needs": []},
    "contradictions": {"zh": "矛盾证据分析", "fn": _contradictions, "needs": ["evidence"]},
    "ach": {"zh": "竞争性假设分析", "fn": _ach, "needs": ["hypotheses", "evidence"]},
    "risk_opportunity": {"zh": "风险及机会识别", "fn": _risk_opportunity, "needs": ["judgment"]},
    "voi": {"zh": "信息价值判断", "fn": _voi, "needs": ["voi"]},
    "cost_control": {"zh": "调查成本控制", "fn": _cost_control, "needs": []},
    "depth": {"zh": "分析深度自动调度", "fn": _depth, "needs": ["triage"]},
    "judgment": {"zh": "综合研判", "fn": _judgment, "needs": ["judgment"]},
    "stopping": {"zh": "停止调查条件", "fn": _stopping, "needs": []},
    "update": {"zh": "动态更新", "fn": _update, "needs": ["evidence"]},
    "retrospective": {"zh": "预测与反馈复盘", "fn": _retrospective, "needs": ["predictions"]},
    "full_check": {"zh": "全部基础检查（证据、时效、矛盾、一致性、过程回放）", "fn": _full_check, "needs": []},
}


def input_warnings(case: dict) -> List[str]:
    """Hints about case fields that silently weaken the checks (they do not stop the run)."""
    out = []
    for i, s in enumerate(case.get("sources", []) if isinstance(case.get("sources"), list) else []):
        if isinstance(s, dict) and not s.get("url") and not (s.get("publisher") or s.get("title")):
            out.append("来源 %s 没有 url，也没有 publisher/title：无法区分来源，可能被并成同一来源" % (s.get("id") or "#%d" % i))
    if case.get("evidence") and not case.get("as_of"):
        out.append("没有 as_of（基准日）：时效检查按今天计算，结果不可复现")
    return out


def capabilities() -> List[dict]:
    return [{"key": k, "name_zh": v["zh"], "needs": v["needs"]} for k, v in CAPS.items()]


def run(capability: str, case: dict, depth_level: str = "专业", before: Optional[dict] = None,
        domain: Optional[str] = None, checklist: Optional[str] = None) -> dict:
    if capability == "all":
        return {"api_version": API_VERSION, "capability": "all", "results": run_many(STANDARD, case, depth_level,
                                                                                      before, domain, checklist)}
    env = {"api_version": API_VERSION, "capability": capability, "name_zh": CAPS.get(capability, {}).get("zh", ""),
           "status": "error", "issues": [], "result": None, "warnings": [], "error": None}
    if capability not in CAPS:
        env["error"] = {"type": "input_invalid", "message": "未知能力：%s（用 list 查看可用能力）" % capability,
                        "missing": []}
        return env
    if not isinstance(case, dict):
        env["error"] = {"type": "input_invalid", "message": "案件必须是 JSON 对象", "missing": []}
        return env
    env["warnings"] = input_warnings(case)
    work = copy.deepcopy(case)
    try:
        issues, result = CAPS[capability]["fn"](work, depth_level=depth_level, before=copy.deepcopy(before),
                                                domain=domain, checklist=checklist)
    except InputMissing as e:
        env["error"] = {"type": "input_missing", "message": str(e), "missing": e.missing}
        return env
    except (KeyError, TypeError, ValueError, AttributeError, OSError) as e:
        env["error"] = {"type": "input_invalid" if not isinstance(e, OSError) else "internal",
                        "message": "%s：%s" % (e.__class__.__name__, str(e)[:200]), "missing": []}
        return env
    env.update(status="issues" if issues else "pass", issues=issues, result=result)
    return env


def run_many(caps: List[str], case: dict, depth_level: str = "专业", before: Optional[dict] = None,
             domain: Optional[str] = None, checklist: Optional[str] = None) -> List[dict]:
    return [run(c, case, depth_level, before, domain, checklist) for c in caps]


def _exit(envs: List[dict]) -> int:
    if any(e["status"] == "error" for e in envs):
        return 2
    return 1 if any(e["status"] == "issues" for e in envs) else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="recon-api", description="侦察大脑统一能力调用接口（只读、离线、不调用付费接口）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="列出全部能力")
    r = sub.add_parser("run", help="运行一个能力（或 all）")
    r.add_argument("capability")
    r.add_argument("case")
    r.add_argument("--depth", default="专业", choices=["轻量", "专业", "深度"])
    r.add_argument("--before", help="更新前的案件文件（动态更新用）")
    r.add_argument("--domain", help="缺口检查清单名称")
    r.add_argument("--checklist", help="专项项目自己的检查清单文件（格式同 config/recon_domain_checklists.json）")
    a = ap.parse_args(argv)
    if a.cmd == "list":
        print(json.dumps(capabilities(), ensure_ascii=False, indent=1))
        return 0
    try:
        case = json.load(open(a.case, encoding="utf-8"))
        before = json.load(open(a.before, encoding="utf-8")) if a.before else None
    except (OSError, ValueError) as e:
        print(json.dumps({"api_version": API_VERSION, "status": "error",
                          "error": {"type": "input_invalid", "message": "无法读取案件文件：%s" % e.__class__.__name__}},
                         ensure_ascii=False))
        return 2
    out = run(a.capability, case, a.depth, before, a.domain, a.checklist)
    print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    return _exit(out["results"] if a.capability == "all" else [out])


if __name__ == "__main__":
    raise SystemExit(main())
