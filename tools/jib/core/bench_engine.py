"""Independent benchmark engine: locked question sets, isolation, blind grading, budget guard.

Files (JSONL, each locked by sha256 - any mismatch refuses to run):
  questions : {"qid", "question", optional "skill_ids": [...], "domain"}
              answer-like fields (answer / reference / rubric / ...) are REFUSED here, because
              everything in this file may reach the answerer.
  rubric    : {"qid", "rubric", "reference_answer", optional "max_score"}  (grader only)

Modes: baseline (no retrieval) | knowledge (gateway retrieval, formal mode) |
       skill (inject given skills) | combined (knowledge + skill).

Answerer / grader are injected objects:
  answerer.answer(request) -> {"text": str, "usage": {"input_tokens", "output_tokens", "cost_usd"?}}
      request = {"qid", "question", "mode", "context": [str], "skills": [str]}
  grader.grade(sheet) -> {"score": float, "max_score"?: float, "notes"?: str}
      sheet = {"anon_id", "question", "rubric", "reference_answer", "max_score", "answer"}

Isolation: rubric / reference answers live only in the grading step. Before every answerer
call the full answerer input is compared with every rubric entry using character n-grams
(the question's own n-grams are excluded); overlap above the threshold raises
ContaminationError and aborts the run.

Blind grading: answers of all modes are shuffled (seeded), given anonymous ids, graded
without the mode label, then mapped back.

Budget: cost cap defaults to 0. A call whose estimated cost would exceed the cap is not
made; once actual spend exceeds the cap the run stops. Remaining items are recorded as
``skipped_budget``.

JIB-BENCH-001 is reached only through ``load_bench_config`` (path from config / env
``JIB_BENCH_CONFIG``); no real questions exist in code or tests.

CLI: python3 -m tools.jib.core.bench_engine hash FILE
     python3 -m tools.jib.core.bench_engine verify BENCH_CONFIG.json
"""

import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import datetime as _dt
import json
import os
import random
import sys
import uuid
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional

from ..common import dump_json
from .config import sha256_file
from .dedup import NormalizeOptions, ngrams, normalize_text
from .gateway import GatewayDenied

MODES = ("baseline", "knowledge", "skill", "combined")
FORBIDDEN_QUESTION_FIELDS = {"answer", "answers", "reference", "reference_answer", "rubric",
                             "expected_answer", "solution", "score", "grading", "key"}
BENCH_ENV = "JIB_BENCH_CONFIG"


class BenchIntegrityError(RuntimeError):
    pass


class IsolationError(RuntimeError):
    pass


class ContaminationError(RuntimeError):
    pass


@dataclass
class BenchConfig:
    questions_path: str
    questions_sha256: str
    rubric_path: str
    rubric_sha256: str
    model: str = "unknown"
    model_version: str = "unknown"
    modes: List[str] = field(default_factory=lambda: ["baseline"])
    topic_id: Optional[str] = None            # knowledge / combined modes
    skill_ids: List[str] = field(default_factory=list)
    cost_cap_usd: float = 0.0
    price_in_per_1k: float = 0.0
    price_out_per_1k: float = 0.0
    max_output_tokens: int = 1024
    contamination_ngram: int = 6
    contamination_threshold: float = 0.3
    contamination_min_ngrams: int = 3
    seed: int = 0
    retrieval_limit: int = 5

    def validate(self) -> None:
        bad = [m for m in self.modes if m not in MODES]
        if bad or not self.modes:
            raise ValueError("modes 只能取 %s" % ", ".join(MODES))
        if self.cost_cap_usd < 0:
            raise ValueError("cost_cap_usd 不能为负")
        for k in ("questions_sha256", "rubric_sha256"):
            v = getattr(self, k)
            if not isinstance(v, str) or len(v) != 64:
                raise BenchIntegrityError("%s 必须是 64 位 sha256（题集未锁定则拒绝运行）" % k)


