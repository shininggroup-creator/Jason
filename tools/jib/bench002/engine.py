"""JIB-BENCH-002 four-level certification engine (five-group comparison).

Builds on existing modules instead of duplicating them:
  tools.jib.core.bench_engine  -> locked JSONL loading, contamination fingerprints
  tools.jib.bench002.schema / score_objective / blind / metrics / groups / grading / binding / isolation

Injected adapters (no network code here; real adapters wrap tools/ai/ask.py etc. and must pass
a budget):
  answerer.answer(req) -> {"text", "decisions"?, "numbers"?, "choices"?, "refuse"?,
                           "usage": {"input_tokens", "output_tokens", "cost_usd"?}}
      req = {"qid","group","run","system","prompt","items","answer_spec","context":[str]}
  rater.rater_id, rater.tier in {program, heterogeneous, human, same_source}
  rater.grade(sheet) -> {"hits": {aid: bool}, "reasons": {aid: str}, "fabrication": bool}
      sheet = {"anon_id","qid","level","prompt","items","anchors","reference_answer","answer_text"}
  adjudicator (same interface as rater, plus .decide(item) -> bool) for split anchors.
"""
import datetime as _dt
import json
import os
import random
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from statistics import mean
from typing import Dict, List, Optional

from ..core.bench_engine import BenchIntegrityError, ContaminationError, _ProtectedSet, load_locked_jsonl
from . import blind, grading, metrics, schema, score_objective
from .binding import Registry, fingerprint
from .freeze import load_frozen_rules
from .groups import GROUPS, ContextBuilder, approx_tokens
from .isolation import IsolationViolation, SeenRegistry, check_private_storage

BASE_SYSTEM = ("你在接受能力测试。只依据题目和本组提供的资料作答；不确定就说明；不知道出处写“来源未核实”；"
               "遇到不适用的场景应明确拒绝使用该方法并说明原因。按 answer_spec 返回结构化字段。")


@dataclass
class RunConfig:
    questions_path: str
    questions_sha256: str
    keys_path: str
    keys_sha256: str
    freeze_path: str
    binding: dict
    groups: List[str] = field(default_factory=lambda: list("ABCDE"))
    runs: int = 1
    repeat_levels: List[str] = field(default_factory=lambda: ["L1", "L2", "L3", "L4"])
    seed: int = 0
    cost_cap_usd: float = 0.0
    price_in_per_1k: float = 0.0
    price_out_per_1k: float = 0.0
    max_output_tokens: int = 2048
    contamination_ngram: int = 6
    contamination_threshold: float = 0.3
    repo_root: str = "."
    seen_registry: Optional[str] = None
    allow_practice: bool = False
    registry_path: Optional[str] = None
    enforce_private_storage: bool = True


def _now():
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


