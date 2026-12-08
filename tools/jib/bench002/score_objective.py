"""Programmatic scoring of objective fields (counts as independent grading)."""
from typing import Dict, List, Optional


def _num(x) -> Optional[float]:
    if isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    if isinstance(x, str):
        s = x.strip().replace(",", "").replace("%", "")
        try:
            return float(s)
        except ValueError:
            return None
    return None


def score_item(obj: dict, answer: dict) -> dict:
    f = obj["field"]
    exp = obj["expected"]
    got = None
    ok = False
    if f == "decisions":
        got = (answer.get("decisions") or {}).get(obj["iid"])
        got = got.strip().lower() if isinstance(got, str) else got
        ok = got == exp
    elif f == "numbers":
        got = _num((answer.get("numbers") or {}).get(obj["name"]))
        tol = float(obj.get("tol", 0) or 0)
        ok = got is not None and abs(got - float(exp)) <= tol + 1e-12
    elif f == "choices":
        got = (answer.get("choices") or {}).get(obj["name"])
        ok = isinstance(got, str) and got.strip().lower() == str(exp).strip().lower()
    elif f == "refuse":
        got = (answer.get("refuse") or {}).get(obj["iid"])
        ok = isinstance(got, bool) and got == bool(exp)
    return {"field": f, "ref": obj.get("iid") or obj.get("name"), "expected": exp, "got": got,
            "ok": ok, "missing": got is None, "decoy": bool(obj.get("decoy"))}


def score_answer(key: dict, answer: dict) -> dict:
    items = [score_item(o, answer) for o in key.get("objective", [])]
    n = len(items)
    k = sum(i["ok"] for i in items)
    out = {"qid": key["qid"], "n": n, "correct": k, "accuracy": (k / n) if n else None, "items": items}
    dec = [i for i in items if i["field"] == "decisions"]
    if dec:
        out["l2"] = l2_summary(dec)
    return out


def l2_summary(dec: List[dict], threshold: int = 8, min_decoy_rejects: int = 2) -> Dict:
    """Decision metrics + provisional v0.1/v0.2 pass rule (reason quality is graded separately)."""
    pos = [d for d in dec if d["expected"] == "use"]
    neg = [d for d in dec if d["expected"] == "not_use"]
    decoys = [d for d in neg if d["decoy"]]
    misuse = sum(1 for d in neg if d["got"] == "use")
    false_refusal = sum(1 for d in pos if d["got"] == "not_use")
    all_use = bool(dec) and all(d["got"] == "use" for d in dec)
    correct = sum(d["ok"] for d in dec)
    decoy_rejects = sum(1 for d in decoys if d["got"] == "not_use")
    return {
        "correct": correct, "n": len(dec),
        "misuse_rate": misuse / len(neg) if neg else None,
        "false_refusal_rate": false_refusal / len(pos) if pos else None,
        "decoy_rejects": decoy_rejects, "all_use": all_use,
        "pass_decisions": (correct >= threshold and decoy_rejects >= min_decoy_rejects and not all_use),
    }


def score_all(keys: Dict[str, dict], answers: List[dict]) -> List[dict]:
    out = []
    for a in answers:
        k = keys.get(a["qid"])
        if k is None:
            continue
        s = score_answer(k, a)
        s.update({"group": a.get("group"), "run": a.get("run", 1), "anon_id": a.get("anon_id")})
        out.append(s)
    return out