def load_bench_config(path: Optional[str] = None) -> BenchConfig:
    p = os.path.expanduser(path or os.environ.get(BENCH_ENV) or "")
    if not p:
        raise BenchIntegrityError("未指定 bench 配置（参数或环境变量 %s）" % BENCH_ENV)
    with open(p, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    base = os.path.dirname(os.path.abspath(p))
    for k in ("questions_path", "rubric_path"):
        if k in raw and not os.path.isabs(os.path.expanduser(raw[k])):
            raw[k] = os.path.join(base, raw[k])
    cfg = BenchConfig(**raw)
    cfg.validate()
    return cfg


def load_locked_jsonl(path: str, expected_sha256: str) -> List[dict]:
    actual = sha256_file(path)
    if actual != (expected_sha256 or "").lower():
        raise BenchIntegrityError("%s 的 sha256 与锁定值不一致，拒绝运行" % os.path.basename(path))
    out = []
    with open(path, "r", encoding="utf-8-sig") as fh:
        for n, line in enumerate(fh, 1):
            if line.strip():
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    raise BenchIntegrityError("%s 第 %d 行不是有效 JSON" % (os.path.basename(path), n))
                if not isinstance(obj, dict) or "qid" not in obj:
                    raise BenchIntegrityError("%s 第 %d 行缺少 qid" % (os.path.basename(path), n))
                out.append(obj)
    return out


# ---------------------------------------------------------------------------
# Contamination
# ---------------------------------------------------------------------------


_CONTAM_NORM = NormalizeOptions(punctuation="remove")  # punctuation edits must not hide a leak


def _norm(text: str) -> str:
    return normalize_text(text, _CONTAM_NORM)


class _ProtectedSet:
    """n-gram fingerprints of rubric texts. Holds no raw text."""

    def __init__(self, rubric: List[dict], n: int):
        self.n = n
        self.entries = []
        for r in rubric:  # rubric and reference answer are protected separately
            for k in ("rubric", "reference_answer"):
                text = str(r.get(k) or "")
                if text.strip():
                    self.entries.append((str(r["qid"]), ngrams(_norm(text), n)))

    def check(self, answerer_input: str, question: str, threshold: float, min_ngrams: int) -> Optional[dict]:
        inp = ngrams(_norm(answerer_input), self.n)
        q = ngrams(_norm(question), self.n)
        worst = None
        for qid, grams in self.entries:
            prot = grams - q
            if len(prot) < min_ngrams:
                continue
            ratio = len(prot & inp) / len(prot)
            if ratio > threshold and (worst is None or ratio > worst["overlap"]):
                worst = {"rubric_qid": qid, "overlap": round(ratio, 4)}
        return worst


def contamination_overlap(answerer_input: str, protected_text: str, question: str = "", n: int = 6) -> float:
    prot = ngrams(_norm(protected_text), n) - ngrams(_norm(question), n)
    if not prot:
        return 0.0
    return len(prot & ngrams(_norm(answerer_input), n)) / len(prot)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


def _flatten(req: dict) -> str:
    return "\n".join([req["question"]] + list(req["context"]) + list(req["skills"]))


class BenchEngine:
    def __init__(self, config: BenchConfig, answerer, grader, gateway=None,
                 skills: Optional[Dict[str, str]] = None):
        config.validate()
        self.cfg = config
        self.answerer = answerer
        self.grader = grader
        self.gateway = gateway
        self.skills = dict(skills or {})

    # -- loading ------------------------------------------------------------

    def _load(self):
        qs = load_locked_jsonl(self.cfg.questions_path, self.cfg.questions_sha256)
        rb = load_locked_jsonl(self.cfg.rubric_path, self.cfg.rubric_sha256)
        for q in qs:
            leaked = FORBIDDEN_QUESTION_FIELDS & set(k.lower() for k in q)
            if leaked:
                raise IsolationError("题目文件含答案类字段（%s），作答器可能读到，拒绝运行" % ", ".join(sorted(leaked)))
            if not isinstance(q.get("question"), str) or not q["question"].strip():
                raise BenchIntegrityError("题目 %s 缺少 question" % q.get("qid"))
        qids = [str(q["qid"]) for q in qs]
        if len(set(qids)) != len(qids):
            raise BenchIntegrityError("题目 qid 重复")
        return qs, rb

    # -- context ------------------------------------------------------------

    def _context(self, q: dict, mode: str):
        ctx, skills = [], []
        if mode in ("knowledge", "combined"):
            if self.gateway is None or not self.cfg.topic_id:
                raise RuntimeError("no_gateway_or_topic")
            res = self.gateway.search(q["question"], topic_id=self.cfg.topic_id,
                                      limit=self.cfg.retrieval_limit, mode="formal")
            ctx = [str(i.get("content") or "") for i in res.accepted]
        if mode in ("skill", "combined"):
            ids = q.get("skill_ids") or self.cfg.skill_ids
            missing = [s for s in ids if s not in self.skills]
            if missing:
                raise RuntimeError("skill_missing:%s" % ",".join(missing))
            skills = [self.skills[s] for s in ids]
        return ctx, skills

    def _estimate_cost(self, text: str) -> float:
        tin = len(text)  # conservative: >= 1 token per character for CJK
        return tin * self.cfg.price_in_per_1k / 1000 + self.cfg.max_output_tokens * self.cfg.price_out_per_1k / 1000

    def _actual_cost(self, usage: dict) -> float:
        if isinstance(usage.get("cost_usd"), (int, float)):
            return float(usage["cost_usd"])
        return (usage.get("input_tokens", 0) * self.cfg.price_in_per_1k
                + usage.get("output_tokens", 0) * self.cfg.price_out_per_1k) / 1000

    # -- run ----------------------------------------------------------------

    def run(self, out_dir: Optional[str] = None) -> dict:
        cfg = self.cfg
        qs, rubric = self._load()
        rubric_by_q = {str(r["qid"]): r for r in rubric}
        protected = _ProtectedSet(rubric, cfg.contamination_ngram)
        record = {
            "run_id": uuid.uuid4().hex[:12], "started_at": _now(), "finished_at": None,
            "model": cfg.model, "model_version": cfg.model_version,
            "config": {k: v for k, v in asdict(cfg).items() if not k.endswith("_path")},
            "questions_sha256": cfg.questions_sha256, "rubric_sha256": cfg.rubric_sha256,
            "modes": list(cfg.modes), "status": "running", "results": [], "failures": [],
            "cost": {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "cap_usd": cfg.cost_cap_usd},
            "contamination_checks": 0, "blind": {"seed": cfg.seed, "shuffled": True},
        }
        answers = []
        stop = None
        try:
            for q in qs:
                for mode in cfg.modes:
                    row = {"qid": str(q["qid"]), "mode": mode, "status": None, "score": None,
                           "max_score": None, "usage": None, "failure_reason": None}
                    record["results"].append(row)
                    if stop:
                        row.update(status="skipped_budget", failure_reason=stop)
                        continue
                    try:
                        ctx, skills = self._context(q, mode)
                    except GatewayDenied as e:
                        row.update(status="failed", failure_reason="gateway_denied:%s" % e.reason)
                        continue
                    except RuntimeError as e:
                        row.update(status="failed", failure_reason=str(e))
                        continue
                    req = {"qid": str(q["qid"]), "question": q["question"], "mode": mode,
                           "context": ctx, "skills": skills}
                    flat = _flatten(req)
                    record["contamination_checks"] += 1
                    hit = protected.check(flat, q["question"], cfg.contamination_threshold,
                                          cfg.contamination_min_ngrams)
                    if hit:
                        row.update(status="failed", failure_reason="contamination")
                        record["status"] = "aborted_contamination"
                        record["failures"].append({"qid": row["qid"], "mode": mode, "reason": "contamination",
                                                   "overlap": hit["overlap"]})
                        raise ContaminationError("作答器输入与评分标准重合度 %.2f 超过阈值（题 %s / %s）"
                                                 % (hit["overlap"], row["qid"], mode))
                    est = self._estimate_cost(flat)
                    if record["cost"]["cost_usd"] + est > cfg.cost_cap_usd:
                        stop = "budget_cap_estimate"
                        row.update(status="skipped_budget", failure_reason=stop)
                        continue
                    try:
                        resp = self.answerer.answer(req)
                        text = str(resp.get("text") or "")
                        usage = dict(resp.get("usage") or {})
                    except Exception as e:  # answerer failure is recorded, not fatal
                        row.update(status="failed", failure_reason="answerer_error:%s" % e.__class__.__name__)
                        continue
                    cost = self._actual_cost(usage)
                    c = record["cost"]
                    c["input_tokens"] += int(usage.get("input_tokens", 0))
                    c["output_tokens"] += int(usage.get("output_tokens", 0))
                    c["cost_usd"] = round(c["cost_usd"] + cost, 6)
                    row.update(status="answered", usage=usage)
                    answers.append((row, text))
                    if c["cost_usd"] > cfg.cost_cap_usd:
                        stop = "budget_cap_exceeded"
            self._grade_blind(answers, qs, rubric_by_q, record)
            record["status"] = "stopped_budget" if stop else "completed"
        except ContaminationError:
            record["finished_at"] = _now()
            self._save(record, out_dir)
            raise
        for r in record["results"]:
            if r["status"] in ("failed", "skipped_budget") and r["failure_reason"] != "contamination":
                record["failures"].append({"qid": r["qid"], "mode": r["mode"], "reason": r["failure_reason"]})
        record["summary"] = self._summary(record)
        record["finished_at"] = _now()
        self._save(record, out_dir)
        return record

    def _grade_blind(self, answers, qs, rubric_by_q, record) -> None:
        qtext = {str(q["qid"]): q["question"] for q in qs}
        order = list(range(len(answers)))
        random.Random(self.cfg.seed).shuffle(order)
        anon = {}
        for pos, i in enumerate(order):
            row, text = answers[i]
            aid = "R%04d" % (pos + 1)
            anon[aid] = row
            rb = rubric_by_q.get(row["qid"])
            if rb is None:
                row.update(status="failed", failure_reason="rubric_missing")
                continue
            sheet = {"anon_id": aid, "question": qtext[row["qid"]], "rubric": rb.get("rubric", ""),
                     "reference_answer": rb.get("reference_answer", ""),
                     "max_score": rb.get("max_score", 1), "answer": text}
            try:
                g = self.grader.grade(sheet)
            except Exception as e:
                row.update(status="failed", failure_reason="grader_error:%s" % e.__class__.__name__)
                continue
            row.update(status="graded", score=float(g.get("score", 0)),
                       max_score=float(g.get("max_score", sheet["max_score"])))
        record["blind"]["n_graded"] = len(anon)

    @staticmethod
    def _summary(record) -> dict:
        out = {}
        for mode in record["modes"]:
            rows = [r for r in record["results"] if r["mode"] == mode]
            graded = [r for r in rows if r["status"] == "graded"]
            out[mode] = {"questions": len(rows), "graded": len(graded),
                         "failed": sum(1 for r in rows if r["status"] == "failed"),
                         "skipped_budget": sum(1 for r in rows if r["status"] == "skipped_budget"),
                         "mean_score": round(sum(r["score"] for r in graded) / len(graded), 4) if graded else None}
        return out

    @staticmethod
    def _save(record, out_dir) -> None:
        if not out_dir:
            return
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, "run-%s.json" % record["run_id"]), "w", encoding="utf-8") as fh:
            json.dump(record, fh, ensure_ascii=False, indent=2)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="测评引擎工具（命令行不负责作答）。")
    sub = ap.add_subparsers(dest="cmd", required=True)
    h = sub.add_parser("hash", help="计算文件哈希")
    h.add_argument("file", help="文件")
    v = sub.add_parser("verify", help="复核")
    v.add_argument("config", nargs="?", help="配置文件")
    args = ap.parse_args(argv)
    if args.cmd == "hash":
        print(sha256_file(args.file))
        return 0
    cfg = load_bench_config(args.config)
    load_locked_jsonl(cfg.questions_path, cfg.questions_sha256)
    load_locked_jsonl(cfg.rubric_path, cfg.rubric_sha256)
    dump_json({"ok": True, "modes": cfg.modes, "model": cfg.model})
    return 0


if __name__ == "__main__":
    sys.exit(main())
