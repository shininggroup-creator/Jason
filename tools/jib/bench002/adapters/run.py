"""CLI: wire real adapters into Bench002Engine. Dry-run by default (no API call).

python3 -m tools.jib.bench002.adapters.run --config <private.json>                 # estimate only
python3 -m tools.jib.bench002.adapters.run --config <private.json> --execute --confirm-budget 3.0

The config file lives in the private bench directory (it names private paths/topics), never in the repo.
Keys: run (RunConfig fields), answerer {provider, model, max_tokens}, raters [{rater_id, provider, model,
tier}], adjudicator {...}?, rater_budget {cap_usd, price_in_per_1k, price_out_per_1k}, skills_dir,
references_dir?, retrieval {backup_path, topic_id}?, retrieval_limit?, out_dir.
"""
import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import json
import sys

from tools.jib.core.bench_engine import load_locked_jsonl

from ..engine import BASE_SYSTEM, Bench002Engine, RunConfig
from ..groups import ContextBuilder, approx_tokens
from .answerer import AskAnswerer, build_prompt
from .common import AdapterError, Budget
from .rater import AskAdjudicator, AskRater
from .retrieval import DirReferenceProvider, LocalRetriever, load_skills
from tools.jib.zh_cli import zh_json


def build(conf: dict, caller=None):
    a = conf["answerer"]
    answerer = AskAnswerer(a["provider"], a["model"], a.get("max_tokens", 2048), caller=caller)
    rb = conf.get("rater_budget") or {}
    budget = Budget(rb.get("cap_usd", 0.0), rb.get("price_in_per_1k", 0.0), rb.get("price_out_per_1k", 0.0))
    raters = [AskRater(r["rater_id"], r["provider"], r["model"], r["tier"], a["provider"], budget,
                       r.get("max_tokens", 1024), caller=caller) for r in conf["raters"]]
    adj = None
    if conf.get("adjudicator"):
        d = conf["adjudicator"]
        adj = AskAdjudicator(d["rater_id"], d["provider"], d["model"], d["tier"], a["provider"], budget,
                             d.get("max_tokens", 512), caller=caller)
    run = dict(conf["run"])
    run["binding"] = dict(run.get("binding") or {}, **answerer.binding)
    run["max_output_tokens"] = answerer.max_tokens
    cfg = RunConfig(**run)
    keys = load_locked_jsonl(cfg.keys_path, cfg.keys_sha256)
    retr = None
    if conf.get("retrieval"):
        retr = LocalRetriever(conf["retrieval"]["backup_path"], conf["retrieval"]["topic_id"])
    refs = DirReferenceProvider(conf["references_dir"], keys) if conf.get("references_dir") else None
    builder = ContextBuilder(retr, load_skills(conf["skills_dir"]) if conf.get("skills_dir") else {}, refs,
                             retrieval_limit=conf.get("retrieval_limit", 5))
    return cfg, answerer, builder, raters, adj, budget


def estimate(cfg: RunConfig, builder: ContextBuilder, n_raters: int, rater_max_out: int,
             rater_budget: Budget) -> dict:
    qs = load_locked_jsonl(cfg.questions_path, cfg.questions_sha256)
    est = {"jobs": 0, "answer_input_tokens": 0, "answer_output_tokens_max": 0, "by_group": {}}
    for q in qs:
        for g in cfg.groups:
            for r in range(1, cfg.runs + 1):
                if r > 1 and q["level"] not in cfg.repeat_levels:
                    continue
                built = builder.build(g, q)
                req = {"prompt": q["prompt"], "items": q.get("items"), "answer_spec": q.get("answer_spec"),
                       "context": built["context"]}
                t = approx_tokens(BASE_SYSTEM + build_prompt(req))
                est["jobs"] += 1
                est["answer_input_tokens"] += t
                est["answer_output_tokens_max"] += cfg.max_output_tokens
                est["by_group"][g] = est["by_group"].get(g, 0) + 1
    ans_cost = (est["answer_input_tokens"] * cfg.price_in_per_1k + est["answer_output_tokens_max"] * cfg.price_out_per_1k) / 1000
    # rater prompt ~ answer prompt without context + answer text; bounded by output max
    per_sheet_in = 1500 + cfg.max_output_tokens
    rater_cost = est["jobs"] * n_raters * rater_budget.cost(per_sheet_in, rater_max_out)
    est.update({"answer_cost_usd_max": round(ans_cost, 4), "rater_cost_usd_est": round(rater_cost, 4),
                "total_usd_est": round(ans_cost + rater_cost, 4), "note": "上限估算；token 为本地近似"})
    return est


def main(argv=None, caller=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True, help="配置文件")
    ap.add_argument("--execute", action="store_true", help="真正调用各家模型（默认只演练、不调用）")
    ap.add_argument("--confirm-budget", type=float, default=None, help="Jason 批准的本次预算（美元）")
    ns = ap.parse_args(argv)
    with open(ns.config, encoding="utf-8") as f:
        conf = json.load(f)
    cfg, answerer, builder, raters, adj, budget = build(conf, caller)
    est = estimate(cfg, builder, len(raters), max((r.max_tokens for r in raters), default=0), budget)
    print(zh_json({"mode": "execute" if ns.execute else "dry_run", "estimate": est}, ensure_ascii=False, indent=1))
    if not ns.execute:
        return 0
    if ns.confirm_budget is None:
        raise AdapterError("真正执行前必须用 --confirm-budget 写明 Jason 批准的预算（execute_requires_confirm_budget）")
    cap = cfg.cost_cap_usd + budget.cap
    if ns.confirm_budget > cap + 1e-12:
        raise AdapterError("批准预算超过配置上限（confirm_budget_above_config_cap）")
    if est["total_usd_est"] > ns.confirm_budget + 1e-12:
        raise AdapterError("估算费用超过批准预算（estimate_exceeds_confirmed_budget）：%.4f > %.4f" % (est["total_usd_est"], ns.confirm_budget))
    rec = Bench002Engine(cfg, answerer, builder, raters, adj).run(conf["out_dir"])
    rec_s = {"status": rec["status"], "rater_spent_usd": round(budget.spent, 4), "rater_calls": budget.calls,
             "refused_references": len(getattr(builder.references, "refused", []) or [])}
    print(zh_json(rec_s, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