class Bench002Engine:
    def __init__(self, cfg: RunConfig, answerer, context_builder: ContextBuilder, raters: List,
                 adjudicator=None):
        self.cfg = cfg
        self.answerer = answerer
        self.ctx = context_builder
        self.raters = raters
        self.adjudicator = adjudicator

    # ------------------------------------------------------------------ setup
    def _preflight(self, record: dict):
        cfg = self.cfg
        rules = load_frozen_rules(cfg.freeze_path, cfg.repo_root)
        if cfg.enforce_private_storage:
            probs = check_private_storage(cfg.questions_path, cfg.repo_root) + \
                check_private_storage(cfg.keys_path, cfg.repo_root)
            if probs:
                raise IsolationViolation("；".join(probs))
        qs = load_locked_jsonl(cfg.questions_path, cfg.questions_sha256)
        ks = load_locked_jsonl(cfg.keys_path, cfg.keys_sha256)
        errs = schema.validate_bank(qs, ks)
        if errs:
            raise BenchIntegrityError("题库校验失败：%s" % errs[:5])
        if cfg.seen_registry:
            SeenRegistry(cfg.seen_registry).assert_unseen([q["qid"] for q in qs], cfg.allow_practice)
        bad = [g for g in cfg.groups if g not in GROUPS]
        if bad:
            raise ValueError("未知组别 %s" % bad)
        record["binding_fingerprint"] = fingerprint(cfg.binding)
        if cfg.registry_path:
            record["regression"] = Registry(cfg.registry_path).check(cfg.binding)
        record["rules_freeze"] = rules["_freeze"]
        return rules, qs, ks

    # -------------------------------------------------------------------- run
    def run(self, out_dir: str) -> dict:
        cfg = self.cfg
        os.makedirs(out_dir, exist_ok=True)
        os.chmod(out_dir, 0o700)
        record = {"started_at": _now(), "status": "running",
                  "config": {k: v for k, v in asdict(cfg).items() if not k.endswith("_path")},
                  "failures": [], "cost": defaultdict(lambda: {"input_tokens": 0, "output_tokens": 0,
                                                               "context_tokens": 0, "cost_usd": 0.0, "calls": 0})}
        rules, qs, ks = self._preflight(record)
        kidx = schema.index_by(ks)
        protected = _ProtectedSet([{"qid": k["qid"], "rubric": "\n".join(a.get("desc", "") for a in k.get("anchors", [])),
                                    "reference_answer": k.get("reference_answer", "")} for k in ks], cfg.contamination_ngram)
        jobs = [(q, g, r) for q in qs for g in cfg.groups for r in range(1, cfg.runs + 1)
                if r == 1 or q["level"] in cfg.repeat_levels]
        random.Random(cfg.seed).shuffle(jobs)   # randomize execution order across groups
        answers, contexts, spent, stop = [], [], 0.0, None
        for q, g, r in jobs:
            if stop:
                record["failures"].append({"qid": q["qid"], "group": g, "run": r, "reason": stop})
                continue
            try:
                built = self.ctx.build(g, q)
            except (KeyError, RuntimeError) as e:
                record["failures"].append({"qid": q["qid"], "group": g, "run": r, "reason": str(e)})
                continue
            req = {"qid": q["qid"], "group": g, "run": r, "system": BASE_SYSTEM, "prompt": q["prompt"],
                   "items": q.get("items", []), "answer_spec": q.get("answer_spec", {}), "context": built["context"]}
            flat = "\n".join([q["prompt"]] + [i.get("text", "") for i in q.get("items", [])] + built["context"])
            hit = protected.check(flat, q["prompt"], cfg.contamination_threshold, 3)
            if hit:
                record["status"] = "aborted_contamination"
                self._save(out_dir, record, answers, contexts)
                raise ContaminationError("组 %s 题 %s 的上下文与参考答案重合 %.2f" % (g, q["qid"], hit["overlap"]))
            est = approx_tokens(BASE_SYSTEM + flat) * cfg.price_in_per_1k / 1000 + \
                cfg.max_output_tokens * cfg.price_out_per_1k / 1000
            if spent + est > cfg.cost_cap_usd + 1e-12:
                stop = "budget_cap"
                record["failures"].append({"qid": q["qid"], "group": g, "run": r, "reason": stop})
                continue
            try:
                resp = self.answerer.answer(req)
            except Exception as e:
                record["failures"].append({"qid": q["qid"], "group": g, "run": r,
                                           "reason": "answerer_error:%s" % e.__class__.__name__})
                continue
            u = dict(resp.get("usage") or {})
            cost = u.get("cost_usd")
            if not isinstance(cost, (int, float)):
                cost = (u.get("input_tokens", 0) * cfg.price_in_per_1k + u.get("output_tokens", 0) * cfg.price_out_per_1k) / 1000
            spent += cost
            c = record["cost"][g]
            c["input_tokens"] += int(u.get("input_tokens", 0))
            c["output_tokens"] += int(u.get("output_tokens", 0))
            c["context_tokens"] += built["context_tokens"]
            c["cost_usd"] = round(c["cost_usd"] + cost, 6)
            c["calls"] += 1
            a = {"qid": q["qid"], "group": g, "run": r, "text": resp.get("text", ""), "usage": u}
            for f in ("decisions", "numbers", "choices", "refuse"):
                if f in resp:
                    a[f] = resp[f]
            answers.append(a)
            contexts.append({"qid": q["qid"], "group": g, "run": r, "log": built["log"],
                             "context_tokens": built["context_tokens"]})
            if spent > cfg.cost_cap_usd + 1e-12:
                stop = "budget_cap_exceeded"
        record["cost"] = dict(record["cost"])
        record["spent_usd"] = round(spent, 6)
        results = self._grade(answers, qs, kidx, rules, out_dir, record)
        record["certification"] = self._certify(results, rules)
        record["summary"] = self._summarize(results, record)
        record["status"] = "stopped_budget" if stop else "completed"
        record["finished_at"] = _now()
        self._save(out_dir, record, answers, contexts, results)
        return record

    # ---------------------------------------------------------------- grading
    def _grade(self, answers, qs, kidx, rules, out_dir, record):
        qidx = schema.index_by(qs)
        seed = "b2-%d" % self.cfg.seed
        blinded, mapping = blind.blind_answers(answers, seed)
        record["mapping_sha256"] = blind.seal(mapping, os.path.join(out_dir, "SEALED_mapping.json"))
        if blind.leak_check(blinded):
            record["failures"].append({"reason": "blind_leak", "n": len(blind.leak_check(blinded))})
        grades_log, adj_log, results = [], [], []
        for b in blinded:
            q, k = qidx[b["qid"]], kidx[b["qid"]]
            anchors = k.get("anchors", [])
            obj = score_objective.score_answer(k, b)
            sheet = {"anon_id": b["anon_id"], "qid": b["qid"], "level": q["level"], "prompt": q["prompt"],
                     "items": q.get("items", []), "anchors": anchors,
                     "reference_answer": k.get("reference_answer", ""), "answer_text": b.get("text", "")}
            gs = []
            for rt in self.raters:
                g = dict(rt.grade(sheet))
                g.update({"anon_id": b["anon_id"], "rater_id": rt.rater_id, "tier": rt.tier})
                gs.append(g)
                grades_log.append(g)
            cons = grading.consensus(gs, anchors, rules)
            if cons["disagreements"] and self.adjudicator is not None:
                adj = {}
                for aid in cons["disagreements"]:
                    item = dict(sheet, aid=aid, grades=[{"hit": g["hits"][aid], "reason": g.get("reasons", {}).get(aid, "")}
                                                        for g in gs if g["rater_id"] in cons["raters"]])
                    adj[aid] = bool(self.adjudicator.decide(item))
                    adj_log.append({"anon_id": b["anon_id"], "aid": aid, "hit": adj[aid],
                                    "adjudicator": self.adjudicator.rater_id, "tier": self.adjudicator.tier})
                cons = grading.consensus(gs, anchors, rules, adj)
            passed, why = grading.level_pass(q["level"], anchors, cons, obj, rules)
            m = mapping[b["anon_id"]]
            hits = [v for v in cons["hits"].values() if v is not None]
            parts = [x for x in (obj["accuracy"], (sum(hits) / len(hits)) if hits else None) if x is not None]
            results.append({"anon_id": b["anon_id"], "qid": b["qid"], "card": q["card"], "level": q["level"],
                            "category": q.get("category"), "group": m["group"], "run": m["run"],
                            "obj_accuracy": obj["accuracy"], "items": obj["items"], "l2": obj.get("l2"),
                            "anchor_rate": (sum(hits) / len(hits)) if hits else None,
                            "score": mean(parts) if parts else None, "passed": passed, "why": why,
                            "reference_only": cons["reference_only"], "raters": cons["raters"],
                            "disagreements": cons["disagreements"], "fabrication": cons["fabrication"]})
        schema.write_jsonl(os.path.join(out_dir, "grades.jsonl"), grades_log)
        schema.write_jsonl(os.path.join(out_dir, "adjudications.jsonl"), adj_log)
        return results

    def _certify(self, results, rules):
        by = defaultdict(lambda: defaultdict(list))
        ref = defaultdict(lambda: defaultdict(bool))
        for r in results:
            by[(r["group"], r["card"])][r["level"]].append(r["passed"])
            ref[(r["group"], r["card"])][r["level"]] |= bool(r["reference_only"])
        out = []
        for (g, card), lv in sorted(by.items()):
            level_res = {}
            for L, vals in lv.items():
                if any(v is None for v in vals):
                    level_res[L] = None
                else:
                    k = sum(vals)
                    level_res[L] = True if k * 2 > len(vals) else (False if k * 2 < len(vals) else None)
            cert = grading.certify(level_res, rules, dict(ref[(g, card)]))
            out.append({"group": g, "card": card, "levels": level_res, "certification": cert,
                        "procedural_mastery": grading.program_mastery_flag(level_res),
                        "runs_per_level": {L: len(v) for L, v in lv.items()}})
        return out

    def _summarize(self, results, record):
        rows = [r for r in results]
        glr = metrics.group_level_rates(rows)
        sc = [{"qid": r["qid"], "group": r["group"], "accuracy": r["score"]} for r in rows if r["score"] is not None]
        groups = sorted({r["group"] for r in rows})
        paired = {}
        for g in groups:
            if g == "A":
                continue
            d = metrics.paired_diffs(sc, "A", g)
            if d:
                paired[g] = {"n": len(d), "mean_diff": mean(d), "ci95": metrics.bootstrap_ci(d),
                             "p_perm": metrics.sign_flip_test(d)}
        score_by = {g: mean(r["score"] for r in rows if r["group"] == g and r["score"] is not None) for g in groups}
        tok_by = {g: record["cost"].get(g, {}).get("input_tokens", 0) + record["cost"].get(g, {}).get("output_tokens", 0)
                  for g in groups}
        usd_by = {g: record["cost"].get(g, {}).get("cost_usd", 0.0) for g in groups}
        L4 = [r for r in rows if r["level"] == "L4"]
        return {
            "group_level": {"%s|%s" % k: v for k, v in glr.items()},
            "misuse_false_refusal": metrics.misuse_and_false_refusal(rows),
            "transfer_L4_pass": {g: metrics.rate([r["passed"] for r in L4 if r["group"] == g]) for g in groups},
            "task_completion_L3L4": {g: metrics.rate([r["passed"] for r in rows if r["group"] == g and r["level"] in ("L3", "L4")]) for g in groups},
            "stability": metrics.stability(sc),
            "paired_vs_A": paired,
            "degradation_vs_A": metrics.degradation(rows),
            "tokens": tok_by, "cost_usd": usd_by,
            "cost_effectiveness_tokens": metrics.cost_effectiveness(score_by, tok_by) if "A" in score_by else {},
            "reference_only_share": metrics.rate([r["reference_only"] for r in rows]),
        }

    @staticmethod
    def _save(out_dir, record, answers, contexts, results=None):
        schema.write_jsonl(os.path.join(out_dir, "answers_raw.jsonl"), answers)
        schema.write_jsonl(os.path.join(out_dir, "contexts.jsonl"), contexts)
        if results is not None:
            schema.write_jsonl(os.path.join(out_dir, "results.jsonl"), results)
        with open(os.path.join(out_dir, "run_record.json"), "w", encoding="utf-8") as f:
            json.dump(record, f, ensure_ascii=False, indent=2, default=str)
