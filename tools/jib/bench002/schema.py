"""JIB-BENCH-002 data shapes and validation.

question: {"qid","card","category","level","prompt","items":[{"iid","text"}],"answer_spec":{...}}
key:      {"qid","objective":[{"field","iid"|"name","expected","tol"?,"decoy"?}],"anchors":[{"aid","desc","must"}],...}
answer:   {"qid","group","run","decisions":{iid:"use"|"not_use"},"numbers":{name:float},
           "choices":{name:str},"refuse":{iid:bool},"text":str,"usage":{"input_tokens","output_tokens","tool_calls"}}
"""
import json
from typing import Dict, Iterable, List

LEVELS = ("L1", "L2", "L3", "L4")
GROUPS = ("A", "B", "C", "D")
FIELDS = ("decisions", "numbers", "choices", "refuse")
DECISIONS = ("use", "not_use")
LEAK_WORDS = ("expected", "reference_answer", "anchors")


class SchemaError(ValueError):
    pass


def read_jsonl(path: str) -> List[dict]:
    out = []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise SchemaError("%s:%d invalid JSON: %s" % (path, n, e))
    return out


def write_jsonl(path: str, rows: Iterable[dict]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def validate_question(q: dict) -> List[str]:
    errs = []
    for k in ("qid", "card", "level", "prompt"):
        if not q.get(k):
            errs.append("%s: missing %s" % (q.get("qid"), k))
    if q.get("level") not in LEVELS:
        errs.append("%s: bad level %r" % (q.get("qid"), q.get("level")))
    raw = json.dumps(q, ensure_ascii=False)
    for w in LEAK_WORDS:
        if '"%s"' % w in raw:
            errs.append("%s: question leaks key field %r" % (q.get("qid"), w))
    return errs


def validate_key(k: dict) -> List[str]:
    errs = []
    qid = k.get("qid")
    for o in k.get("objective", []):
        if o.get("field") not in FIELDS:
            errs.append("%s: bad objective field %r" % (qid, o.get("field")))
        if o.get("field") == "decisions" and o.get("expected") not in DECISIONS:
            errs.append("%s: decision expected must be use/not_use" % qid)
        if o.get("field") == "numbers" and not isinstance(o.get("expected"), (int, float)):
            errs.append("%s: number expected must be numeric" % qid)
    for a in k.get("anchors", []):
        if not a.get("aid") or not a.get("desc"):
            errs.append("%s: anchor needs aid and desc" % qid)
    return errs


def validate_l2(k: dict, n_items: int = 10, min_decoys: int = 3, use_range=(4, 5)) -> List[str]:
    dec = [o for o in k.get("objective", []) if o.get("field") == "decisions"]
    errs = []
    if len(dec) != n_items:
        errs.append("%s: L2 needs %d segments, got %d" % (k.get("qid"), n_items, len(dec)))
    uses = sum(1 for o in dec if o.get("expected") == "use")
    decoys = sum(1 for o in dec if o.get("decoy") and o.get("expected") == "not_use")
    if not use_range[0] <= uses <= use_range[1]:
        errs.append("%s: L2 applicable segments %d outside %s" % (k.get("qid"), uses, use_range))
    if decoys < min_decoys:
        errs.append("%s: L2 decoys %d < %d" % (k.get("qid"), decoys, min_decoys))
    return errs


def validate_bank(questions: List[dict], keys: List[dict]) -> List[str]:
    errs = []
    qids = [q.get("qid") for q in questions]
    kids = [k.get("qid") for k in keys]
    if len(set(qids)) != len(qids):
        errs.append("duplicate qid in questions")
    if set(qids) != set(kids):
        errs.append("qid mismatch: only in questions %s, only in keys %s"
                    % (sorted(set(qids) - set(kids))[:5], sorted(set(kids) - set(qids))[:5]))
    level = {q.get("qid"): q.get("level") for q in questions}
    for q in questions:
        errs += validate_question(q)
    for k in keys:
        errs += validate_key(k)
        if level.get(k.get("qid")) == "L2":
            errs += validate_l2(k)
    return errs


def index_by(rows: Iterable[dict], key: str = "qid") -> Dict[str, dict]:
    return {r[key]: r for r in rows}
