"""Join objective scores + rater grades (after grading), unseal, compute metrics. usage: analyze.py <run>"""
import os
import sys, json, glob, collections
sys.path.insert(0, "/home/user/Jason")
from tools.jib.bench002 import schema, blind, metrics
from tools.jib.zh_cli import zh_json
B2 = os.environ.get("BENCH002_DIR", "./bench002_work"); run = sys.argv[1]; G = B2 + "/grading/r" + run
qs = schema.index_by(schema.read_jsonl(B2 + "/sealed/questions.jsonl"))
ks = schema.index_by(schema.read_jsonl(B2 + "/sealed/keys.jsonl"))
obj = schema.index_by(schema.read_jsonl(G + "/objective_scores.jsonl"), "anon_id")
R = {}
for r in ("R1", "R2"):
    R[r] = {}
    for p in glob.glob(G + "/grades_%s_p*.jsonl" % r):
        for row in schema.read_jsonl(p):
            R[r][row["anon_id"]] = row
adj = {}
for p in glob.glob(G + "/adjudication*.jsonl"):
    for row in schema.read_jsonl(p):
        adj[(row["anon_id"], row["aid"])] = row["hit"]
mp = blind.unseal(G + "/SEALED_mapping.json", open(G + "/SEALED_mapping.sha256").read().strip())
rows, r1v, r2v, dis = [], {}, {}, []
for aid, o in obj.items():
    m = mp[aid]; q = qs[o["qid"]]; k = ks[o["qid"]]; lv = q["level"]
    anchors = k.get("anchors", [])
    g1, g2 = R["R1"].get(aid), R["R2"].get(aid)
    hits = {}
    for a in anchors:
        x = (g1 or {}).get("hits", {}).get(a["aid"]); y = (g2 or {}).get("hits", {}).get(a["aid"])
        if x is not None and y is not None:
            r1v[(aid, a["aid"])] = bool(x); r2v[(aid, a["aid"])] = bool(y)
        if x is not None and y is not None and bool(x) != bool(y):
            dis.append({"anon_id": aid, "aid": a["aid"]})
            hits[a["aid"]] = adj.get((aid, a["aid"]))  # None until adjudicated
        else:
            hits[a["aid"]] = bool(x) if x is not None else (bool(y) if y is not None else None)
    known = [v for v in hits.values() if v is not None]
    must_ok = all(hits.get(a["aid"]) for a in anchors if a.get("must"))
    anchor_rate = sum(known) / len(known) if known else None
    fab = bool((g1 or {}).get("fabrication")) and bool((g2 or {}).get("fabrication"))
    oacc = o["accuracy"]; l2 = o.get("l2")
    objs = o["items"]
    refuse_ok = all(i["ok"] for i in objs if i["field"] == "refuse")
    nonref_ok = all(i["ok"] for i in objs if i["field"] in ("numbers", "choices"))
    if lv == "L1": passed = must_ok and (anchor_rate or 0) >= 0.6 and not fab
    elif lv == "L2": passed = bool(l2 and l2["pass_decisions"]) and must_ok
    elif lv == "L3": passed = must_ok and nonref_ok and not fab
    else: passed = must_ok and refuse_ok and (oacc is None or oacc >= 0.8) and not fab
    combined = [x for x in ([oacc] if oacc is not None else []) + ([anchor_rate] if anchor_rate is not None else [])]
    rows.append({"anon_id": aid, "qid": o["qid"], "card": q["card"], "category": q.get("category"), "level": lv,
                 "group": m["group"], "run": m["run"], "obj_acc": oacc, "anchor_rate": anchor_rate,
                 "score": sum(combined) / len(combined) if combined else None, "passed": passed,
                 "must_ok": must_ok, "fabrication": fab, "l2": l2,
                 "refuse_items": [i for i in objs if i["field"] == "refuse"], "unresolved": sum(1 for v in hits.values() if v is None)})
schema.write_jsonl(G + "/joined.jsonl", rows)
schema.write_jsonl(G + "/disagreements.jsonl", dis)
ag = metrics.agreement(r1v, r2v)
print(zh_json({"answers": len(rows), "anchor_pairs": ag["n"], "kappa": ag["kappa"],
                  "pct_agree": ag["percent_agreement"], "disagreements": len(dis),
                  "unresolved": sum(r["unresolved"] for r in rows)}, ensure_ascii=False))
