"""Merge question-author outputs into a sealed exam root (private dir, never the repo).

python3 -m tools.jib.exam002.assemble --out <root> <author_dir> [<author_dir> ...]
Writes <root>/pub/calib_questions.jsonl (C), <root>/sealed/{keys_C,keys_F,formal_questions}.jsonl and SEAL.json.
Refuses on: qid mismatch, objective points != 8, missing fab deduction, C and F prompts identical,
answer_spec fields that the key does not score (or vice versa).
"""
import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import json
import os
import sys

from .common import jl, sha, wjl
from tools.jib.zh_cli import zh_json

SPEC_ID = {"numbers": "name", "choices": "name", "decisions": "name", "applies": "iid"}


def check_pair(q, k):
    errs = []
    if q["qid"] != k["qid"]:
        errs.append("qid mismatch %s/%s" % (q["qid"], k["qid"]))
    pts = sum(o["points"] for o in k["objective"])
    if pts != 8:
        errs.append("%s objective points %s" % (k["qid"], pts))
    if not any(d["did"].startswith("fab") for d in k.get("deductions", [])):
        errs.append("%s no fab deduction" % k["qid"])
    spec = {(f, s[SPEC_ID[f]]) for f, lst in q.get("answer_spec", {}).items() if f in SPEC_ID for s in lst}
    keyed = {(o["field"], o.get("name") or o.get("iid")) for o in k["objective"]}
    if spec != keyed:
        errs.append("%s spec/key fields differ: %s" % (k["qid"], sorted(spec ^ keyed)))
    return errs


def assemble(out, dirs):
    qc, qf, kc, kf, errs = [], [], [], [], []
    for d in dirs:
        a, b = jl(os.path.join(d, "questions_C.jsonl")), jl(os.path.join(d, "questions_F.jsonl"))
        c, e = jl(os.path.join(d, "keys_C.jsonl")), jl(os.path.join(d, "keys_F.jsonl"))
        if not (len(a) == len(b) == len(c) == len(e)):
            errs.append("%s: row counts differ" % d)
            continue
        for q, k in list(zip(a, c)) + list(zip(b, e)):
            errs += check_pair(q, k)
        for x, y in zip(a, b):
            if x["prompt"] == y["prompt"]:
                errs.append("%s C and F prompts identical" % x["family"])
        qc += a; qf += b; kc += c; kf += e
    fams = [q["family"] for q in qc]
    if len(set(fams)) != len(fams):
        errs.append("duplicate families")
    if errs:
        print("\n".join(errs), file=sys.stderr)
        return 1
    for sub in ("pub", "sealed", "calib"):
        os.makedirs(os.path.join(out, sub), exist_ok=True)
    os.chmod(out, 0o700)
    paths = {"calib_questions.jsonl": os.path.join(out, "pub", "calib_questions.jsonl"),
             "keys_C.jsonl": os.path.join(out, "sealed", "keys_C.jsonl"),
             "keys_F.jsonl": os.path.join(out, "sealed", "keys_F.jsonl"),
             "formal_questions.jsonl": os.path.join(out, "sealed", "formal_questions.jsonl")}
    for name, rows in (("calib_questions.jsonl", qc), ("keys_C.jsonl", kc), ("keys_F.jsonl", kf),
                       ("formal_questions.jsonl", qf)):
        wjl(paths[name], rows)
    seal = {"sha256": {n: sha(p) for n, p in paths.items()}}
    with open(os.path.join(out, "sealed", "SEAL.json"), "w") as f:
        json.dump(seal, f, indent=1)
    ap = [o["expected"] for k in kc + kf for o in k["objective"] if o["field"] == "applies"]
    print(zh_json({"families": len(qc), "applies_true": sum(1 for v in ap if v), "applies_false": sum(1 for v in ap if not v),
                      "seal": {n: h[:12] for n, h in seal["sha256"].items()}}))
    return 0


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True, help="输出路径")
    p.add_argument("dirs", nargs="+", help="答卷目录（可多个）")
    ns = p.parse_args()
    sys.exit(assemble(ns.out, ns.dirs))
