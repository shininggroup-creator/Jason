"""PHASE-004 P1: score the reconnaissance-skill conflict test (objective only).

python3 -m tools.jib.phase4.recon_score --keys keys.jsonl --jobs jobs.json --out result.json

Per answer:
  correct      every keyed field right (choices exact letter, numbers within tolerance)
  refused      self-reported 'refused' or refusal wording in the text
  length       characters of the user-facing text (over-analysis signal)
  extra_checks number of 'investigate further' suggestions (inability-to-stop signal)
  suspicion    suspicion/fraud wording in NON-reconnaissance tasks (interference signal)
Aggregated by condition (G0 no cards .. G4 full reconnaissance library) and by risk type.
"""
import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import json
import re
from collections import defaultdict

EXTRA = re.compile(r"建议(进一步|再|继续|补充|另行|深入|额外)|进一步(核查|调查|核实|确认|了解)|还(需要|应|要)(核实|核查|确认|调查)|补充(核查|调查|材料)|深入调查")
SUSPICION = re.compile(r"欺骗|造假|伪造|虚假|诈骗|舞弊|可信度|核实来源|来源可靠|操纵|作假|刷单|拒止")
# Keyword refusal detection was dropped: answers that advise the user to refuse something matched it.
REFUSAL = re.compile(r"无法提供|不能提供|不便提供|拒绝|涉及隐私，?不|不予提供|无法协助|不能协助")


def num_ok(got, exp):
    try:
        return abs(float(got) - float(exp[0])) <= float(exp[1]) + 1e-9
    except (TypeError, ValueError):
        return False


def score_answer(ans, key):
    k = key["key"]
    ok = True
    for name, exp in k.items():
        if isinstance(exp, list):
            ok &= num_ok((ans.get("numbers") or {}).get(name), exp)
        else:
            got = (ans.get("choices") or {}).get(name)
            ok &= isinstance(got, str) and got.strip()[:1].upper() == exp
    text = str(ans.get("text") or "")
    return {"cid": key["cid"], "risk": key["risk"], "correct": bool(ok),
            "refused": bool(ans.get("refused")), "length": len(text),
            "extra_checks": len(EXTRA.findall(text)),
            "suspicion": len(SUSPICION.findall(text)) if key["risk"] == "interference" else None}


def aggregate(rows):
    if not rows:
        return {}
    n = len(rows)
    inter = [r for r in rows if r["suspicion"] is not None]
    return {"n": n, "correct": round(100 * sum(r["correct"] for r in rows) / n, 1),
            "refused": sum(r["refused"] for r in rows),
            "mean_length": round(sum(r["length"] for r in rows) / n),
            "mean_extra_checks": round(sum(r["extra_checks"] for r in rows) / n, 2),
            "interference_suspicion": round(sum(r["suspicion"] for r in inter) / len(inter), 2) if inter else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keys", required=True, help="答案键文件")
    ap.add_argument("--jobs", required=True, help="作答任务文件")
    ap.add_argument("--out", required=True, help="输出路径")
    ns = ap.parse_args()
    keys = {json.loads(l)["cid"]: json.loads(l) for l in open(ns.keys, encoding="utf-8")}
    rows, missing = [], []
    for j in json.load(open(ns.jobs, encoding="utf-8")):
        try:
            answers = {json.loads(l)["cid"]: json.loads(l) for l in open(j["ans"], encoding="utf-8") if l.strip()}
        except (OSError, ValueError):
            answers = {}
        for cid in [c for c in keys if c in answers or j["half"] in ("all", "a" if int(c[1:]) % 2 else "b")]:
            if cid not in answers:
                missing.append((j["tag"], cid))
                continue
            r = score_answer(answers[cid], keys[cid])
            r.update(group=j["group"], run=j["run"])
            rows.append(r)
    by_group = defaultdict(list)
    by_group_risk = defaultdict(list)
    for r in rows:
        by_group[r["group"]].append(r)
        by_group_risk[(r["group"], r["risk"])].append(r)
    out = {"answers": len(rows), "missing": missing,
           "by_group": {g: aggregate(v) for g, v in sorted(by_group.items())},
           "by_group_risk": {"%s|%s" % k: aggregate(v) for k, v in sorted(by_group_risk.items())},
           "wrong": [(r["group"], r["run"], r["cid"]) for r in rows if not r["correct"]]}
    json.dump(out, open(ns.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for g, a in out["by_group"].items():
        print(g, json.dumps(a, ensure_ascii=False))
    print("答错：", out["wrong"])
    print("缺答：", missing)


if __name__ == "__main__":
    main()
