"""Blind all answers of a run, write grader packets (by card chunk) and sealed mapping.
usage: build_grading.py <run>   (reads run/*/answers_*_r<run>.jsonl)"""
import os
import sys, json, glob, os, hashlib
sys.path.insert(0, "/home/user/Jason")
from tools.jib.bench002 import blind, schema
B2 = os.environ.get("BENCH002_DIR", "./bench002_work")
run = sys.argv[1]
ans = []
for p in sorted(glob.glob(B2 + "/run/*/answers_*_r%s.jsonl" % run)):
    g = p.split("/run/")[1].split("/")[0]
    for a in schema.read_jsonl(p):
        a["group"] = g; a["run"] = int(run); ans.append(a)
seed = "bench002-r%s-" % run + hashlib.sha256(os.urandom(16)).hexdigest()[:8]
bl, mp = blind.blind_answers(ans, seed)
out = B2 + "/grading/r%s" % run
os.makedirs(out, exist_ok=True)
h = blind.seal(mp, out + "/SEALED_mapping.json")
open(out + "/SEALED_mapping.sha256", "w").write(h + "\n")
schema.write_jsonl(out + "/blinded_all.jsonl", bl)  # objective fields kept for program scoring
qs = schema.index_by(schema.read_jsonl(B2 + "/sealed/questions.jsonl"))
ks = schema.index_by(schema.read_jsonl(B2 + "/sealed/keys.jsonl"))
cards = sorted({q["card"] for q in qs.values()})
chunks = [cards[i::4] for i in range(4)]
for ci, cs in enumerate(chunks, 1):
    rows = []
    for b in bl:
        q = qs[b["qid"]]
        if q["card"] not in cs: continue
        k = ks[b["qid"]]
        rows.append({"anon_id": b["anon_id"], "qid": b["qid"], "level": q["level"],
                     "prompt": q["prompt"], "items": q.get("items", []),
                     "anchors": k.get("anchors", []), "reference_answer": k.get("reference_answer", ""),
                     "answer_text": b.get("text", ""),
                     "answer_structured": {f: b[f] for f in ("decisions", "numbers", "choices", "refuse") if f in b}})
    schema.write_jsonl(out + "/packet_%d.jsonl" % ci, rows)
    print("packet", ci, len(rows), cs)
print("answers", len(ans), "leaks", len(blind.leak_check(bl)), "mapping_sha", h[:12])
