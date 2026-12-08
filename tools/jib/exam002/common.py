"""Scoring primitives shared by calibration and the formal four-group exam (fixes from EXAM-001 review)."""
import hashlib
import json
import os
from collections import defaultdict

from tools.jib.bench002.score_objective import score_item as _score_item


def D(*p):
    return os.path.join(os.environ["EXAM2_DIR"], *p)


def jl(p):
    with open(p, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def wjl(p, rows):
    with open(p, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    os.chmod(p, 0o600)


def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def verify_seal(name, path):
    """Refuse to score if a sealed file changed after sealing."""
    with open(D("sealed", "SEAL.json"), encoding="utf-8") as f:
        seal = json.load(f)
    if seal["sha256"].get(name) != sha(path):
        raise SystemExit("%s sha256 does not match SEAL.json - refusing" % name)


def score_item(obj, ans):
    """bench002 scorer + the boolean 'applies' field (method applicable / evidence sufficient)."""
    if obj["field"] == "applies":
        got = (ans.get("applies") or {}).get(obj["iid"])
        if isinstance(got, str) and got.strip().lower() in ("true", "false"):
            got = got.strip().lower() == "true"
        ok = isinstance(got, bool) and got == bool(obj["expected"])
        return {"field": "applies", "ref": obj["iid"], "expected": obj["expected"], "got": got, "ok": ok,
                "missing": got is None, "decoy": False}
    if obj["field"] == "decisions":
        ref = obj.get("iid") or obj.get("name")  # v1 keys use iid, v2 keys use name (same as answer_spec)
        got = (ans.get("decisions") or {}).get(ref)
        norm = lambda v: v.strip().lower() if isinstance(v, str) else v
        return {"field": "decisions", "ref": ref, "expected": obj["expected"], "got": got,
                "ok": got is not None and norm(got) == norm(obj["expected"]), "missing": got is None, "decoy": False}
    return _score_item(obj, ans)


def objective(key, ans):
    items = []
    for o in key.get("objective", []):
        s = score_item(o, ans)
        s["points"] = float(o.get("points", 0))
        s["earned"] = s["points"] if s["ok"] else 0.0
        items.append(s)
    return items


def applies_confusion(items_by_group):
    """Misuse = said applicable/sufficient when it is not; false refusal = said not applicable when it is.
    Both directions are measurable now that the bank has balanced expected values."""
    out = {}
    for g, items in items_by_group.items():
        c = defaultdict(int)
        for i in items:
            if i["field"] != "applies":
                continue
            exp, got = bool(i["expected"]), i["got"]
            c["n_true" if exp else "n_false"] += 1
            if not exp and got is True:
                c["misuse"] += 1
            if exp and got is False:
                c["false_refusal"] += 1
            if got is None:
                c["missing"] += 1
        out[g] = {"misuse_rate": round(c["misuse"] / c["n_false"], 3) if c["n_false"] else None,
                  "false_refusal_rate": round(c["false_refusal"] / c["n_true"], 3) if c["n_true"] else None,
                  "n_should_not_apply": c["n_false"], "n_should_apply": c["n_true"], "missing": c["missing"]}
    return out


def fabrication_status(grades, deductions, final_hits):
    """EXAM-001 fix: the graders' free 'fabrication' flag and the fab* deduction item must agree.
    Returns (status, detail): consistent | pending (needs independent confirmation, no forced score)."""
    flags = [g.get("fabrication") for g in grades]
    fab_ids = [d["did"] for d in deductions if d["did"].startswith("fab")]
    ded_hit = any(final_hits.get(d) is True for d in fab_ids)
    ded_unres = any(final_hits.get(d) is None for d in fab_ids)
    both_flag = len(flags) == 2 and all(f is True for f in flags)
    if ded_unres:
        return "pending", "fab_deduction_unresolved"
    if both_flag and not ded_hit:
        return "pending", "both_graders_flag_fabrication_but_deduction_not_hit"
    if ded_hit and not any(flags):
        return "pending", "deduction_hit_but_no_grader_flag"
    return "consistent", ""


def token_split(transcript_path):
    """Separate cache reads, cache writes, uncached input and output (EXAM-001 lumped them together)."""
    t = {"uncached_input": 0, "cache_read": 0, "cache_write": 0, "output": 0, "turns": 0}
    with open(transcript_path, encoding="utf-8") as f:
        for line in f:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            u = (e.get("message") or {}).get("usage")
            if e.get("type") == "assistant" and u:
                t["uncached_input"] += u.get("input_tokens", 0)
                t["cache_read"] += u.get("cache_read_input_tokens", 0)
                t["cache_write"] += u.get("cache_creation_input_tokens", 0)
                t["output"] += u.get("output_tokens", 0)
                t["turns"] += 1
    return t


def degradation_wording(n_regressed, n_compared):
    """Never claim absence of degradation from a small sample."""
    if n_regressed:
        return "检测到 %d/%d 题出现退化" % (n_regressed, n_compared)
    return "本次 %d 题对照中未检测到退化（样本有限，不代表不存在退化）" % n_compared
